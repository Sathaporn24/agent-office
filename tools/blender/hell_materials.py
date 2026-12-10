"""Bake Hell PBR maps using periodic UV fields, then render 2x2 tiling swatches."""

import json
import math
import sys
from itertools import product
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ao_common as ao
import materials as modern
from hell_palette import HELL_EMISSIVE, HELL_PALETTE, register


TEXTURES = Path('hell/textures')
CRACK_COLOR = '#FF5A1F'
TEXTURE_BUDGET = 8_000_000


def tint(hex_color):
    return (*ao.hex_rgb(hex_color), 1)


def basalt(s, base, rough):
    edge = s.cells(3.7, 23.2)
    grain = s.noise(8, 8, 1.2, detail=1)
    pits = s.ramp(s.noise(21, 21, 7.1, detail=0), 0.27, 0.47)
    faces = s.ramp(edge, 0.018, 0.095)
    height = s.add(s.scale(faces, 0.59), s.add(s.scale(grain, 0.28), s.scale(pits, 0.13)))
    shade = s.add(s.scale(grain, 1.09, 0.34), s.add(s.scale(pits, 0.13), s.scale(faces, 0.19)))
    color = s.color_scale(base, shade)
    roughness = s.scale(pits, -0.1, rough + 0.04)
    return color, roughness, height


def stone_face(s, base, rough):
    grain = s.noise(5, 6, 24.6, detail=1)
    pits = s.ramp(s.noise(17, 17, 8.3, detail=0), 0.27, 0.48)
    height = s.add(s.scale(grain, 0.73), s.scale(pits, 0.27))
    return s.color_scale(base, s.scale(height, 0.82, 0.60)), s.scale(pits, -0.09, rough + 0.04), height


def clip_cell(vertices, site, neighbor):
    axis = neighbor - site
    midpoint = (site + neighbor) / 2
    clipped = []
    for start, end in zip(vertices, np.roll(vertices, -1, axis=0)):
        before, after = (start - midpoint) @ axis, (end - midpoint) @ axis
        if before <= 0:
            clipped.append(start)
        if (before < 0 < after) or (after < 0 < before):
            clipped.append(start + (end - start) * before / (before - after))
    return np.asarray(clipped)


def fracture_paths(rng):
    grid = np.asarray(list(product(range(3), repeat=2)), dtype=float)
    sites = (grid + 0.5 + rng.uniform(-0.28, 0.28, grid.shape)) / 3
    neighbors = np.concatenate([sites + offset for offset in product((-1, 0, 1), repeat=2)])
    box = np.asarray([[-1, -1], [1, -1], [1, 1], [-1, 1]], dtype=float)
    edges, branches = {}, []
    for site in sites:
        vertices = site + box
        for neighbor in neighbors:
            if np.any(neighbor != site):
                vertices = clip_cell(vertices, site, neighbor)
        assert np.ptp(vertices, axis=0).min() > 1 / 6, 'Fracture cell is too small'
        longest, branch_start = 0, None
        for start, end in zip(vertices, np.roll(vertices, -1, axis=0)):
            # Identify shared edges in the same periodic copy before giving them angular bends.
            shift = np.floor((start + end) / 2)
            a, b = sorted(map(tuple, np.round([start - shift, end - shift], 8)))
            key = (a, b)
            a, b = np.asarray(a), np.asarray(b)
            delta = b - a
            length = np.linalg.norm(delta)
            if length < 1e-7:
                continue
            if key not in edges:
                across = np.array([-delta[1], delta[0]]) / length
                bends = a + np.array([[0.33], [0.71]]) * delta
                bends += rng.uniform(-1, 1, (2, 1)) * min(length * 0.15, 0.024) * across
                edges[key] = np.vstack((a, bends, b))
            if length > longest:
                longest, branch_start = length, edges[key][1] + shift
        toward = site - branch_start
        sideways = np.array([-toward[1], toward[0]])
        elbow = branch_start + 0.19 * toward + rng.uniform(-0.20, 0.20) * sideways
        tip = branch_start + rng.uniform(0.38, 0.62) * toward + rng.uniform(-0.18, 0.18) * sideways
        branches.append(np.vstack((branch_start, elbow, tip)))
    return list(edges.values()), branches


def smooth_unit(values):
    values = np.clip(values, 0, 1)
    return values * values * (3 - 2 * values)


