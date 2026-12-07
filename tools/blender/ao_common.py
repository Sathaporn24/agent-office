"""Shared helpers for every Agent Office asset script (see docs/asset-spec.md).

Run a batch script with:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b --factory-startup --python tools/blender/<batch>.py

Blender is Z-up; the glTF exporter turns that into Y-up. "Front" of an object is Blender -Y (= glTF +Z).
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
ASSETS = os.path.join(REPO, 'assets')

# Must match the table in docs/asset-spec.md section 4. Colors only drive previews; the dashboard swaps
# materials by name at runtime, so a name outside this table is an error, not a new material.
PALETTE = {
    'M_oak': ('#C8A27A', 0.55, 0), 'M_walnut': ('#6B4A33', 0.5, 0), 'M_plaster': ('#EDEBE6', 0.9, 0),
    'M_concrete': ('#C9C6C0', 0.8, 0), 'M_concrete_dark': ('#8E8B86', 0.75, 0), 'M_tile': ('#D9D4CC', 0.6, 0),
    'M_metal_black': ('#2A2A2C', 0.45, 1), 'M_aluminum': ('#B8BCC2', 0.35, 1), 'M_copper': ('#B87333', 0.35, 1),
    'M_marble_black': ('#1F1F22', 0.25, 0), 'M_glass': ('#DDE8EE', 0.05, 0, 0.18),
    'M_glass_smoked': ('#59606A', 0.1, 0, 0.45), 'M_leather_tan': ('#A97C50', 0.6, 0),
    'M_fabric_grey': ('#8C8F86', 0.95, 0), 'M_fabric_sage': ('#7E907A', 0.95, 0), 'M_rubber': ('#1A1A1A', 0.9, 0),
    'M_plastic_white': ('#F2F2F0', 0.4, 0), 'M_leaf': ('#4E7A3A', 0.7, 0), 'M_leaf_light': ('#6E9A4B', 0.7, 0),
    'M_pot': ('#B9AFA3', 0.8, 0), 'M_soil': ('#3B2E25', 1.0, 0), 'M_paper': ('#F5F1E8', 0.9, 0),
    'M_screen': ('#0E1116', 0.2, 0), 'M_led_warm': ('#FFD9A8', 0.5, 0), 'M_status': ('#34D399', 0.4, 0),
    'C_skin': ('#E8B98F', 0.8, 0), 'C_hair': ('#3A2A20', 0.8, 0), 'C_top': ('#8A8F98', 0.8, 0),
    'C_bottom': ('#34373C', 0.8, 0), 'C_shoe': ('#222222', 0.8, 0), 'C_accent': ('#F2EDE4', 0.8, 0),
    'C_eye': ('#1A1A1A', 0.8, 0),
    'M_walnut_dark': ('#3B2A20', 0.55, 0), 'M_wall_charcoal': ('#2B2D31', 0.9, 0),
    'M_wood_slat': ('#7A5234', 0.62, 0), 'M_rug': ('#ACA295', 1.0, 0),
    'M_led_edge': ('#FFB566', 0.5, 0), 'M_glass_board': ('#7FD8FF', 0.12, 0, 0.35),
    'M_glyph': ('#A8E6FF', 0.5, 0), 'M_city_window': ('#FFD27A', 0.5, 0),
    'M_book_mix': ('#866F58', 0.78, 0),
}
EMISSIVE = {'M_screen', 'M_led_warm', 'M_status'}


def hex_rgb(h):
    h = h.lstrip('#')
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.scale_length = 1.0


def mat(name):
    if name not in PALETTE:
        raise ValueError(f'material {name!r} is not in docs/asset-spec.md section 4')
    m = bpy.data.materials.get(name)
    if m:
        return m
    spec = PALETTE[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*hex_rgb(spec[0]), 1)
    bsdf.inputs['Roughness'].default_value = spec[1]
    bsdf.inputs['Metallic'].default_value = spec[2]
    if len(spec) > 3:
        bsdf.inputs['Alpha'].default_value = spec[3]
        if hasattr(m, 'surface_render_method'):
            m.surface_render_method = 'BLENDED'
    if name in EMISSIVE:
        bsdf.inputs['Emission Color'].default_value = (*hex_rgb(spec[0]), 1)
        bsdf.inputs['Emission Strength'].default_value = 0.0
    return m


def world_uv(obj):
    """Box-project UVs in world metres (1 UV unit = 1 m) so tiling textures line up across pieces."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.verify()
    mw = obj.matrix_world
    for f in bm.faces:
        n = (mw.to_3x3() @ f.normal)
        ax = max(range(3), key=lambda i: abs(n[i]))
        for loop in f.loops:
            co = mw @ loop.vert.co
            loop[uv].uv = (co.y, co.z) if ax == 0 else (co.x, co.z) if ax == 1 else (co.x, co.y)
    bm.to_mesh(me)
    bm.free()


