"""Build the modular cutaway shell in Blender Z-up coordinates."""

import math
import os
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao

import bmesh
import bpy
from mathutils import Vector


BATCH = 'env'
SLAB = 0.30
STOREY = 3.40
WALL = STOREY - SLAB
STEEL = 'M_metal_black'
GLASS = 'M_glass'
SMOKED = 'M_glass_smoked'
CONCRETE = 'M_concrete'
DARK_CONCRETE = 'M_concrete_dark'


def block(name, size, loc, material, bevel=0.005):
    obj = ao.box(name, size, loc, material, bevel=bevel, segments=1)
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def slab(name, cut):
    obj = block('Concrete slab', (1, 1, SLAB), (0, 0, SLAB / 2), DARK_CONCRETE, bevel=0)
    obj.data.materials.append(ao.mat(CONCRETE))
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    for face in mesh.faces:
        if face.normal.z > 0.9:
            face.material_index = 1
    # Keep tile-to-tile edges square. Only soften the exposed cut and the underside.
    bevel_edges = [edge for edge in mesh.edges if all(
        vertex.co.y < -0.49 if cut else vertex.co.z < -0.14 for vertex in edge.verts
    )]
    bevel = bmesh.ops.bevel(mesh, geom=bevel_edges, offset=0.006, segments=1, affect='EDGES')
    for face in bevel['faces']:
        face.material_index = 0
    mesh.to_mesh(obj.data)
    mesh.free()
    ao.world_uv(obj)
    obj.name = obj.data.name = name
    ao.origin_bottom_center(obj)
    return obj


def glazed_wall(name, depth, stile, rail, glazing, transom=None):
    parts = []
    for x in (-0.5 + stile / 2, 0.5 - stile / 2):
        parts.append(block('Jamb', (stile, depth, WALL), (x, 0, WALL / 2), STEEL))
    for z in (rail / 2, WALL - rail / 2):
        parts.append(block('Perimeter rail', (1 - 2 * stile, depth, rail), (0, 0, z), STEEL))
    openings = [(rail, WALL - rail)]
    if transom is not None:
        parts.append(block('Transom', (1 - 2 * stile, depth, rail), (0, 0, transom), STEEL))
        openings = [(rail, transom - rail / 2), (transom + rail / 2, WALL - rail)]
    for bottom, top in openings:
        parts.append(block('Glazing', (1 - 2 * stile, 0.012, top - bottom),
                           (0, 0, (top + bottom) / 2), glazing, bevel=0.004))
    return ao.join(parts, name)


def door():
    depth, jamb, head = 0.085, 0.025, 2.28
    parts = [block('Door jamb', (jamb, depth, WALL), (x, 0, WALL / 2), STEEL)
             for x in (-0.5 + jamb / 2, 0.5 - jamb / 2)]
    for z in (head, WALL - jamb / 2):
        parts.append(block('Door frame rail', (0.95, depth, jamb), (0, 0, z), STEEL))
    parts.extend([
        block('Fanlight', (0.95, 0.012, WALL - head - 1.5 * jamb),
              (0, 0, (head + WALL - jamb / 2) / 2), GLASS, bevel=0.004),
        block('Glass door leaf', (0.936, 0.014, 2.247), (0, 0, 1.1335), GLASS, bevel=0.004),
        block('Bottom shoe', (0.936, 0.040, 0.060), (0, 0, 0.040), STEEL),
        block('Pull handle', (0.022, 0.115, 0.245), (0.35, 0, 1.04), STEEL),
        block('Upper shoe', (0.936, 0.040, 0.032), (0, 0, 2.241), STEEL),
    ])
    return ao.join(parts, 'door_glass_1m')


def railing():
    parts = [block('Handrail', (1, 0.060, 0.050), (0, 0, 1.025), STEEL),
             block('Glazing shoe', (1, 0.070, 0.080), (0, 0, 0.04), STEEL),
             block('Guard glazing', (0.976, 0.014, 0.920), (0, 0, 0.54), GLASS, bevel=0.004)]
    return ao.join(parts, 'railing_glass_1m')