def draw_fracture(groove, emission, points, widths, lit):
    size = len(groove)
    points = points * size
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    offsets = np.concatenate(([0], np.cumsum(lengths)))
    for index, (start, end, length) in enumerate(zip(points, points[1:], lengths)):
        xmin, ymin = np.floor(np.minimum(start, end) - 7).astype(int)
        xmax, ymax = np.ceil(np.maximum(start, end) + 7).astype(int)
        x, y = np.arange(xmin, xmax), np.arange(ymin, ymax)
        dx, dy = x[None, :] + 0.5 - start[0], y[:, None] + 0.5 - start[1]
        segment = end - start
        t = np.clip((dx * segment[0] + dy * segment[1]) / length**2, 0, 1)
        distance = np.hypot(dx - t * segment[0], dy - t * segment[1])
        width = widths[index] + t * (widths[index + 1] - widths[index])
        # Wrapped pixel coordinates give both maps the same genuine texture across each join.
        patch = np.ix_(y % size, x % size)
        recess = smooth_unit((width + 1.9 - distance) / 2.6)
        groove[patch] = np.maximum(groove[patch], recess)
        if lit is not None:
            along = (offsets[index] + t * length) / offsets[-1]
            light = smooth_unit((width + 0.7 - distance) / (0.7 + 0.66 * width))
            end_fade = np.minimum(along - lit[0], lit[1] - along) * offsets[-1]
            glow = light * smooth_unit(end_fade / 4.0)
            emission[patch] = np.maximum(emission[patch], glow)


def stone_fractures(size):
    rng = np.random.default_rng(5926)
    main, branches = fracture_paths(rng)
    paths = main + branches
    lengths = [np.linalg.norm(np.diff(path, axis=0), axis=1).sum() for path in paths]
    budget = 0.60 * sum(lengths)
    lit = {}
    # Reserve light for three short branches, then spread the rest over shuffled main fractures.
    order = list(rng.permutation(len(branches))[:3] + len(main)) + list(rng.permutation(len(main)))
    for index in order:
        portion = min(budget / lengths[index], rng.uniform(0.77, 0.98) if index < len(main) else 0.58)
        start = rng.uniform(0, 1 - portion) if index < len(main) else 0
        lit[index] = (start, start + portion)
        budget -= portion * lengths[index]
        if budget < 1e-7:
            break
    assert budget < 1e-7, 'Could not allocate 60% of the crack network to emission'

    groove = np.zeros((size, size), dtype=np.float32)
    emission = np.zeros_like(groove)
    for index, path in enumerate(paths):
        widths = rng.uniform(1.55, 2.95, len(path)) if index < len(main) else (1.25, 0.83, 0.12)
        draw_fracture(groove, emission, path, widths, lit.get(index))
    return groove, emission


def obsidian(s, base, rough):
    facets = s.cells(4.5, 43.1)
    # Integer UV frequencies keep the broad diagonal ribbons continuous across both wraps.
    phase = s.scale(s.add(s.x, s.scale(s.y, 2)), math.tau)
    band = s.ramp(s.math('COSINE', phase), 0.58, 0.92)
    reflection = s.product(band, s.ramp(facets, 0.005, 0.048))
    color = s.mix_color((*base, 1), tint('#312232'), s.scale(reflection, 0.78))
    return color, s.scale(reflection, -0.105, rough), s.scale(reflection, 0.5)


def edge_band(s, axis):
    return s.scale(s.math('COSINE', s.scale(axis, math.tau)), 0.5, 0.5)


def oxidized(s, base, rough, copper=False):
    body = s.noise(5, 5, 11.1, detail=1)
    if copper:
        patches = s.noise(8, 10, 192.5, detail=1)
        mask = s.ramp(patches, 0.59, 0.69)
        accent = '#4E7A6A'
    else:
        patches = s.noise(4.7, 6.1, 48.9, detail=1)
        edge = s.math('MAXIMUM', edge_band(s, s.x), edge_band(s, s.y))
        mask = s.ramp(s.add(patches, s.scale(edge, 0.32)), 0.74, 0.86)
        accent = '#6B3A2A'
    metal = s.color_scale(base, s.scale(body, 0.5, 0.75))
    color = s.mix_color(metal, tint(accent), mask)
    return color, s.scale(mask, 0.31 if copper else 0.25, rough), s.add(body, mask)


