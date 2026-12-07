"""Bake the repeatable PBR library and render contact sheets with the exported maps."""

import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao


BAKE_SIZE = 1024
TEXTURE_BUDGET = 12_000_000
MAPS = ('albedo', 'normal', 'rough')
SIZES = ('1k', '512')
VIEW = Vector((1, -1, 1)).normalized()
FRONT = Vector((1, -1, 0)).normalized()
RIGHT = Vector((1, 1, 0)).normalized()


class Surface:
    def __init__(self, material):
        self.tree = material.node_tree
        uv = self.node('ShaderNodeTexCoord').outputs['UV']
        xyz = self.node('ShaderNodeSeparateXYZ', Vector=uv)
        self.x, self.y = xyz.outputs['X'], xyz.outputs['Y']
        angles = [self.math('MULTIPLY', axis, math.tau) for axis in (self.x, self.y)]
        self.circle = [(self.math('COSINE', a), self.math('SINE', a)) for a in angles]
        self.uv = uv

    def bind(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def node(self, kind, **inputs):
        node = self.tree.nodes.new(kind)
        for name, value in inputs.items():
            self.bind(node.inputs[name], value)
        return node

    def math(self, op, a, b=0, c=0):
        node = self.node('ShaderNodeMath')
        node.operation = op
        for socket, value in zip(node.inputs, (a, b, c)):
            self.bind(socket, value)
        return node.outputs[0]

    def scale(self, value, factor, offset=0):
        return self.math('MULTIPLY_ADD', value, factor, offset)

    def product(self, a, b):
        return self.math('MULTIPLY', a, b)

    def add(self, a, b):
        return self.math('ADD', a, b)

    def ramp(self, value, low, high):
        node = self.node('ShaderNodeMapRange')
        node.interpolation_type = 'SMOOTHERSTEP'
        for key, entry in (('Value', value), ('From Min', low), ('From Max', high)):
            self.bind(node.inputs[key], entry)
        return node.outputs['Result']

    def torus(self, x_scale, y_scale, seed):
        # Radii in noise units change feature size while both UV axes still close one loop.
        a, b, c, d = [self.scale(component, radius / math.tau, origin + seed)
                      for pair, radius, origin in zip(self.circle, (x_scale, y_scale), (0.0, 3.75))
                      for component in pair]
        return self.node('ShaderNodeCombineXYZ', X=a, Y=b, Z=c).outputs[0], d

    def noise(self, x_scale, y_scale, seed, detail=2.0):
        vec, w = self.torus(x_scale, y_scale, seed)
        node = self.node('ShaderNodeTexNoise')
        node.noise_dimensions = '4D'
        for key, value in (('Vector', vec), ('W', w), ('Scale', 1.0), ('Detail', detail)):
            self.bind(node.inputs[key], value)
        return node.outputs['Fac']

    def cells(self, scale, seed):
        vec, w = self.torus(scale, scale, seed)
        node = self.node('ShaderNodeTexVoronoi')
        node.voronoi_dimensions = '4D'
        node.feature = 'DISTANCE_TO_EDGE'
        for key, value in (('Vector', vec), ('W', w), ('Scale', 1.0)):
            self.bind(node.inputs[key], value)
        return node.outputs['Distance']

    def wave(self, phase):
        # Wave's X bands use 20 radians per vector unit with its default scale removed.
        vec = self.node('ShaderNodeCombineXYZ', X=self.scale(phase, 1 / 20)).outputs[0]
        node = self.node('ShaderNodeTexWave', Vector=vec, Scale=1.0, Distortion=0.0)
        node.bands_direction = 'X'
        return node.outputs['Fac']

    def color_scale(self, base, factor):
        node = self.node('ShaderNodeVectorMath')
        node.operation = 'SCALE'
        self.bind(node.inputs[0], base)
        self.bind(node.inputs['Scale'], factor)
        return node.outputs['Vector']

    def mix_color(self, a, b, factor):
        return self.node('ShaderNodeMixRGB', Fac=factor, Color1=a, Color2=b).outputs[0]


def wood(s, base, rough, walnut):
    long_grain = s.noise(27, 2.1, 14.2, detail=3)
    short_grain = s.noise(119, 9, 51.5, detail=2)
    curl = s.noise(3.5, 1.5, 23.8)
    phase = s.add(s.scale(s.x, math.tau * (15 if walnut else 23)), s.scale(curl, 8.6))
    rings = s.scale(s.math('COSINE', phase), 0.5, 0.5)
    pores = s.ramp(s.add(short_grain, s.scale(s.wave(s.scale(long_grain, 21)), 0.04)), 0.23, 0.48)
    figure = s.add(s.scale(long_grain, 0.72), s.scale(rings, 0.18))
    grain = s.add(figure, s.scale(pores, 0.10))
    strength = 1.70 if walnut else 0.96
    return (s.color_scale(base, s.scale(grain, strength, 1 - strength * 0.53)),
            s.scale(grain, -0.21, rough + 0.21 * 0.53),
            s.add(s.scale(pores, 0.58), s.scale(figure, 0.42)))


def concrete(s, base, rough, dark):
    cloud = s.noise(7, 7, 74.2, detail=4)
    aggregate = s.noise(53, 53, 17.4)
    pits = s.ramp(s.noise(118, 118, 69.5), 0.25, 0.43)
    field = s.add(s.scale(cloud, 0.70), s.scale(aggregate, 0.30))
    contrast = 0.73 if dark else 0.61
    brightness = s.add(s.scale(field, contrast, 0.96 - contrast / 2), s.scale(pits, 0.04))
    return (s.color_scale(base, brightness), s.scale(field, -0.25, rough + 0.125),
            s.add(s.scale(aggregate, 0.66), s.scale(pits, 0.34)))


def plaster(s, base, rough):
    grains = s.noise(71, 71, 28.3, detail=3)
    chalk = s.noise(18, 18, 76.8)
    return (s.color_scale(base, s.scale(chalk, 0.105, 0.9475)),
            s.scale(grains, 0.12, rough - 0.06), grains)


def tile(s, base, rough):
    # An un-staggered 1x1 brick is one 60 cm tile; its mortar is shared by opposite edges.
    brick = s.node('ShaderNodeTexBrick', Vector=s.uv, Scale=1.0,
                   **{'Brick Width': 1.0, 'Row Height': 1.0, 'Mortar Size': 0.0035,
                      'Mortar Smooth': 0.78})
    brick.offset = 0.0
    brick.squash = 1.0
    mortar = s.ramp(brick.outputs['Fac'], 0.06, 0.78)
    body = s.noise(13, 13, 35.2, detail=3)
    fine = s.noise(53, 53, 62.1)
    color = s.color_scale(base, s.scale(body, 0.20, 0.91))
    grout = (*ao.hex_rgb('#A79E92'), 1)
    return (s.mix_color(color, grout, mortar), s.add(s.scale(body, 0.10, rough - 0.05),
                                                     s.scale(mortar, 0.23)),
            s.add(s.scale(mortar, -0.91, 0.94), s.scale(fine, 0.05)))


def marble(s, base, rough):
    warp = s.noise(3.1, 3.5, 105.2, detail=4)
    wisp = s.noise(12, 10, 15.8, detail=3)
    diagonal = s.add(s.scale(s.x, math.tau), s.scale(s.y, 2 * math.tau))
    phase = s.add(diagonal, s.scale(warp, 10))
    crest = s.math('ABSOLUTE', s.math('SINE', phase))
    split = s.math('ABSOLUTE', s.math('SINE', s.add(phase, s.scale(wisp, 1.7, 0.12))))
    main = s.scale(s.ramp(crest, 0.018, 0.175), -1, 1)
    stray = s.scale(s.ramp(split, 0.012, 0.085), -1, 1)
    mottled = s.scale(wisp, 0.63, 0.37)
    color = s.mix_color(s.color_scale(base, mottled), (*ao.hex_rgb('#797775'), 1),
                        s.add(s.product(main, s.scale(wisp, 0.59, 0.22)), s.scale(stray, 0.23)))
    return color, s.scale(wisp, 0.18, rough - 0.09), s.add(s.scale(wisp, 0.9), s.scale(main, 0.1))


def leather(s, base, rough):
    creases = s.cells(69, 21.5)
    grain = s.ramp(creases, 0.009, 0.094)
    hide = s.noise(11, 11, 36.1, detail=3)
    finish = s.add(s.scale(grain, 0.31), s.scale(hide, 0.38, 0.58))
    return (s.color_scale(base, finish), s.scale(grain, -0.19, rough + 0.142),
            s.add(s.scale(grain, 0.84), s.scale(hide, 0.16)))


def fabric(s, base, rough):
    x = s.scale(s.x, math.tau * 60, 0.8)
    y = s.scale(s.y, math.tau * 60, 1.3)
    warp = s.math('POWER', s.scale(s.math('COSINE', x), 0.5, 0.5), 2.8)
    weft = s.math('POWER', s.scale(s.math('COSINE', y), 0.5, 0.5), 2.8)
    parity = s.product(s.math('COSINE', s.scale(x, 0.5)), s.math('COSINE', s.scale(y, 0.5)))
    braided = s.add(s.product(warp, s.scale(parity, 0.4, 0.58)),
                    s.product(weft, s.scale(parity, -0.4, 0.58)))
    fibers = s.noise(91, 97, 58.6, detail=2)
    mesh = s.add(s.scale(braided, 0.83), s.scale(fibers, 0.17))
    return (s.color_scale(base, s.scale(mesh, 0.94, 0.65)),
            s.scale(mesh, -0.055, rough + 0.020), mesh)


def powder_coat(s, base, rough):
    fine = s.noise(100, 100, 41.9, detail=2)
    stipple = s.ramp(fine, 0.23, 0.77)
    return (s.color_scale(base, s.scale(stipple, 0.36, 0.82)),
            s.scale(stipple, 0.18, rough - 0.09), stipple)


def brushed(s, base, rough):
    marks = s.noise(3.1, 114, 55.3, detail=3)
    sheen = s.noise(2.5, 23, 82.6)
    streaks = s.add(s.scale(marks, 0.81), s.scale(sheen, 0.19))
    return (s.color_scale(base, s.scale(streaks, 0.59, 0.705)),
            s.scale(streaks, -0.30, rough + 0.15), streaks)


# Each entry gives one repeat in metres, relief depth in metres, and the surface recipe.
RECIPES = {
    'M_oak': (1.0, 0.0012, wood, (False,)),
    'M_walnut': (1.0, 0.0015, wood, (True,)),
    'M_concrete': (1.0, 0.0012, concrete, (False,)),
    'M_concrete_dark': (1.0, 0.0017, concrete, (True,)),
    'M_plaster': (0.50, 0.00065, plaster, ()),
    'M_tile': (0.60, 0.0009, tile, ()),
    'M_marble_black': (1.0, 0.00105, marble, ()),
    'M_leather_tan': (0.45, 0.00053, leather, ()),
    'M_fabric_grey': (0.25, 0.00095, fabric, ()),
    'M_fabric_sage': (0.25, 0.00095, fabric, ()),
    'M_metal_black': (0.40, 0.00038, powder_coat, ()),
    'M_aluminum': (0.50, 0.00035, brushed, ()),
}


def bake_emission(surface, image_node, signal):
    emission = surface.node('ShaderNodeEmission', Color=signal)
    surface.bind(surface.tree.nodes.get('Material Output').inputs['Surface'], emission.outputs[0])
    surface.tree.nodes.active = image_node
    bpy.ops.object.bake(type='EMIT', margin=0)
    image = image_node.image
    values = np.empty(BAKE_SIZE * BAKE_SIZE * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    surface.tree.nodes.remove(emission)
    return values.reshape(BAKE_SIZE, BAKE_SIZE, 4)[..., :3]


def unit_vectors(vectors):
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def normal_vectors(height, relief):
    # Image rows run bottom to top in Blender, so the Y derivative points up in UV (+Y).
    # Wrapped central differences make both boundary texels use their true periodic neighbours.
    dx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    scale = -height.shape[0] * relief / 2
    return unit_vectors(np.stack((dx * scale, dy * scale, np.ones_like(height)), axis=-1))


def bake_maps(name, plane, image):
    tile_size, depth, recipe, options = RECIPES[name]
    color, roughness, *_ = ao.PALETTE[name]
    material = ao.mat(name)
    plane.data.materials.clear()
    plane.data.materials.append(material)
    surface = Surface(material)
    albedo, rough, height = recipe(surface, ao.hex_rgb(color), roughness, *options)
    target = surface.node('ShaderNodeTexImage')
    target.image = image
    reflectance = bake_emission(surface, target, albedo)
    # Bake the linear scalar fields together through emission to preserve roughness and height.
    data = surface.node('ShaderNodeCombineColor', Red=rough, Green=height)
    fields = bake_emission(surface, target, data.outputs['Color'])
    return {'albedo': reflectance, 'normal': normal_vectors(fields[..., 1], depth / tile_size),
            'rough': np.repeat(fields[..., :1], 3, axis=-1)}


def shrink(data):
    return data.reshape(BAKE_SIZE // 2, 2, BAKE_SIZE // 2, 2, 3).mean(axis=(1, 3))


def encode(name, kind, data):
    if kind == 'normal':
        # Quantized directions compress losslessly and keep the neutral XY channels at 128.
        strong_relief = {'M_leather_tan', 'M_fabric_grey', 'M_fabric_sage', 'M_metal_black'}
        step = 4 if name in strong_relief else 2
        xy = np.clip(np.round(unit_vectors(data)[..., :2] * (127 / step)) * step, -127, 127)
        z = np.sqrt(np.maximum(0, 127 ** 2 - np.sum(xy ** 2, axis=-1, keepdims=True)))
        return (np.concatenate((xy, np.round(z)), axis=-1) + 128) / 255
    if kind == 'albedo':
        linear = np.clip(data, 0, 1)
        srgb = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
        return np.round(srgb * 127.5) * (2 / 255)
    return np.round(data * 85) / 85


def save_map(scene, name, kind, suffix, pixels):
    size = pixels.shape[0]
    extension = scene.render.image_settings.file_format.lower()
    path = f'textures/{name}_{kind}_{suffix}.{extension}'
    image = bpy.data.images.new(Path(path).stem, size, size, alpha=False, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., :3] = encode(name, kind, pixels)
    image.pixels.foreach_set(rgba.ravel())
    image.file_format = scene.render.image_settings.file_format
    image.save_render(str(Path(ao.ASSETS, path)), scene=scene)
    bpy.data.images.remove(image)
    return path


def configure_bake(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.seed = 0
    scene.cycles.use_denoising = False
    scene.render.bake.use_clear = True
    scene.view_settings.view_transform = 'Standard'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    try:
        scene.render.image_settings.file_format = 'WEBP'
        # Blender selects lossless WebP at quality 100, preserving texels on both sides of a wrap.
        scene.render.image_settings.quality = 100
    except (TypeError, ValueError):
        scene.render.image_settings.file_format = 'PNG'
        print('[textures] This Blender build cannot save WebP; writing PNG maps.')


def bake_library():
    scene = bpy.context.scene
    configure_bake(scene)
    Path(ao.ASSETS, 'textures').mkdir(parents=True, exist_ok=True)
    bpy.ops.mesh.primitive_plane_add(size=1)
    plane = bpy.context.object
    image = bpy.data.images.new('Bake target', BAKE_SIZE, BAKE_SIZE, alpha=False, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    items, map_index = [], {}
    for name in RECIPES:
        print(f'[textures] Baking {name}', flush=True)
        maps = bake_maps(name, plane, image)
        paths = {}
        for kind, data in maps.items():
            paths[kind] = save_map(scene, name, kind, '1k', data)
            paths[f'{kind}_512'] = save_map(scene, name, kind, '512', shrink(data))
        files = [paths[kind if size == '1k' else f'{kind}_512'] for size in SIZES for kind in MAPS]
        items.append({
            'file': paths['albedo'], 'maps': files,
            'bytes': sum(Path(ao.ASSETS, file).stat().st_size for file in files),
        })
        map_index[name] = {kind: paths[kind] for kind in MAPS}
    ao.write_manifest('textures', items)
    total = sum(file.stat().st_size for file in Path(ao.ASSETS, 'textures').iterdir() if file.is_file())
    print(f'[textures] Total texture directory size: {total:,} bytes', flush=True)
    if total > TEXTURE_BUDGET:
        raise ValueError(f'Texture directory exceeds {TEXTURE_BUDGET:,} bytes')
    return map_index


def write_materials(map_index):
    entries = {}
    for name, (color, roughness, metalness, *opacity) in ao.PALETTE.items():
        entry = {'color': color, 'roughness': roughness, 'metalness': metalness}
        if opacity:
            entry['opacity'] = opacity[0]
        if name in ao.EMISSIVE:
            entry['emissive'] = color
        if name in map_index:
            entry['tile'] = RECIPES[name][0]
            entry['maps'] = map_index[name]
        entries[name] = entry
    Path(ao.ASSETS, 'materials.json').write_text(json.dumps(entries, indent=2) + '\n', encoding='utf-8')


def preview_material(name, paths):
    material = ao.mat(name)
    tree = material.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    sockets = {'albedo': 'Base Color', 'normal': 'Normal', 'rough': 'Roughness'}
    for kind, path in paths.items():
        image = bpy.data.images.load(str(Path(ao.ASSETS, path)))
        image.colorspace_settings.name = 'sRGB' if kind == 'albedo' else 'Non-Color'
        texture = tree.nodes.new('ShaderNodeTexImage')
        texture.image = image
        signal = texture.outputs['Color']
        if kind == 'normal':
            normal = tree.nodes.new('ShaderNodeNormalMap')
            tree.links.new(signal, normal.inputs['Color'])
            signal = normal.outputs['Normal']
        tree.links.new(signal, bsdf.inputs[sockets[kind]])
    return material


def caption(name, center):
    curve = bpy.data.curves.new(name, 'FONT')
    curve.body = name.removeprefix('M_').replace('_', ' ').title()
    curve.align_x = 'CENTER'
    curve.size = 0.145
    obj = bpy.data.objects.new(name + ' label', curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = center + FRONT * 1.77 + Vector((0, 0, 0.075))
    obj.rotation_euler = VIEW.to_track_quat('Z', 'Y').to_euler()
    curve.materials.append(ao.mat('M_rubber'))


def swatch(name, center, material):
    sphere_center = center - FRONT * 0.52 + Vector((0, 0, 0.51))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=0.49, location=sphere_center)
    sphere = bpy.context.object
    sphere.name = name + ' sphere'
    sphere.data.materials.append(material)
    for polygon in sphere.data.polygons:
        polygon.use_smooth = True
    for loop in sphere.data.uv_layers.active.data:
        loop.uv.x *= 2

    width = 1.29
    board_center = center + FRONT * 0.59 + Vector((0, 0, 0.067))
    board = ao.box(name + ' swatch', (width, width, 0.118), board_center, name, bevel=0.006)
    # Local XY coordinates keep the full board at 2x2 repeats when rotated toward the camera.
    for polygon in board.data.polygons:
        axis = max(range(3), key=lambda i: abs(polygon.normal[i]))
        u, v = ((1, 2), (0, 2), (0, 1))[axis]
        if axis == 2:
            polygon.use_smooth = False
        for loop_index in polygon.loop_indices:
            vertex = board.data.loops[loop_index].vertex_index
            co = board.data.vertices[vertex].co
            board.data.uv_layers.active.data[loop_index].uv = (2 * co[u] / width + 1,
                                                                2 * co[v] / width + 1)
    board.rotation_euler.z = math.pi / 4
    caption(name, center)


def area_light(name, center, offset, energy, color, size):
    light = bpy.data.lights.new(name, 'AREA')
    light.energy = energy
    light.color = color
    light.shape = 'DISK'
    light.size = size
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = center + Vector(offset)
    obj.rotation_euler = (center - obj.location).to_track_quat('-Z', 'Y').to_euler()


def render_preview(name, names, map_index, columns, res, ortho):
    ao.reset_scene()
    ao.box('Backdrop', (38, 38, 0.012), (0, 0, 0.004), 'M_pot', bevel=0)
    rows = math.ceil(len(names) / columns)
    for index, key in enumerate(names):
        row, col = divmod(index, columns)
        center = RIGHT * ((col - (columns - 1) / 2) * 1.92)
        center += FRONT * ((row - (rows - 1) / 2) * 4.04)
        swatch(key, center, preview_material(key, map_index[key]))
    origin = Vector((0, 0, 0))
    area_light('Soft fill', origin, (3.0, -5.5, 6.0), 850, (1.0, 0.95, 0.87), 6.0)
    area_light('Edge fill', origin, (4.0, 4.0, 5.2), 900, (0.86, 0.92, 1.0), 5.0)
    scene = bpy.context.scene
    scene.view_settings.view_transform = 'AgX'
    scene.render.image_settings.file_format = 'PNG'
    ao.preview('textures', name, target=tuple(FRONT * 0.09 + Vector((0, 0, 0.27))),
               ortho_scale=ortho, res=res)


def main():
    ao.reset_scene()
    map_index = bake_library()
    write_materials(map_index)
    render_preview('all', list(RECIPES), map_index, 4, (1760, 1700), 8.25)
    for key in ('M_oak', 'M_tile', 'M_marble_black', 'M_leather_tan', 'M_fabric_sage', 'M_aluminum'):
        render_preview(key.split('_', 1)[1], [key], map_index, 1, (850, 850), 2.49)


if __name__ == '__main__':
    ao.run(main)