def raked_box(name, width, bottom, top, start, end, x, material, bevel=0.005):
    y0, z0 = start
    y1, z1 = end
    obj = block(name, (width, y1 - y0, top - bottom),
                (x, (y0 + y1) / 2, (z0 + z1 + top + bottom) / 2), material, bevel)
    for vertex in obj.data.vertices:
        vertex.co.z += vertex.co.y * (z1 - z0) / (y1 - y0)
    obj.data.update()
    ao.world_uv(obj)
    return obj


def stringer(x, count, rise, going):
    # The steel seats follow the underside of each tread, leaving the risers open.
    outline = [(-2.5, 0), (2.5, STOREY - 0.240)]
    for index in reversed(range(count)):
        z = (index + 1) * rise - 0.073
        outline.extend([(-2.5 + (index + 1) * going, z), (-2.5 + index * going, z)])
    outline.reverse()
    mesh = bmesh.new()
    sides = [[mesh.verts.new((x + offset, y, z)) for y, z in outline] for offset in (-0.055, 0.055)]
    mesh.faces.new(sides[0][::-1])
    mesh.faces.new(sides[1])
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        mesh.faces.new((sides[0][i], sides[0][j], sides[1][j], sides[1][i]))
    bmesh.ops.recalc_face_normals(mesh, faces=list(mesh.faces))
    lower_edges = [mesh.edges.get((side[-2], side[-1])) for side in sides]
    bmesh.ops.bevel(mesh, geom=lower_edges, offset=0.005, segments=1, affect='EDGES')
    data = bpy.data.meshes.new('Steel stringer')
    mesh.to_mesh(data)
    mesh.free()
    data.materials.append(ao.mat(STEEL))
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(obj)
    ao.world_uv(obj)
    return obj


def stairs():
    count = 18
    rise, going = STOREY / count, 5 / count
    parts = []
    for index in range(count):
        y, z = -2.5 + (index + 0.5) * going, (index + 1) * rise
        parts.append(block('Oak tread', (2, going, 0.075), (0, y, z - 0.0375), 'M_oak', bevel=0.008))
    for x in (-0.67, 0.67):
        parts.append(stringer(x, count, rise, going))

    # The top tread meets the landing at the back of the stair bay.
    def pitch(y):
        return rise + (STOREY - rise) * (y + 2.5) / 5

    for index in range(6):
        y0 = -2.5 + index * 5 / 6 + 0.012
        y1 = -2.5 + (index + 1) * 5 / 6 - 0.012
        parts.append(raked_box('Raked glass guard', 0.016, 0.04, 1.001,
                               (y0, pitch(y0)), (y1, pitch(y1)), 0.961, GLASS, bevel=0.004))
    for name, width, low, high in [('Guard shoe', 0.072, -0.045, 0.060),
                                   ('Stair handrail', 0.060, 0.998, 1.05)]:
        parts.append(raked_box(name, width, low, high,
                               (-2.5, pitch(-2.5)), (2.5, STOREY), 0.961, STEEL))
    return ao.join(parts, 'stairs_wood')


def mezzanine():
    parts = [block('Perimeter beam', (1, 0.085, 0.20), (0, y, 0.10), STEEL)
             for y in (-0.4575, 0.4575)]
    parts.extend(block('Cross beam', (0.075, 0.83, 0.20), (x, 0, 0.10), STEEL)
                 for x in (-0.4625, 0, 0.4625))
    return ao.join(parts, 'mezzanine_frame')


def column():
    return ao.join([
        block('Column shaft', (0.15, 0.15, WALL - 0.05), (0, 0, WALL / 2), STEEL),
        block('Base plate', (0.24, 0.24, 0.025), (0, 0, 0.0125), STEEL),
        block('Cap plate', (0.24, 0.24, 0.025), (0, 0, WALL - 0.0125), STEEL),
    ], 'column_steel')


