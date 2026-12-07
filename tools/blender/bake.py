"""Bake the approved office into color-managed, unlit glTF light atlases."""

import argparse
import json
import math
import os
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import office


ASSETS = office.ASSETS
PREVIEWS = ASSETS / '_preview'
DEST = ASSETS / 'office'
WORK = Path(office.ao.REPO) / '.tmp' / 'dispatch' / 'S8e-bake' / 'artifacts'
DIMENSIONS = {
    'floor': (4096, 2048),
    'walls': (4096, 2048),
    'mezzanine': (2048, 2048),
    'desks': (4096, 2048),
    'furniture': (4096, 2048),
    'recreation': (2048, 2048),
    'upper': (2048, 2048),
}
GLASS = {'M_glass', 'M_glass_smoked', 'M_glass_board'}
RAYS = ('visible_diffuse', 'visible_glossy', 'visible_transmission', 'visible_shadow', 'visible_volume_scatter')
BAKE_UV = 'BakeUV'
SOURCE_UV = 'SourceUV'
GENERATED = 'SourceGenerated'
MARGIN = 32
# Thousands of tiny islands: a fractional margin as wide as the bake dilation would shrink them to nothing.
PACK_MARGIN = 4
SAMPLE_POINTS = {
    'floor': [(551, 728), (769, 606), (818, 749), (1150, 844), (1537, 914)],
    'walls': [(748, 91), (829, 155), (860, 326), (1353, 625), (1460, 686)],
}


def log(message):
    print(f'[bake] {message}', flush=True)


def gltf(vector):
    return [float(vector.x), float(vector.z), -float(vector.y)]