def gold(s, base, rough):
    broad = s.noise(2, 4, 17.2, detail=0)
    return s.color_scale(base, s.scale(broad, 0.12, 0.94)), s.scale(broad, 0.04, rough - 0.02), broad


def bone(s, base, rough):
    clouds = s.noise(4, 5, 31.5, detail=1)
    dapple = s.ramp(clouds, 0.28, 0.67)
    return s.mix_color(tint('#B3A185'), (*base, 1), dapple), s.scale(dapple, -0.11, rough + 0.05), clouds


def paper(s, base, rough):
    paper_grain = s.noise(10, 10, 26.8, detail=1)
    patches = s.noise(8, 9, 71.4, detail=1)
    stain = s.ramp(patches, 0.53, 0.67)
    darker = s.ramp(patches, 0.64, 0.75)
    color = s.color_scale(base, s.scale(paper_grain, 0.21, 0.96))
    color = s.mix_color(color, tint('#AE8544'), s.scale(stain, 0.65))
    color = s.mix_color(color, tint('#795136'), s.scale(darker, 0.30))

    # Repeated baselines plus dry, broken ink read as rows of writing on small world-UV props.
    phase = s.scale(s.y, math.tau * 30)
    rows = s.ramp(s.math('COSINE', phase), 0.75, 0.98)
    marks = s.ramp(s.noise(47, 31, 54.2, detail=0), 0.39, 0.62)
    gaps = s.ramp(s.noise(8, 30, 19.6, detail=0), 0.31, 0.53)
    ink = s.product(rows, s.product(marks, gaps))
    return s.mix_color(color, tint('#80705A'), s.scale(ink, 0.31)), s.scale(stain, 0.055, rough), paper_grain


def cloth(s, base, rough):
    warp, weft = [s.wave(s.scale(axis, math.tau * 20)) for axis in (s.x, s.y)]
    twill = s.add(s.scale(warp, 0.45), s.scale(weft, 0.55))
    fold = s.noise(4, 6, 44.7, detail=0)
    height = s.add(s.scale(fold, 0.69), s.scale(twill, 0.31))
    return s.color_scale(base, s.scale(height, 0.95, 0.53)), s.scale(twill, 0.075, rough - 0.04), height


# Tile lengths are in world metres. Relief is the bump amplitude in metres.
RECIPES = {
    'H_basalt': (1.0, 0.004, basalt, ()),
    'H_basalt_dark': (1.0, 0.004, basalt, ()),
    'H_obsidian': (1.0, 0.00065, obsidian, ()),
    'H_cracked_stone': (1.0, 0.006, stone_face, ()),
    'H_iron_rust': (0.5, 0.001, oxidized, ()),
    'H_copper': (0.8, 0.001, oxidized, (True,)),
    'H_gold_trim': (0.45, 0.0002, gold, ()),
    'H_bone': (0.4, 0.001, bone, ()),
    'H_paper_old': (1.0, 0.00025, paper, ()),
    'H_cloth_red': (0.5, 0.0012, cloth, ()),
}


def bake_maps(name, plane, target_image):
    tile, depth, recipe, options = RECIPES[name]
    color, rough, _ = HELL_PALETTE[name]
    material = ao.mat(name)
    plane.data.materials.clear()
    plane.data.materials.append(material)
    surface = modern.Surface(material)
    albedo, roughness, height = recipe(surface, ao.hex_rgb(color), rough, *options)
    target = surface.node('ShaderNodeTexImage')
    target.image = target_image
    reflectance = modern.bake_emission(surface, target, albedo)
    signals = surface.node('ShaderNodeCombineColor', Red=roughness, Green=height)
    fields = modern.bake_emission(surface, target, signals.outputs['Color'])
    rough_field, height_field = fields[..., 0], fields[..., 1]
    if name == 'H_cracked_stone':
        groove, glow = stone_fractures(len(fields))
        weight = (0.83 * groove)[..., None]
        reflectance = reflectance * (1 - weight) + np.asarray(ao.hex_rgb('#21151A')) * weight
        height_field = height_field - 0.39 * groove
        rough_field = np.clip(rough_field + 0.08 * groove, 0, 1)
    maps = {
        'albedo': reflectance,
        'normal': modern.normal_vectors(height_field, depth / tile),
        'rough': np.repeat(rough_field[..., None], 3, axis=-1),
    }
    if name == 'H_cracked_stone':
        maps['emissive'] = np.repeat(glow[..., None], 3, axis=-1)
    return maps