def led_strip():
    return ao.join([
        block('Aluminum channel', (1, 0.054, 0.038), (0, 0, 0.027), 'M_aluminum'),
        block('LED diffuser', (0.994, 0.033, 0.012), (0, 0, 0.006), 'M_led_warm', bevel=0.004),
    ], 'ceiling_led_strip')


def pendant():
    # The return on the lip leaves a hollow shade around the inset diffuser.
    profile = [(0.235, 0), (0.243, 0.006), (0.242, 0.016), (0.123, 0.193),
               (0.116, 0.198), (0.008, 0.198), (0.008, 0.176), (0.102, 0.176), (0.230, 0.008)]
    segments = 14
    verts = [(radius * math.cos(i * math.tau / segments), radius * math.sin(i * math.tau / segments), z)
             for radius, z in profile for i in range(segments)]
    faces = []
    for ring in range(len(profile)):
        lower = ring * segments
        upper = ((ring + 1) % len(profile)) * segments
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((lower + i, lower + j, upper + j, upper + i))
    mesh = bpy.data.meshes.new('Spun copper shade')
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(ao.mat('M_copper'))
    shade = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(shade)
    ao.world_uv(shade)
    return ao.join([
        shade,
        ao.cylinder('Warm diffuser', 0.215, 0.020, (0, 0, 0.030), 'M_led_warm', verts=16),
        ao.cylinder('Suspension cord', 0.009, 0.487, (0, 0, 0.4355), STEEL, verts=8),
        ao.cylinder('Copper canopy', 0.063, 0.026, (0, 0, 0.692), 'M_copper', verts=12),
    ], 'pendant_lamp')