def activate(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def join(objects, name):
    activate(objects)
    if len(objects) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = name
    obj.data.name = name
    return obj


def source_mesh(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
    for i, slot in enumerate(evaluated.material_slots):
        if i < len(mesh.materials):
            # Evaluated IDs are owned by the dependency graph and may be freed on refresh.
            mesh.materials[i] = slot.material.original if slot.material else None
    if mesh.uv_layers:
        mesh.uv_layers.active.name = SOURCE_UV
        for layer in list(mesh.uv_layers):
            if layer.name != SOURCE_UV:
                mesh.uv_layers.remove(layer)
    else:
        mesh.uv_layers.new(name=SOURCE_UV)
    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get('co', coords)
    points = coords.reshape(-1, 3)
    if len(points):
        low = points.min(axis=0)
        generated = (points - low) / np.maximum(points.max(axis=0) - low, 1e-7)
        attr = mesh.attributes.new(GENERATED, 'FLOAT_VECTOR', 'POINT')
        attr.data.foreach_set('vector', generated.ravel())
    mesh.transform(obj.matrix_world)
    return mesh


def subset(mesh, face_ids):
    result = mesh.copy()
    bm = bmesh.new()
    bm.from_mesh(result)
    bmesh.ops.delete(bm, geom=[face for face in bm.faces if face.index not in face_ids], context='FACES')
    bm.to_mesh(result)
    bm.free()
    return result


def make_object(mesh, name, scene, rays=None):
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if rays is not None:
        for prop, value in zip(RAYS, rays):
            setattr(obj, prop, value)
    return obj


def preserve_generated(materials):
    for material in materials:
        if not material or not material.use_nodes:
            continue
        tree = material.node_tree
        for coord in [node for node in tree.nodes if node.type == 'TEX_COORD']:
            links = list(coord.outputs['Generated'].links)
            if links:
                original = tree.nodes.new('ShaderNodeAttribute')
                original.attribute_name = GENERATED
                for link in links:
                    tree.links.new(original.outputs['Vector'], link.to_socket)


def create_scene(quick):
    areas = {}

    def track(area, objects):
        if area == 'people':
            for obj in objects:
                obj.hide_render = True
        else:
            areas.update({obj: area for obj in objects if obj.type in {'MESH', 'FONT'}})

    scene, context = office.assemble(quick, on_build=track)
    # The compositor belongs to the camera render, not Cycles' surface bake.
    scene.compositing_node_group = None
    scene.render.use_persistent_data = False
    scene.render.resolution_percentage = 100
    bpy.context.view_layer.update()
    return scene, context, areas


def cameras(scene):
    cameras = {name: office.camera_at(scene, name, points, pad)
               for name, points, pad in office.camera_views() if name in {'hero', 'still'}}
    bpy.context.view_layer.update()
    specs = {}
    for name, camera in cameras.items():
        up = camera.matrix_world.to_3x3() @ Vector((0, 1, 0))
        target = camera.location - office.VIEW * 41
        specs[name] = dict(type='ortho', position=gltf(camera.location), target=gltf(target),
                           up=gltf(up), orthoScale=camera.data.ortho_scale, aspect=1920 / 1080)
    return cameras, specs


def material_name(material):
    return material.name.split('.', 1)[0] if material else ''


def prepare(scene, context, areas):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    linked_lights = {obj: obj.light_linking.receiver_collection for obj in scene.objects
                     if obj.type == 'LIGHT' and obj.light_linking.receiver_collection}
    links = sorted(set(linked_lights.values()), key=lambda c: c.name)
    memberships = {source: index for index, source in enumerate(links)}
    replacement_links = [bpy.data.collections.new(f'Bake {source.name}') for source in links]
    frozen = []
    for obj, area in sorted(areas.items(), key=lambda item: item[0].name):
        if not obj.hide_render:
            rays = tuple(getattr(obj, field) for field in RAYS)
            membership = tuple(i for i, collection in enumerate(links) if obj.name in collection.objects)
            frozen.append((obj, area, rays, membership, source_mesh(obj, depsgraph)))
    for light in linked_lights:
        light.light_linking.receiver_collection = None
    buckets = defaultdict(list)
    dynamic, materials = [], set()
    serial = defaultdict(int)
    placements = {
        next(obj for obj, area in areas.items() if area == 'desks' and obj.name.startswith('desk_exec.')): 'lead-1',
        next(obj for obj, area in areas.items() if area == 'furniture' and obj.name.startswith('sofa_3.')): 'sofa',
    }
    for obj, source, ray_flags, membership, mesh in frozen:
        if not len(mesh.polygons):
            bpy.data.meshes.remove(mesh)
            continue
        materials.update(mesh.materials)
        names = [material_name(mat) for mat in mesh.materials]
        parts = defaultdict(set)
        for face in mesh.polygons:
            name = names[face.material_index]
            if name == 'M_screen' and source == 'desks':
                key = 'SCREEN'
            elif name in GLASS:
                key = 'GLASS'
            elif name == 'M_status' and any(part.name.startswith('server_rack')
                                               for part in (obj, obj.parent) if part):
                key = 'LED'
            elif obj.name.startswith('Continuous floor deck') and face.normal.z > .9999 and abs(face.center.z) < .0001:
                key = 'floor'
            else:
                key = 'mezzanine' if obj.name.startswith('stairs_wood') else source
            parts[key].add(face.index)
        for group, indices in parts.items():
            part = mesh if len(parts) == 1 else subset(mesh, indices)
            result = make_object(part, f'{obj.name} {group}', scene, ray_flags)
            if group in {'GLASS', 'SCREEN', 'LED'}:
                if group == 'SCREEN':
                    center = sum((v.co for v in part.vertices), Vector()) / len(part.vertices)
                    desk = min(context.desks, key=lambda d: (office.blender(d['pos']) - center).length_squared)
                    key = desk['id']
                    result['deskId'] = key
                else:
                    key = obj.name.replace('.', '_').replace(' ', '_')
                serial[group, key] += 1
                result.name = f'{group}_{key}_{serial[group, key]}'
                dynamic.append(result)
                for i in membership:
                    replacement_links[i].objects.link(result)
            else:
                placement = placements.get(obj)
                if placement:
                    result['layoutPosition'] = gltf(obj.matrix_world.translation)
                buckets[group, ray_flags, membership, placement].append(result)
        if len(parts) > 1:
            bpy.data.meshes.remove(mesh)
        obj.hide_render = True
    preserve_generated(materials)
    groups = defaultdict(list)
    for (group, rays, membership, placement), objects in buckets.items():
        name = f'PLACEMENT_{placement}' if placement else f'Room_{group}_{len(groups[group]) + 1}'
        target = join(objects, name)
        target.data.uv_layers[SOURCE_UV].active_render = True
        target.data.uv_layers.new(name=BAKE_UV, do_init=False)
        for prop, flag in zip(RAYS, rays):
            setattr(target, prop, flag)
        for i in membership:
            replacement_links[i].objects.link(target)
        groups[group].append(target)
    for light, previous in linked_lights.items():
        light.light_linking.receiver_collection = replacement_links[memberships[previous]]
    log('bake targets: ' + ', '.join(f'{key}={len(groups[key])}' for key in DIMENSIONS))
    log(f'{len(dynamic)} live surfaces, {sum(office.ao.tris(obj) for group in groups.values() for obj in group):,} room tris')
    log('live surfaces: ' + ', '.join(obj.name for obj in dynamic if not obj.name.startswith('GLASS_')))
    bpy.context.view_layer.update()
    return groups, dynamic


def unwrap(objects, group, width, height, margin):
    for obj in objects:
        obj.data.uv_layers.active = obj.data.uv_layers[BAKE_UV]
    if group == 'floor':
        width_m, depth_m = office.ROOM['width'], office.ROOM['depth']
        density = min((width - 2 * (margin + 8)) / width_m, (height - 2 * (margin + 8)) / depth_m)
        for obj in objects:
            uv = obj.data.uv_layers[BAKE_UV].uv
            for loop in obj.data.loops:
                point = obj.data.vertices[loop.vertex_index].co
                uv[loop.index].vector = (.5 + (point.x - width_m / 2) * density / width,
                                         .5 + (-point.y - depth_m / 2) * density / height)
        return density
    activate(objects)
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(76), island_margin=0, correct_aspect=False)
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION',
                           margin=PACK_MARGIN / max(width, height), shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')


def bake_atlas(scene, objects, group, size, margin, glossy=False):
    image = bpy.data.images.new(f'{group} linear', *size, alpha=True, float_buffer=True)
    image.colorspace_settings.name = 'Linear Rec.709'
    materials = set(mat for obj in objects for mat in obj.data.materials if mat)
    for material in materials:
        tree = material.node_tree
        node = tree.nodes.get('Light atlas target') or tree.nodes.new('ShaderNodeTexImage')
        node.name = 'Light atlas target'
        node.image = image
        tree.nodes.active = node
    bpy.context.view_layer.update()
    activate(objects)
    passes = {'DIRECT', 'INDIRECT', 'COLOR', 'DIFFUSE', 'EMIT'}
    if glossy:
        passes.add('GLOSSY')
    start = time.perf_counter()
    bpy.ops.object.bake(type='COMBINED', pass_filter=passes, margin=margin, margin_type='EXTEND',
                        use_clear=False, use_selected_to_active=False, uv_layer=BAKE_UV)
    log(f'{group} {size[0]}×{size[1]} {"glossy" if glossy else "diffuse"}: {time.perf_counter() - start:.1f}s')
    return image


def args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--floor-pass', choices=('diffuse', 'glossy'), default='glossy')
    parser.add_argument('--check-still', type=Path)
    return parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])