def save_map(scene, name, kind, suffix, pixels):
    if kind == 'emissive':
        linear = pixels[..., :1] * np.asarray(ao.hex_rgb(CRACK_COLOR))
        rgb = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    else:
        rgb = modern.encode(name, kind, pixels)
    size = len(pixels)
    path = TEXTURES / f'{name}_{kind}_{suffix}.webp'
    image = bpy.data.images.new(path.stem, size, size, alpha=False, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., :3] = rgb
    image.pixels.foreach_set(rgba.ravel())
    image.file_format = 'WEBP'
    output = str(Path(ao.ASSETS) / path)
    image.save_render(output, scene=scene)
    bpy.data.images.remove(image)
    if kind == 'emissive':
        saved = bpy.data.images.load(output)
        saved.colorspace_settings.name = 'Non-Color'
        saved.pixels.foreach_get(rgba.ravel())
        bpy.data.images.remove(saved)
        encoded = np.rint(rgba[..., :3] * 255)
        peak = np.array([int(CRACK_COLOR[i:i + 2], 16) for i in (1, 3, 5)])
        reds = encoded[..., 0]
        if reds.min() != 0 or reds.max() != 255 or np.unique(reds).size < 100 or np.any(encoded > peak):
            raise ValueError(f'{path} must preserve black stone and feathered {CRACK_COLOR} fissures')
    return path.as_posix()


def bake_library():
    scene = bpy.context.scene
    modern.configure_bake(scene)
    if scene.render.image_settings.file_format != 'WEBP':
        raise RuntimeError('Hell textures require WebP export')
    folder = Path(ao.ASSETS) / TEXTURES
    folder.mkdir(parents=True, exist_ok=True)
    bpy.ops.mesh.primitive_plane_add(size=1)
    plane = bpy.context.object
    size = modern.BAKE_SIZE
    image = bpy.data.images.new('Hell bake target', size, size, alpha=False, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'

    items, entries = [], {}
    for name, (color, rough, metal) in HELL_PALETTE.items():
        entry = {'color': color, 'roughness': rough, 'metalness': metal}
        entries[name] = entry
        if name in HELL_EMISSIVE:
            entry['emissive'] = color
        if name not in RECIPES:
            continue
        print(f'[hell] Baking {name}', flush=True)
        maps = bake_maps(name, plane, image)
        high = {kind: save_map(scene, name, kind, '1k', values) for kind, values in maps.items()}
        low = [save_map(scene, name, kind, '512', modern.shrink(values)) for kind, values in maps.items()]
        files = [*high.values(), *low]
        items.append({'file': high['albedo'], 'maps': files,
                      'bytes': sum(Path(ao.ASSETS, file).stat().st_size for file in files)})
        entry.update(tile=RECIPES[name][0], maps=high)
    ao.write_manifest(TEXTURES.as_posix(), items)
    total = sum(file.stat().st_size for file in folder.iterdir() if file.is_file())
    print(f'[hell] Texture directory: {total:,} bytes', flush=True)
    if total > TEXTURE_BUDGET:
        raise ValueError(f'Hell textures exceed {TEXTURE_BUDGET:,} bytes')
    Path(ao.ASSETS, 'hell', 'materials.json').write_text(json.dumps(entries, indent=2) + '\n', encoding='utf-8')
    return entries


def preview_material(name, entry):
    paths = entry.get('maps', {})
    material = modern.preview_material(name, {key: path for key, path in paths.items() if key != 'emissive'})
    tree = material.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    if name in HELL_EMISSIVE:
        bsdf.inputs['Emission Strength'].default_value = 0.75
    if 'emissive' in paths:
        texture = tree.nodes.new('ShaderNodeTexImage')
        texture.image = bpy.data.images.load(str(Path(ao.ASSETS, paths['emissive'])))
        texture.image.colorspace_settings.name = 'sRGB'
        tree.links.new(texture.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = 2.55
    return material


def swatch(name, center, material, label_material):
    ball = center - modern.FRONT * 0.46 + Vector((0, 0, 0.59))
    if name == 'H_gem':
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.49, location=ball)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.49, location=ball)
    sphere = bpy.context.object
    sphere.name = name + ' sphere'
    sphere.data.materials.append(material)
    for loop in sphere.data.uv_layers.active.data:
        loop.uv.x *= 2

    width = 1.22
    board = ao.box(name + ' tile', (width, width, 0.10), center + modern.FRONT * 0.61 + Vector((0, 0, 0.055)),
                   name, bevel=0)
    for polygon in board.data.polygons:
        polygon.use_smooth = False
        if abs(polygon.normal.z) < 0.99:
            continue
        for loop_index in polygon.loop_indices:
            co = board.data.vertices[board.data.loops[loop_index].vertex_index].co
            board.data.uv_layers.active.data[loop_index].uv = (2 * co.x / width + 1, 2 * co.y / width + 1)
    board.rotation_euler.z = math.pi / 4

    curve = bpy.data.curves.new(name + ' label', 'FONT')
    curve.body = name
    curve.align_x = 'CENTER'
    curve.size = 0.139
    curve.materials.append(label_material)
    label = bpy.data.objects.new(curve.name, curve)
    bpy.context.scene.collection.objects.link(label)
    label.location = center + modern.FRONT * 1.56 + Vector((0, 0, 0.052))
    label.rotation_euler = modern.VIEW.to_track_quat('Z', 'Y').to_euler()