def sign():
    curve = bpy.data.curves.new('AGENT OFFICE', 'FONT')
    curve.body = 'AGENT OFFICE'
    curve.space_character = 1.18
    curve.resolution_u = 5
    curve.extrude = 0.034
    curve.bevel_depth = 0.012
    curve.bevel_resolution = 1
    obj = bpy.data.objects.new('sign_agent_office', curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.rotation_euler.x = math.pi / 2
    obj.data.materials.append(ao.mat(STEEL))
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    obj.scale = (3 / obj.dimensions.x,) * 3
    bpy.ops.object.convert(target='MESH')
    ao.origin_bottom_center(obj)
    vertices = obj.data.vertices
    left, right = min(v.co.x for v in vertices), max(v.co.x for v in vertices)
    height = max(v.co.z for v in vertices)
    while obj.data.uv_layers:
        obj.data.uv_layers.remove(obj.data.uv_layers[0])
    uv = obj.data.uv_layers.new(name='Sign UV')
    for loop in obj.data.loops:
        co = vertices[loop.vertex_index].co
        uv.uv[loop.index].vector = ((co.x - left) / (right - left), co.z / height)
    obj.data.uv_layers.active = uv
    return obj


def city():
    rng = random.Random(731)
    parts = []
    for row in range(3):
        for col in range(10):
            x = 2.1 * col + rng.uniform(-0.18, 0.18)
            y = 2.85 * row + rng.uniform(-0.30, 0.30)
            w, d = rng.uniform(1.04, 1.65), rng.uniform(1.25, 2.03)
            height = rng.uniform(1.4, 3.3) + row * 0.72
            if (col + row * 3) % 7 == 3:
                height += rng.uniform(0.7, 1.55)
            material = rng.choice((CONCRETE, 'M_plaster'))
            parts.append(block('Building', (w, d, height), (x, y, height / 2), material, bevel=0.01))
            style = (col + 2 * row) % 3
            if style == 0:
                top = height * 0.28
                parts.append(block('Setback tower', (w * 0.70, d * 0.72, top),
                                   (x - w * 0.085, y, height + top / 2), material, bevel=0.01))
                parts.append(block('Vertical glazing', (w * 0.30, 0.018, height * 0.82),
                                   (x - w * 0.13, y - d / 2, height * 0.53), SMOKED, bevel=0.004))
            else:
                for ratio in (0.39, 0.72):
                    parts.append(block('Glazing band', (w * 0.89, d * 0.85, height * 0.11),
                                       (x + w * 0.072, y - d * 0.08, height * ratio), SMOKED))
                if style == 1:
                    parts.append(block('Mechanical penthouse', (w * 0.55, d * 0.55, 0.23),
                                       (x, y + d * 0.12, height + 0.115), 'M_plaster', bevel=0.01))
    return ao.join(parts, 'city_backdrop')


def build():
    return [
        slab('floor_slab_1x1', False), slab('floor_slab_edge', True),
        block('wall_solid_1m', (1, 0.15, WALL), (0, 0, WALL / 2), 'M_plaster', bevel=0.006),
        glazed_wall('wall_window_1m', 0.15, 0.043, 0.052, GLASS, transom=0.90),
        glazed_wall('wall_glass_1m', 0.085, 0.021, 0.027, GLASS), door(),
        glazed_wall('wall_glass_smoked_1m', 0.085, 0.028, 0.038, SMOKED), railing(), stairs(),
        mezzanine(), column(), led_strip(), pendant(),
        block('base_plinth', (1, 0.60, 0.24), (0, 0, 0.12), DARK_CONCRETE, bevel=0.007),
        block('base_plinth_corner', (0.60, 0.60, 0.24), (0, 0, 0.12), DARK_CONCRETE, bevel=0.007),
        sign(), city(),
    ]


def place(asset, loc, angle=0, scale=(1, 1, 1)):
    obj = bpy.data.objects.new(asset.name, asset.data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location, obj.rotation_euler.z, obj.scale = loc, angle, scale
    return obj


def room(kit):
    objects = []

    def add(name, loc, angle=0, scale=(1, 1, 1)):
        objects.append(place(kit[name], loc, angle, scale))

    for i in range(6):
        for j in range(5):
            name = 'floor_slab_edge' if j == 4 else 'floor_slab_1x1'
            add(name, (i + 0.5, -j - 0.5, 0.24))
        add('wall_solid_1m', (i + 0.5, -0.075, 0.54), math.pi)
        add('base_plinth', (i + 0.5, 0.30, 0))
        add('base_plinth', (i + 0.5, -5.30, 0))
        add('floor_slab_edge', (i + 0.5, -0.5, 3.64))
    for j in range(5):
        # The first side module ends against the back wall's interior face.
        start = 0.15 if j == 0 else j
        width = j + 1 - start
        mid = start + width / 2
        add('wall_window_1m', (0.075, -mid, 0.54), -math.pi / 2, (width, 1, 1))
        name = 'door_glass_1m' if j == 3 else 'wall_glass_1m'
        add(name, (6 - 0.0425, -mid, 0.54), math.pi / 2, (width, 1, 1))
        for x in (-0.30, 6.30):
            add('base_plinth', (x, -j - 0.5, 0), math.pi / 2)
    for x in (-0.30, 6.30):
        for y in (0.30, -5.30):
            add('base_plinth_corner', (x, y, 0))
    for x in (1.5, 2.5, 3.5, 4.5):
        add('ceiling_led_strip', (x, -0.994, 3.594))
    add('pendant_lamp', (1.6, -0.90, 3.64 - 0.705))
    add('sign_agent_office', (3.17, -0.18, 2.24), scale=(0.76,) * 3)
    return objects


def overview(kit):
    tiles = [
        ('floor_slab_1x1', 'FLOOR SLAB', 1), ('floor_slab_edge', 'CUT EDGE', 1),
        ('base_plinth', 'PLINTH', 1), ('base_plinth_corner', 'PLINTH CORNER', 1),
        ('wall_solid_1m', 'SOLID WALL', 1), ('wall_window_1m', 'EXTERIOR WINDOW', 1),
        ('wall_glass_1m', 'GLASS WALL', 1), ('door_glass_1m', 'GLASS DOOR', 1),
        ('wall_glass_smoked_1m', 'SMOKED GLASS', 1), ('railing_glass_1m', 'GLASS RAILING', 1),
        ('mezzanine_frame', 'MEZZANINE FRAME', 1), ('column_steel', 'STEEL COLUMN', 1),
        ('ceiling_led_strip', 'LED STRIP', 1), ('pendant_lamp', 'PENDANT', 1),
        ('sign_agent_office', 'OFFICE SIGN', 1), ('stairs_wood', 'OAK STAIRS', 0.49),
        ('city_backdrop', 'CITY BACKDROP', 0.32),
    ]
    direction = Vector((1, -1, 1)).normalized()
    rotation = (-direction).to_track_quat('-Z', 'Y')
    screen_right = rotation @ Vector((1, 0, 0))
    screen_up = rotation @ Vector((0, 1, 0))
    ground_up = Vector((screen_up.x, screen_up.y, 0)) * 3
    row_centers = (7.35, 4.0, 0.46, -3.15, -7.07)
    caption_offsets = (0.76, 1.69, 1.69, 1.60, 2.30)
    objects = []
    for index, (name, label, scale) in enumerate(tiles):
        col, row = index % 4, index // 4
        x = (col - 1.5) * 3.70 if row < 4 else 0
        y = row_centers[row]
        asset = kit[name]
        flip = name == 'ceiling_led_strip'
        points = [Vector((v.co.x, -v.co.y, 0.046 - v.co.z)) if flip else v.co for v in asset.data.vertices]
        projected_up = [point.dot(screen_up) for point in points]
        projected_right = [point.dot(screen_right) for point in points]
        center_x = (min(projected_right) + max(projected_right)) * scale / 2
        center_y = (min(projected_up) + max(projected_up)) * scale / 2
        anchor = screen_right * (x - center_x) + ground_up * (y - center_y)
        tile = place(asset, anchor, scale=(scale,) * 3)
        if flip:
            tile.rotation_euler.x = math.pi
            tile.location.z = 0.046
        objects.append(tile)
        text = bpy.data.curves.new(label, 'FONT')
        text.body, text.align_x, text.size = label, 'CENTER', 0.19
        text.materials.append(ao.mat(STEEL))
        caption = bpy.data.objects.new(label, text)
        bpy.context.scene.collection.objects.link(caption)
        caption.location = screen_right * x + screen_up * (y - caption_offsets[row]) + direction * 15
        caption.rotation_euler = rotation.to_euler()
        caption.visible_shadow = False
        objects.append(caption)
    return objects


def render(name, objects, target, scale, res=(1280, 900)):
    ground = block('Preview ground', (120, 120, 0.02), (0, 0, -0.0105), CONCRETE, bevel=0)
    bpy.context.view_layer.update()
    ao.preview(BATCH, name, target=target, ortho_scale=scale, res=res)
    for obj in [ground, *objects]:
        bpy.data.objects.remove(obj, do_unlink=True)


def main():
    ao.reset_scene()
    kit = {obj.name: obj for obj in build()}
    entries = []
    for name, obj in kit.items():
        if obj.location.length:
            ao.origin_bottom_center(obj)
        entry = ao.export_glb([obj], f'{BATCH}/{name}.glb')
        entry['animations'] = []
        entries.append(entry)
    ao.write_manifest(BATCH, entries)
    for obj in kit.values():
        bpy.context.scene.collection.objects.unlink(obj)

    settings = bpy.context.scene.render
    settings.use_stamp_date = False
    settings.use_stamp_render_time = False
    # Preview-only emission keeps the diffusers readable under the architectural lighting.
    ao.mat('M_led_warm').node_tree.nodes.get('Principled BSDF').inputs['Emission Strength'].default_value = 1.2
    render('room', room(kit), (3, -2.5, 1.50), 12.5)
    render('stairs', [place(kit['stairs_wood'], (0, 0, 0))], (0, 0, 1.94), 8.8)
    render('city', [place(kit['city_backdrop'], (0, 0, 0))], (0, 0, 2.0), 26.5, (1500, 950))
    render('all', overview(kit), (0, 0, -0.48), 20.1, (1500, 1720))


if __name__ == '__main__':
    ao.run(main)