def denoiser():
    scene = bpy.data.scenes.new('Atlas denoising')
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'OPEN_EXR'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '16'
    scene.render.filepath = str(WORK / 'atlas-linear.exr')
    scene.camera = bpy.data.objects.new('Compositor camera', bpy.data.cameras.new('Compositor camera'))
    scene.collection.objects.link(scene.camera)
    tree = bpy.data.node_groups.new('Denoise the float atlas', 'CompositorNodeTree')
    scene.compositing_node_group = tree
    tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    source = tree.nodes.new('CompositorNodeImage')
    clean = tree.nodes.new('CompositorNodeDenoise')
    output = tree.nodes.new('NodeGroupOutput')
    tree.links.new(source.outputs['Image'], clean.inputs['Image'])
    tree.links.new(clean.outputs['Image'], output.inputs['Image'])
    return scene, source


def save_linear(scene, image, name):
    target = WORK / f'{name}-raw.exr'
    scene.render.image_settings.file_format = 'OPEN_EXR'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '16'
    image.save_render(str(target), scene=scene)
    return target


def texture_files(path, pipeline, scene, name):
    compositor, source = pipeline
    image = bpy.data.images.load(str(path), check_existing=False)
    size = tuple(image.size)
    compositor.render.resolution_x, compositor.render.resolution_y = size
    source.image = image
    bpy.ops.render.render(write_still=True, scene=compositor.name)
    source.image = None
    clean = bpy.data.images.load(compositor.render.filepath, check_existing=False)
    scene.render.image_settings.file_format = 'WEBP'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.quality = 90
    high, low = (WORK / f'{name}-{resolution}.webp' for resolution in ('high', 'low'))
    clean.save_render(str(high), scene=scene)
    clean.scale(size[0] // 2, size[1] // 2)
    clean.save_render(str(low), scene=scene)
    bpy.data.images.remove(clean)
    bpy.data.images.remove(image)
    return high, low


def assign_atlases(groups):
    materials = {}
    for group, objects in groups.items():
        material = bpy.data.materials.new(f'BAKED_{group}')
        material.use_nodes = True
        shader = office.shader(material)
        shader.inputs['Roughness'].default_value = 1
        tree = material.node_tree
        texture = tree.nodes.new('ShaderNodeTexImage')
        texture.extension = 'EXTEND'
        tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
        materials[group] = (material, texture)
        for obj in objects:
            obj.data.uv_layers.remove(obj.data.uv_layers[SOURCE_UV])
            obj.data.uv_layers[BAKE_UV].active_render = True
            obj.data.materials.clear()
            obj.data.materials.append(material)
            if 'layoutPosition' in obj:
                origin = office.blender(obj['layoutPosition'])
                obj.data.transform(Matrix.Translation(-origin))
                obj.location = origin
    return materials


def export_glb(path, objects):
    activate(objects)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                              export_image_format='AUTO', export_image_quality=90, export_extras=True,
                              export_normals=False, export_animations=False, export_skins=False, export_morph=False,
                              export_cameras=False, export_lights=False, export_draco_mesh_compression_enable=False)
    data = path.read_bytes()
    json_size = struct.unpack_from('<I', data, 12)[0]
    graph = json.loads(data[20:20 + json_size])
    # Preserve the exported base-color map when opting out of glTF lighting.
    for material in graph['materials']:
        if material['name'].startswith('BAKED_'):
            if 'baseColorTexture' not in material['pbrMetallicRoughness']:
                raise RuntimeError(f'Missing atlas for {material["name"]}')
            material.setdefault('extensions', {})['KHR_materials_unlit'] = {}
    for key in ('extensionsUsed', 'extensionsRequired'):
        graph.setdefault(key, []).append('KHR_materials_unlit')
    payload = json.dumps(graph, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    payload += b' ' * (-len(payload) % 4)
    binary = data[20 + json_size:]
    path.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 20 + len(payload) + len(binary),
                                 len(payload), b'JSON') + payload + binary)
    sizes = {image['name']: graph['bufferViews'][image['bufferView']]['byteLength'] for image in graph['images']}
    tris = sum(graph['accessors'][primitive['indices']]['count'] // 3
               for mesh in graph['meshes'] for primitive in mesh['primitives'])
    info = dict(file=path.name, bytes=path.stat().st_size, tris=tris, textureBytes=sum(sizes.values()))
    log(str(info))
    return graph, info