def add_glow(scene):
    tree = bpy.data.node_groups.new('Crack glow', 'CompositorNodeTree')
    scene.compositing_node_group = tree
    tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    renders = tree.nodes.new('CompositorNodeRLayers')
    glare = tree.nodes.new('CompositorNodeGlare')
    glare.inputs['Type'].default_value = 'Fog Glow'
    glare.inputs['Threshold'].default_value = 1.12
    glare.inputs['Strength'].default_value = 0.35
    glare.inputs['Size'].default_value = 0.28
    output = tree.nodes.new('NodeGroupOutput')
    tree.links.new(renders.outputs['Image'], glare.inputs['Image'])
    tree.links.new(glare.outputs['Image'], output.inputs['Image'])


def render_preview(filename, entries, columns, resolution, scale):
    ao.reset_scene()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 20
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = 'AgX'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.world = bpy.data.worlds.new('Warm ambient')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (0.30, 0.20, 0.18, 1)
    bg.inputs[1].default_value = 0.42

    ao.box('Backdrop', (200, 200, 0.03), (0, 0, -0.015), 'M_rubber', bevel=0)
    label_material = bpy.data.materials.new('Readable swatch labels')
    label_material.use_nodes = True
    tree = label_material.node_tree
    emission = tree.nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = (*ao.hex_rgb('#EDD8C0'), 1)
    tree.links.new(emission.outputs[0], tree.nodes.get('Material Output').inputs['Surface'])

    rows = math.ceil(len(entries) / columns)
    origin = Vector((0, 0, 0))
    for index, (name, entry) in enumerate(entries.items()):
        row, col = divmod(index, columns)
        count = min(columns, len(entries) - row * columns)
        center = modern.RIGHT * ((col - (count - 1) / 2) * 1.95)
        center += modern.FRONT * ((row - (rows - 1) / 2) * 3.94)
        swatch(name, center, preview_material(name, entry), label_material)

    modern.area_light('Soft amber key', origin, (-3.0, -5.5, 7.0), 1900, (1, 0.66, 0.42), 6.0)
    modern.area_light('Red rim', origin, (2.0, 5.0, 5.5), 2150, (1, 0.25, 0.105), 5.0)
    modern.area_light('Warm softbox', origin, (5.5, -0.5, 5.0), 1050, (1, 0.9, 0.77), 6.0)
    target = Vector((0, 0, 0.34))
    camera = bpy.data.cameras.new('Swatch camera')
    camera.type = 'ORTHO'
    camera.ortho_scale = scale
    obj = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(obj)
    obj.location = target + modern.VIEW * 20
    obj.rotation_euler = (-modern.VIEW).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = obj
    add_glow(scene)
    path = Path(ao.ASSETS, '_preview', f'hell-E-{filename}.png')
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    register()
    ao.reset_scene()
    entries = bake_library()
    render_preview('all', entries, 4, (1640, 1450), 8.5)
    for label in ('cracked_stone', 'obsidian', 'iron_rust'):
        name = f'H_{label}'
        render_preview(label, {name: entries[name]}, 1, (900, 820), 2.8)


if __name__ == '__main__':
    ao.run(main)