def box(name, size, loc=(0, 0, 0), material='M_oak', bevel=0.006, segments=2, parent=None):
    """Bevelled box. size=(x, y, z) in metres, loc = centre of the box (Blender coords)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(size) / 2.5), segments=segments,
                        affect='EDGES', profile=0.5)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    me.materials.append(mat(material))
    for p in me.polygons:
        p.use_smooth = True
    if parent:
        obj.parent = parent
    bpy.context.view_layer.update()
    world_uv(obj)
    return obj


def cylinder(name, radius, depth, loc=(0, 0, 0), material='M_metal_black', verts=16, parent=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    me.materials.append(mat(material))
    if parent:
        obj.parent = parent
    bpy.context.view_layer.update()
    world_uv(obj)
    return obj


def join(objs, name):
    """Join meshes into one object, origin at bottom centre of the footprint."""
    objs = [o for o in objs if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    obj.data.name = name
    origin_bottom_center(obj)
    return obj


def origin_bottom_center(obj):
    """Bake transforms, then move the mesh so its footprint's bottom centre sits at the world origin."""
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.matrix_world = Matrix.Identity(4)
    vs = [v.co for v in obj.data.vertices]
    off = Vector(((min(v.x for v in vs) + max(v.x for v in vs)) / 2,
                  (min(v.y for v in vs) + max(v.y for v in vs)) / 2, min(v.z for v in vs)))
    obj.data.transform(Matrix.Translation(-off))
    bpy.context.view_layer.update()


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons) if obj.type == 'MESH' else 0


def stats(objs):
    pts, t, mats = [], 0, set()
    for o in objs:
        if o.type != 'MESH':
            continue
        t += tris(o)
        mats.update(m.name for m in o.data.materials if m)
        pts += [o.matrix_world @ v.co for v in o.data.vertices]
    if not pts:
        return {'tris': 0, 'bbox': [0, 0, 0], 'materials': []}
    # bbox reported as glTF (x, y-up, z) sizes
    sx = max(p.x for p in pts) - min(p.x for p in pts)
    sy = max(p.y for p in pts) - min(p.y for p in pts)
    sz = max(p.z for p in pts) - min(p.z for p in pts)
    return {'tris': t, 'bbox': [round(sx, 3), round(sz, 3), round(sy, 3)], 'materials': sorted(mats)}


def export_glb(objs, rel_path, animations=False):
    """Export the given objects (and their children) to assets/<rel_path>. Returns a manifest entry."""
    path = os.path.join(ASSETS, rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    allobjs = set()
    for o in objs:
        allobjs.add(o)
        allobjs.update(o.children_recursive)
    for o in allobjs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_cameras=False, export_lights=False,
                              export_animations=animations, export_image_format='NONE')
    entry = {'file': rel_path.replace('\\', '/'), **stats(allobjs)}
    if animations:
        entry['animations'] = sorted(a.name for a in bpy.data.actions)
    return entry


def write_manifest(batch, entries):
    path = os.path.join(ASSETS, batch, 'manifest.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'batch': batch, 'items': entries}, f, indent=2, ensure_ascii=False)
    print(f'[ao] manifest {path} ({len(entries)} items)')


def preview(batch, name, target=(0, 0, 0.5), ortho_scale=4.0, res=(1280, 720)):
    """Render assets/_preview/<batch>-<name>.png with the spec's iso camera and lighting."""
    scene = bpy.context.scene
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.film_transparent = False
    world = scene.world or bpy.data.worlds.new('W')
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (*hex_rgb('#E9E7E3'), 1)
    bg.inputs[1].default_value = 0.6

    for o in [o for o in scene.objects if o.name.startswith('_pv_')]:
        bpy.data.objects.remove(o)
    t = Vector(target)
    cam_data = bpy.data.cameras.new('_pv_cam')
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new('_pv_cam', cam_data)
    scene.collection.objects.link(cam)
    # glTF +X+Z view = Blender +X, -Y; elevation 35.264 deg
    d = Vector((1, -1, math.sqrt(2) * math.tan(math.radians(35.264)))).normalized()
    cam.location = t + d * 30
    cam.rotation_euler = (t - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam

    sun_data = bpy.data.lights.new('_pv_sun', 'SUN')
    sun_data.energy = 3.0
    sun_data.color = (1.0, 0.9, 0.8)
    sun_data.angle = math.radians(8)
    sun = bpy.data.objects.new('_pv_sun', sun_data)
    scene.collection.objects.link(sun)
    # spec: light comes from glTF (-6, 10, 8) = Blender (-6, -8, 10)
    sun.rotation_euler = (Vector((0, 0, 0)) - Vector((-6, -8, 10))).to_track_quat('-Z', 'Y').to_euler()

    ground = box('_pv_ground', (40, 40, 0.02), (t.x, t.y, -0.011), 'M_concrete', bevel=0)

    out = os.path.join(ASSETS, '_preview', f'{batch}-{name}.png')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    for o in (cam, sun, ground):
        bpy.data.objects.remove(o)
    print(f'[ao] preview {out}')
    return out


def run(main):
    """Wrap a batch main() so any error exits Blender with code 1 instead of hanging silently."""
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