def preview(scene, camera, groups, materials, path):
    objects = {obj for parts in groups.values() for obj in parts}
    for obj in scene.objects:
        if obj.type != 'CAMERA':
            obj.hide_render = obj not in objects
    studio = scene.world.node_tree.nodes['Background']
    studio.inputs['Color'].default_value = (*office.ao.hex_rgb('#151B29'), 1)
    studio.inputs['Strength'].default_value = 1
    for material, texture in materials.values():
        tree = material.node_tree
        emit = tree.nodes.new('ShaderNodeEmission')
        tree.links.new(texture.outputs['Color'], emit.inputs['Color'])
        tree.links.new(emit.outputs[0], tree.nodes.get('Material Output').inputs['Surface'])
    scene.camera = camera
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def read_png(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)


def compare(reference, baked, destination=None):
    left, right = read_png(reference), read_png(baked)
    if destination:
        pixels = np.concatenate((left, right), axis=1)
        image = bpy.data.images.new('Approved hero and baked hero', pixels.shape[1], pixels.shape[0], alpha=False)
        image.pixels.foreach_set(pixels.ravel())
        image.filepath_raw = str(destination)
        image.file_format = 'PNG'
        image.save()
        bpy.data.images.remove(image)
    report = {}
    for group, points in SAMPLE_POINTS.items():
        means = []
        for frame in (left, right):
            patches = [frame[1079 - y - 5:1080 - y + 5, x - 5:x + 6, :3] for x, y in points]
            means.append(np.array([patch.mean(axis=(0, 1)) * 255 for patch in patches]))
        report[group] = dict(points=points, referenceRGB=means[0].mean(axis=0).round(1).tolist(),
                             bakedRGB=means[1].mean(axis=0).round(1).tolist())
    log(f'Hero patch RGB on 8-bit sRGB: {report}')
    return report


def make_atlases(scene, groups, options):
    raw, atlas_info = {}, []
    alternate_raw = None
    sizes = {group: tuple(axis // 8 for axis in size) if options.probe else size
             for group, size in DIMENSIONS.items()}
    margin = MARGIN // 8 if options.probe else MARGIN
    for group, size in sizes.items():
        log(f'Unwrapping {group}')
        density = unwrap(groups[group], group, *size, margin)
        if density:
            log(f'Floor density: {density:.1f} px/m')
    for group, size in sizes.items():
        glossy = group == 'floor' and options.floor_pass == 'glossy'
        if options.probe and group == 'floor':
            image = bake_atlas(scene, groups[group], group, size, margin, not glossy)
            alternate_raw = save_linear(scene, image, 'floor-alternate')
        image = bake_atlas(scene, groups[group], group, size, margin if group == 'floor' else min(margin, 6), glossy)
        raw[group] = save_linear(scene, image, group)
        atlas_info.append(dict(name=f'BAKED_{group}', group=group, high=list(size),
                               low=[axis // 2 for axis in size]))
    pipeline = denoiser()
    files = {group: texture_files(path, pipeline, scene, group) for group, path in raw.items()}
    alternate = texture_files(alternate_raw, pipeline, scene, 'floor-alternate')[0] if alternate_raw else None
    return files, atlas_info, alternate


def main():
    options = args()
    if options.check_still:
        first = read_png(PREVIEWS / 'office-still.png')
        second = read_png(options.check_still.resolve())
        delta = np.abs(first[:, :, :3] - second[:, :, :3]) * 255
        log(f'Still RGB difference / 255: mean {delta.mean():.4f}, '
            f'99th percentile {np.percentile(delta, 99):.1f}, '
            f'pixels with any channel > 5: {(delta.max(axis=2) > 5).mean():.3%}')
        return
    WORK.mkdir(parents=True, exist_ok=True)
    office.SCRATCH = WORK
    os.environ.setdefault('OPTIX_CACHE_PATH', str(WORK))
    scene, context, areas = create_scene(options.probe)
    views, specs = cameras(scene)
    groups, dynamic = prepare(scene, context, areas)
    scene.cycles.samples = 8 if options.probe else 96
    scene.cycles.adaptive_threshold = .07 if options.probe else .02
    files, atlases, alternate = make_atlases(scene, groups, options)
    materials = assign_atlases(groups)
    room = [obj for parts in groups.values() for obj in parts]
    for material in {slot.material for obj in dynamic for slot in obj.material_slots}:
        if material_name(material) == 'M_screen':
            for node in material.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image and node.image.name.startswith('Procedural preview'):
                    node.image.colorspace_settings.name = 'Linear Rec.709'
                    node.image.pack()
    output = WORK if options.probe else DEST
    previews = WORK if options.probe else PREVIEWS
    models = {}
    for index, (key, filename) in enumerate((('low', 'office_baked_low.glb'), ('high', 'office_baked.glb'))):
        for group, (_, texture) in materials.items():
            texture.image = bpy.data.images.load(str(files[group][1 - index]), check_existing=False)
            texture.image.colorspace_settings.name = 'sRGB'
        graph, models[key] = export_glb(output / filename, room + dynamic)
    preview_path = previews / 'office-baked-preview.png'
    preview(scene, views['hero'], groups, materials, preview_path)
    reference = PREVIEWS / 'office-hero.png'
    patches = compare(reference, preview_path, previews / 'office-bake-compare.png')
    if alternate:
        materials['floor'][1].image = bpy.data.images.load(str(alternate), check_existing=False)
        alternate_path = previews / 'office-baked-floor-alternate.png'
        preview(scene, views['hero'], groups, materials, alternate_path)
        compare(reference, alternate_path)
    if not options.probe:
        limits = {'high': 45_000_000, 'low': 15_000_000}
        for key, model in models.items():
            if model['bytes'] > limits[key] or model['tris'] > 300_000:
                raise RuntimeError(f'{key} exceeds the GLB budget: {model}')
        surfaces = {prefix: [dict(name=obj.name, deskId=obj['deskId']) if prefix == 'SCREEN' else obj.name
                             for obj in dynamic if obj.name.startswith(prefix + '_')]
                    for prefix in ('SCREEN', 'GLASS', 'LED')}
        manifest = dict(models=models, atlases=atlases, nodes=surfaces, comparison=patches,
                        floorPass=options.floor_pass,
                        renderer='Baked base-color atlases are display-referred sRGB. Respect KHR_materials_unlit '
                                 'and set Three.js material.toneMapped = false on BAKED_ materials.')
        (DEST / 'bake.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        layout_path = DEST / 'layout.json'
        layout = json.loads(layout_path.read_text(encoding='utf-8'))
        layout['cameras'] = specs
        layout_path.write_text(json.dumps(layout, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    office.ao.run(main)
