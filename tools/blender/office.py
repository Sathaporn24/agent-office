"""Assemble the Night Studio floor plan and render its approval stills in Cycles."""

import json
import math
import os
import sys
import time
from collections import deque
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ao_common as ao
import materials as pbr
import studio
import characters


ASSETS = Path(ao.ASSETS)
SCRATCH = Path(ao.REPO) / '.tmp' / 'blender-office'
ROOM = dict(width=23, depth=12, height=6.5,
            mezz=dict(x0=10, x1=16, z0=0, z1=5, slabY=3.1, floorY=3.4))
PI = math.pi
VIEW = Vector((1, -1, 1)).normalized()
RIGHT = Vector((1, 1, 0)).normalized()
UP = VIEW.cross(RIGHT).normalized()
WARM = '#FFC68E'
AMBER = '#FFB476'
COOL = '#9AD9FF'
STUDIO = 'studio/'
FURNITURE = 'furniture/'
ENV = 'env/'


def blender(pos):
    x, y, z = pos
    return Vector((x, -z, y))


def offset(pos, yaw, x, y, z):
    c, s = math.cos(yaw), math.sin(yaw)
    return (pos[0] + x * c + z * s, pos[1] + y, pos[2] - x * s + z * c)


def rounded(values):
    return [round(value, 5) for value in values]


def shader(material):
    return material.node_tree.nodes['Principled BSDF']


def tinted(name, base, color, emission=0):
    material = ao.mat(base).copy()
    material.name = name
    bsdf = shader(material)
    socket = bsdf.inputs['Base Color']
    for link in list(socket.links):
        material.node_tree.links.remove(link)
    socket.default_value = (*ao.hex_rgb(color), 1)
    bsdf.inputs['Emission Color'].default_value = socket.default_value
    bsdf.inputs['Emission Strength'].default_value = emission
    return material


class Office:
    def __init__(self):
        library = json.loads((ASSETS / 'materials.json').read_text(encoding='utf-8'))
        self.library = library
        self.manifest = {}
        for batch in ('studio', 'env', 'furniture', 'characters'):
            manifest = ASSETS / batch / 'manifest.json'
            for item in json.loads(manifest.read_text(encoding='utf-8'))['items']:
                self.manifest[item['file'].removesuffix('.glb')] = item
        self.sources = {}
        self.obstacles = []
        self.desks = []
        self.lounge = []
        self.layout = dict(room=ROOM, walls=dict(backGround=[], backMezz=[], leftGround=[]),
                           zones=[], lights=[], desks=self.desks, lounge=self.lounge,
                           waypoints={}, edges=[], items=[])

    def source(self, model):
        if model not in self.sources:
            source = studio.library_model(model, self.library)
            # Keep the linked source meshes out of the evaluated scene.
            for obj in (*source.children_recursive, source):
                for collection in list(obj.users_collection):
                    collection.objects.unlink(obj)
            source.use_fake_user = True
            for child in source.children_recursive:
                child.use_fake_user = True
            self.sources[model] = source
        return self.sources[model]

    def add(self, model, pos, yaw=0, scale=1, *, item=False, obstacle=False, obstacle_id=None, rx=0):
        # The renderer and runtime consume the same metres, yaw and glTF scale order.
        obj = studio.place(self.source(model), blender(pos), yaw,
                           (scale[0], scale[2], scale[1]) if isinstance(scale, tuple) else scale)
        # glTF imports use quaternion mode, which ignores Euler assignments until switched.
        obj.rotation_mode = 'XYZ'
        obj.rotation_euler = (rx, 0, yaw)
        if item:
            entry = dict(model=model, pos=rounded(pos), rot=round(yaw, 6))
            if scale != 1:
                entry['scale'] = scale
            if rx:
                entry['rx'] = round(rx, 6)
            self.layout['items'].append(entry)
        if obstacle:
            if isinstance(obstacle, tuple):
                width, depth = obstacle
            else:
                width, _, depth = self.manifest[model]['bbox']
                sx, sz = (scale[0], scale[2]) if isinstance(scale, tuple) else (scale, scale)
                width, depth = width * sx, depth * sz
            self.obstacles.append((pos[0], pos[2], math.cos(yaw), math.sin(yaw),
                                   width / 2, depth / 2, obstacle_id))
        return obj

    def practical(self, name, pos, watts, color, radius, intensity, distance, *, target=None):
        self.layout['lights'].append(dict(name=name, pos=rounded(pos), color=color,
                                          intensity=intensity, distance=distance))
        location = blender(pos)
        if target is None:
            studio.point_light(name, location, watts, ao.hex_rgb(color), radius)
        else:
            aim = blender(target)
            pbr.area_light(name, aim, location - aim, watts, ao.hex_rgb(color), radius)

    def zone(self, zone_id, label, icon, pos):
        self.layout['zones'].append(dict(id=zone_id, label=label, icon=icon, pos=pos))

    def sconce(self, name, pos, yaw=0):
        self.add(STUDIO + 'wall_sconce', pos, yaw, item=True)
        self.practical(name, offset(pos, yaw, 0, -.025, .22), 33, AMBER, .13, 5, 3.3,
                       target=offset(pos, yaw, 0, -1.2, -.05))
        studio.point_light(name + ' upper glow', blender(offset(pos, yaw, 0, .22, .15)),
                           6, ao.hex_rgb(WARM), .095)

    def plant(self, piece, pos, yaw=0, scale=1):
        model = (FURNITURE if piece in ('plant_small', 'plant_floor_large') else STUDIO) + piece
        self.add(model, pos, yaw, scale, item=True,
                 obstacle=(.45 * scale, .45 * scale) if pos[1] == 0 else False)


def configure_materials(office):
    # Importing GLB slots resolves to this library, including its world-scale UV textures.
    studio.show_materials(office.library, (name for name in office.library if name in ao.PALETTE))
    studio.configure_emission()
    studio.preview_screens()
    shader(ao.mat('M_screen')).inputs['Emission Strength'].default_value = 1.16
    for name, opacity in (('M_glass', .095), ('M_glass_smoked', .22), ('M_glass_board', .29)):
        bsdf = shader(ao.mat(name))
        bsdf.inputs['Alpha'].default_value = opacity
        bsdf.inputs['Specular IOR Level'].default_value = .32
    for name, emission in (('M_glyph', 2.1), ('M_led_edge', 7.0), ('M_led_warm', 4.1),
                           ('M_city_window', 1.55), ('M_status', 3.0)):
        shader(ao.mat(name)).inputs['Emission Strength'].default_value = emission


def walnut_planks():
    material = tinted('Office continuous walnut planks', 'M_walnut_dark', '#956C50')
    tree = material.node_tree
    bsdf = shader(material)
    position = tree.nodes.new('ShaderNodeNewGeometry').outputs['Position']
    boards = tree.nodes.new('ShaderNodeTexBrick')
    boards.offset, boards.offset_frequency = .47, 2
    boards.squash, boards.squash_frequency = 1.24, 3
    for name, value in (
        ('Scale', 1), ('Brick Width', 2.79), ('Row Height', .175), ('Mortar Size', .0016),
        ('Mortar Smooth', .65), ('Color1', (*ao.hex_rgb('#896B54'), 1)),
        ('Color2', (*ao.hex_rgb('#6F4F3B'), 1)), ('Mortar', (*ao.hex_rgb('#4A3A30'), 1)),
    ):
        boards.inputs[name].default_value = value
    tree.links.new(position, boards.inputs['Vector'])
    grain_axis = tree.nodes.new('ShaderNodeVectorMath')
    grain_axis.operation = 'MULTIPLY'
    grain_axis.inputs[1].default_value = (1.6, 44.0, 24.0)
    tree.links.new(position, grain_axis.inputs[0])
    grain = tree.nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 1.65
    grain.inputs['Detail'].default_value = 2.1
    tree.links.new(grain_axis.outputs['Vector'], grain.inputs['Vector'])
    grain_tone = tree.nodes.new('ShaderNodeMapRange')
    grain_tone.inputs['To Min'].default_value = .69
    grain_tone.inputs['To Max'].default_value = 1.14
    tree.links.new(grain.outputs['Fac'], grain_tone.inputs['Value'])
    finish = tree.nodes.new('ShaderNodeMix')
    finish.data_type, finish.blend_type = 'RGBA', 'MULTIPLY'
    finish.inputs[0].default_value = 1
    tree.links.new(boards.outputs['Color'], finish.inputs[6])
    tree.links.new(grain_tone.outputs['Result'], finish.inputs[7])
    tree.links.new(finish.outputs[2], bsdf.inputs['Base Color'])
    for socket_name in ('Roughness', 'Normal'):
        for link in list(bsdf.inputs[socket_name].links):
            tree.links.remove(link)
    bsdf.inputs['Roughness'].default_value = .28
    grain_bump = tree.nodes.new('ShaderNodeBump')
    grain_bump.inputs['Strength'].default_value = .19
    grain_bump.inputs['Distance'].default_value = .002
    tree.links.new(grain.outputs['Fac'], grain_bump.inputs['Height'])
    tree.links.new(grain_bump.outputs['Normal'], bsdf.inputs['Normal'])
    return material


def deck(office, x0, x1, z0, z1, top, floor):
    width, depth = x1 - x0, z1 - z0
    x, z = (x0 + x1) / 2, (z0 + z1) / 2
    slab = furnishing_box('Continuous floor deck', (x, top - .038, z), (width, .076, depth),
                          'M_walnut_dark', .004)
    slab.data.materials[0] = floor
    furnishing_box('Cutaway charcoal slab', (x, top - .192, z), (width - .014, .23, depth - .014),
                   'M_wall_charcoal', .012)
    for span, pos, yaw in ((width, (x, top - .125, z1 + .002), 0),
                           (depth, (x1 + .002, top - .125, z), PI / 2)):
        furnishing_box('Fascia LED channel', pos,
                       (span if not yaw else .035, .043, .035 if not yaw else span), 'M_metal_black', .005)
        lens = offset(pos, yaw, 0, 0, .019)
        furnishing_box('Continuous amber fascia diffuser', lens,
                       (span if not yaw else .013, .018, .013 if not yaw else span), 'M_led_edge', .002)
        # The runtime layout retains the position of each strip while its visible housing is continuous here.
        office.layout['items'].append(dict(model=STUDIO + 'led_strip_1m', pos=rounded(pos),
                                           rot=round(yaw, 6), scale=[span, 1, 1], rx=round(-PI / 2, 6)))


def wall_panel(office, origin, yaw, start, end, bottom, top, slats=False):
    key = 'wall_slat_1m' if slats else 'wall_charcoal_1m'
    return office.add(STUDIO + key, offset(origin, yaw, (start + end) / 2, bottom, 0), yaw,
                      (end - start, (top - bottom) / 3.1, 1), item=True)


def dusk_sky():
    sky = tinted('Dusty lavender dusk horizon', 'M_rubber', '#966F87', .64)
    tree = sky.node_tree
    axes = tree.nodes.new('ShaderNodeSeparateXYZ')
    tree.links.new(tree.nodes.new('ShaderNodeTexCoord').outputs['Generated'], axes.inputs[0])
    ramp = tree.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (*ao.hex_rgb('#D59982'), 1)
    ramp.color_ramp.elements[1].color = (*ao.hex_rgb('#41465A'), 1)
    for height, color in ((.29, '#B37D8B'), (.59, '#726487')):
        ramp.color_ramp.elements.new(height).color = (*ao.hex_rgb(color), 1)
    tree.links.new(axes.outputs['Z'], ramp.inputs[0])
    for name in ('Base Color', 'Emission Color'):
        tree.links.new(ramp.outputs['Color'], shader(sky).inputs[name])
    return sky


def broad_window(office, origin, yaw, start, end, bottom, top, sky, blinds, *, reveal=1, blind_rows=10):
    width, height = end - start, top - bottom
    base = offset(origin, yaw, (start + end) / 2, bottom, 0)
    office.add(ENV + 'wall_glass_1m', base, yaw, (width, height / 3.1, 1.77 * reveal), item=True)

    def box(name, x, y, z, size, material):
        obj = furnishing_box(name, offset(base, yaw, x, y, z * reveal),
                             (size[0], size[1], size[2] * reveal), material, .004)
        obj.rotation_euler.z = yaw
        return obj

    for x in (-width / 4, width / 4):
        box('Wide window steel mullion', x, height / 2, .031, (.052, height, .113), 'M_metal_black')
    box('Wide window transom', 0, height * .36, .034, (width, .062, .120), 'M_metal_black')
    box('Wide window walnut sill', 0, -.01, .066, (width + .04, .043, .234), 'M_walnut')
    if blinds:
        box('Venetian blind headrail', 0, height - .064, .118, (width - .072, .071, .095), 'M_metal_black')
        for index in range(blind_rows):
            slat = box('Angled horizontal blind', 0, height - .141 - index * .055, .117,
                       (width - .114, .018, .048), 'M_walnut')
            slat.rotation_euler.x = -.23
        for x in (-width * .32, width * .32):
            tape = .632 + (blind_rows - 10) * .055
            box('Blind suspension tape', x, height - .068 - tape / 2, .143, (.012, tape, .009), 'M_metal_black')

    backing = box('Sky beyond window opening', 0, height / 2, -.31,
                  (width + .02, height + .025, .025), 'M_rubber')
    backing.data.materials[0] = sky
    office.add(STUDIO + 'city_night', offset(base, yaw, 0, -.022, -.22 * reveal), yaw,
               (width / 40, height / 24.5, reveal), item=True)


def feature_logo(office):
    pos = (6.43, 4.43, .159)
    backer = furnishing_box('Concrete wall logo panel', pos, (3.48, 2.96, .13), 'M_concrete_dark', .026)
    backer.data.materials[0] = tinted('Warm charcoal concrete logo', 'M_concrete_dark', '#424043')
    lettering = tinted('Soft white logo lettering', 'M_paper', '#FFF1DB', 1.28)
    # The warmer halo belongs to the sign itself and leaves its existing spill intact.
    lettering_tree = lettering.node_tree
    lettering_bsdf = shader(lettering)
    visible_emission = lettering_tree.nodes.new('ShaderNodeMath')
    visible_emission.operation = 'MULTIPLY_ADD'
    visible_emission.inputs[1].default_value = .36
    visible_emission.inputs[2].default_value = 1.28
    camera_ray = lettering_tree.nodes.new('ShaderNodeLightPath').outputs['Is Camera Ray']
    lettering_tree.links.new(camera_ray, visible_emission.inputs[0])
    lettering_tree.links.new(visible_emission.outputs[0], lettering_bsdf.inputs['Emission Strength'])
    for text, y, size in (('AGENT', -.33, .44), ('OFFICE', -.75, .44), ('AI Agent Studio', -1.04, .17)):
        curve = bpy.data.curves.new(text, 'FONT')
        curve.body, curve.align_x, curve.size, curve.extrude = text, 'CENTER', size, .002
        curve.materials.append(lettering)
        obj = bpy.data.objects.new(text, curve)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = blender(offset(pos, 0, 0, y, .072))
        obj.rotation_euler.x = PI / 2
    points = ((0, 1.08), (.49, .79), (.49, .25), (0, -.04), (-.49, .25), (-.49, .79), (0, .52))
    segments = [(i, (i + 1) % 6) for i in range(6)] + [(6, j) for j in (1, 3, 5)]
    for i, j in segments:
        a, b = (blender(offset(pos, 0, *points[k], .078)) for k in (i, j))
        rod = studio.rod('White illuminated office cube', a, b, .024, 'M_led_warm', 10)
        rod.data.materials[0] = lettering
    office.practical('logo_wall_wash', (6.43, 5.82, .65), 25, '#FFD7AA', .90, 4.5, 3.0,
                     target=(6.43, 4.41, .20))
    return backer


def build_wall_envelope(office):
    rear, left = (.0, 0, .075), (.075, 0, ROOM['depth'])
    for start, end, bottom, top in (
        (0, 16, 0, 3.4), (0, 10.36, 3.4, 6.5),
        (10.36, 14.86, 3.4, 3.72), (10.36, 14.86, 6.12, 6.5),
        (14.86, 16, 3.4, 6.5), (16, 20.91, 0, 3.1), (20.91, 22.72, 0, .42),
        (20.91, 22.72, 2.83, 3.1), (22.72, 23, 0, 3.1),
    ):
        panel = wall_panel(office, rear, 0, start, end, bottom, top)
        if start == 0 and bottom == 3.4:
            office.rear_upper_wall = panel
    office.left_upper_walls = []
    for start, end, bottom, top in (
        (0, .55, 0, 3.55), (.55, 5.65, 0, .38), (.55, 4, 3.08, 3.55),
        (4, 5.65, 3.08, 5.22), (5.65, 6.28, 0, 5.22), (6.28, 12, 0, 6.5),
    ):
        panel = wall_panel(office, left, PI / 2, start, end, bottom, top)
        if start >= 4:
            office.left_upper_walls.append(panel)
    wall_panel(office, (.0, 0, .118), 0, 15.12, 15.86, 3.44, 6.44, slats=True)
    wall_panel(office, (.118, 0, ROOM['depth']), PI / 2, 6.50, 7.20, .04, 3.06, slats=True)
    sky = dusk_sky()
    broad_window(office, left, PI / 2, .55, 5.65, .38, 3.08, sky, True)
    broad_window(office, rear, 0, 10.36, 14.86, 3.72, 6.12, sky, True)
    broad_window(office, rear, 0, 20.91, 22.72, .42, 2.83, sky, False)
    office.logo_panel = feature_logo(office)


def localized_wall_wash(name, pos, target, receivers, watts, color, size):
    aim = blender(target)
    pbr.area_light(name, aim, blender(pos) - aim, watts, ao.hex_rgb(color), size)
    light = bpy.data.objects[name]
    light.data.spread = math.radians(52)
    light.data.cycles.max_bounces = 0
    collection = bpy.data.collections.new(name + ' receivers')
    for obj in receivers:
        collection.objects.link(obj)
    light.light_linking.receiver_collection = collection
    return light.data


def decorate_upper_walls(office):
    scene = bpy.context.scene
    original = set(scene.objects)
    # Shallow interior reveals keep the existing wall modules and their layout placements intact.
    upper_left = (.287, 0, ROOM['depth'])
    sky = dusk_sky()
    for start, end, bottom, top in ((4.12, 6.06, 3.49, 5.02), (6.64, 10.89, 3.77, 6.04)):
        rows = round((top - bottom) * .46 / .055)
        broad_window(office, upper_left, PI / 2, start, end, bottom, top, sky, True,
                     reveal=.35, blind_rows=rows)

    rear = (0, 0, .145)
    slats = [wall_panel(office, rear, 0, start, end, 3.55, 5.90, slats=True)
             for start, end in ((3.78, 4.47), (8.38, 9.10))]
    shelves = []
    shelf_scale = (.90, .46, .93)
    for x, y, yaw in ((2.27, 3.69, -.42), (9.39, 3.70, .67)):
        shelves.append(office.add(STUDIO + 'bookshelf_low', (x, y, .34), scale=shelf_scale, item=True))
        office.plant('plant_small', (x + .32, y + .9 * shelf_scale[1], .35), yaw, .86)
        office.plant('plant_small', (x - .36, y + .9 * shelf_scale[1], .34), -yaw, .64)
    office.plant('plant_hanging', (9.77, 3.14, .395), .75, .80)

    rear_receivers = [office.rear_upper_wall, *slats, *shelves]
    for index, (pos, yaw, receivers) in enumerate((
        ((1.12, 4.15, .163), 0, rear_receivers),
        ((4.13, 4.26, .226), 0, rear_receivers),
        ((9.76, 4.32, .167), 0, rear_receivers),
        ((.162, 4.13, 5.66), PI / 2, office.left_upper_walls),
    ), 1):
        office.add(STUDIO + 'wall_sconce', pos, yaw, item=True)
        localized_wall_wash(f'Upper sconce {index}', offset(pos, yaw, 0, .014, .205),
                            offset(pos, yaw, 0, -.65, .012), receivers, 10, '#FFC18C', .16)
    logo_wash = localized_wall_wash('Warm logo uplight', (6.43, 3.10, .50), (6.43, 4.16, .22),
                                    [office.logo_panel], 23, '#FFBE80', .24)
    logo_wash.shape, logo_wash.size, logo_wash.size_y = 'RECTANGLE', 2.22, .24

    # Decorations are visible through camera and glazing rays, with no new spill onto the approved floor.
    for obj in set(scene.objects) - original:
        if obj.type == 'MESH':
            obj.visible_diffuse = obj.visible_glossy = obj.visible_shadow = obj.visible_volume_scatter = False


def build_shell(office):
    add = office.add
    width, depth = ROOM['width'], ROOM['depth']
    mezz = ROOM['mezz']
    wall_y = mezz['floorY']
    floor = walnut_planks()
    deck(office, 0, width, 0, depth, 0, floor)
    deck(office, mezz['x0'], mezz['x1'], mezz['z0'], mezz['z1'], wall_y, floor)
    build_wall_envelope(office)
    for i in range(5):
        add(ENV + 'railing_glass_1m', (10.06, wall_y, i + .5), PI / 2, item=True)
    for x in (10.5, 11.5, 12.5, 13.5, 14.32):
        add(ENV + 'railing_glass_1m', (x, wall_y, 4.95), scale=(.64, 1, 1) if x == 14.32 else 1, item=True)
    for x, z in ((10.08, 4.86), (13.53, 4.91), (15.9, 4.9), (10.08, .38)):
        add(ENV + 'column_steel', (x, 0, z), item=True, obstacle=True)
    stairs_x = 15.29
    add(ENV + 'stairs_wood', (stairs_x, 0, 7.5), scale=(.63, 1, 1), item=True, obstacle=True)
    for i in range(18):
        pos = (stairs_x, (i + 1) * 3.4 / 18 - .098, 10 - i * 5 / 18 - .027)
        add(STUDIO + 'led_strip_1m', pos, scale=(1.04, .76, .75), item=True)
        if i % 3 == 1:
            office.practical(f'step_light_{i + 1}', offset(pos, 0, 0, -.016, .057), 9, AMBER, .42, 2.2, 1.25,
                             target=offset(pos, 0, 0, -.32, .34))
    add(STUDIO + 'led_strip_1m', (13, 3.06, 4.79), scale=(5.94, 1, 1), item=True)
    add(STUDIO + 'led_strip_1m', (10.16, 3.06, 2.5), PI / 2, (4.93, 1, 1), item=True)
    for i in range(6):
        office.practical(f'canopy_{i + 1}', (10.5 + i, 3.02, 4.73), 21, WARM, .54, 3, 2.9,
                         target=(10.5 + i, .6, 4.73))
    for name, pos in (('edge_front_left', (4, -.09, 12.02)), ('edge_front_right', (12, -.09, 12.02)),
                      ('edge_right', (width + .02, -.09, 6.5))):
        office.practical(name, pos, 7, AMBER, .32, 1.3, 2.1)
    for name, pos, target in (('city_left', (.24, 2.40, 8.91), (3.5, .65, 8.68)),
                              ('city_rear', (12.60, 5.05, .24), (12.5, 3.6, 4.5)),
                              ('city_bar', (21.78, 2.08, .25), (21.15, .80, 3.10))):
        office.practical(name, pos, 49, '#9CA9DA', 2.6, 4, 5, target=target)


def bookshelf(office, label, pos, yaw=0, tall=False, scale=(1, 1, 1)):
    office.add(STUDIO + ('bookshelf_tall' if tall else 'bookshelf_low'), pos, yaw, scale,
               item=True, obstacle=pos[1] == 0)
    for h in (2.35, 1.52, .79) if tall else (.855,):
        office.practical(f'{label}_{h:.2f}', offset(pos, yaw, 0, h * scale[1], .153 * scale[2]),
                         9 if tall else 13, AMBER, .68, 1.8, 1.7,
                         target=offset(pos, yaw, 0, (h - .55) * scale[1], .22 * scale[2]))


def table_lamp(office, name, pos):
    for label, radius, depth, height, material in (
        ('brass base', .099, .035, .018, 'M_copper'),
        ('brass stem', .023, .109, .073, 'M_copper'),
        ('linen diffuser', .089, .177, .201, 'M_led_warm'),
        ('shade upper ring', .091, .009, .291, 'M_paper'),
    ):
        ao.cylinder(f'{name} {label}', radius, depth, blender(offset(pos, 0, 0, height, 0)),
                    material, verts=24)
    office.practical(name, offset(pos, 0, 0, .183, .112), 22, '#FFD3A1', .14, 4.0, 2.6)


def glass_nook(office):
    for x, z, yaw, width in ((10.78, 1.81, 0, 1.04), (11.82, 1.81, 0, 1.04),
                             (10.22, 1.04, PI / 2, 1.55), (15.88, 1.68, PI / 2, 1.09),
                             (15.88, 2.77, PI / 2, 1.09)):
        office.add(ENV + 'wall_glass_1m', (x, 0, z), yaw, (width, 3.07 / 3.1, 1),
                   item=True, obstacle=True)
    bookshelf(office, 'glass_nook_books', (11.33, 0, .47), scale=(.85, 1, 1))
    table_lamp(office, 'glass_nook_glow', (11.63, .9, .49))
    office.add(FURNITURE + 'lounge_chair', (10.85, 0, 1.15), 1.42, .82, item=True, obstacle=True)
    office.plant('plant_tall', (12.15, 0, .53), -.5, .68)
    office.practical('glass_nook_ceiling', (11.26, 2.76, 1.13), 72, '#FFD09C', 1.26, 5.2, 3.8,
                     target=(11.26, .54, .99))


def striped_lounge_rug(obj):
    material = tinted('Lounge woven oatmeal stripes', 'M_rug', '#CEBB9D')
    tree = material.node_tree
    uv = tree.nodes.new('ShaderNodeTexCoord')
    wave = tree.nodes.new('ShaderNodeTexWave')
    wave.bands_direction = 'X'
    wave.inputs['Scale'].default_value = 12
    tree.links.new(uv.outputs['Generated'], wave.inputs['Vector'])
    stripe = tree.nodes.new('ShaderNodeValToRGB')
    stripe.color_ramp.interpolation = 'CONSTANT'
    stripe.color_ramp.elements[0].color = (*ao.hex_rgb('#D9CBB9'), 1)
    stripe.color_ramp.elements[1].position = .72
    stripe.color_ramp.elements[1].color = (*ao.hex_rgb('#8B7869'), 1)
    tree.links.new(wave.outputs['Fac'], stripe.inputs[0])
    tree.links.new(stripe.outputs['Color'], shader(material).inputs['Base Color'])
    for slot in obj.material_slots:
        if slot.material == ao.mat('M_rug'):
            slot.link, slot.material = 'OBJECT', material


def glass_board(office, name, pos, yaw=0, scale=1):
    office.add(STUDIO + 'glass_board', pos, yaw, scale, item=True, obstacle=pos[1] == 0)
    office.practical(name, offset(pos, yaw, 0, 1.29 * scale, .36), 17, COOL, .46, 3.5, 2.8)


def build_meeting(office):
    add = office.add
    level = ROOM['mezz']['floorY']
    x, z = 12.45, 2.47
    add(STUDIO + 'rug_round', (x, level, z), scale=(2.08, 1, 1.52), item=True)
    add(FURNITURE + 'meeting_table_8', (x, level + .02, z), item=True)
    for dx in (-1.04, 0, 1.04):
        add(FURNITURE + 'chair_office', (x + dx, level + .016, z + .91), .02 + dx * .07, .86, item=True)
        add(FURNITURE + 'chair_office', (x + dx, level + .016, z - .91), PI - dx * .07, .86, item=True)
        add(FURNITURE + 'mug', (x + dx, level + .771, z + .37), dx, .85, item=True)
    for side in (-1, 1):
        add(FURNITURE + 'chair_office', (x + 1.89 * side, level + .016, z), side * PI / 2, .86, item=True)
    office.plant('plant_small', (x, level + .772, z - .12), 1.1)
    add(FURNITURE + 'laptop', (x - .76, level + .771, z - .29), PI + .15, item=True)
    for dx in (.65, -.64):
        add(FURNITURE + 'keyboard', (x + dx, level + .771, z + .39), dx * .16, item=True)
    ring = add(STUDIO + 'pendant_ring', (x, 6.34, z), scale=(1.23, 1.18, 1.23), item=True)
    for slot in ring.material_slots:
        if slot.material == ao.mat('M_led_warm'):
            slot.link = 'OBJECT'
            slot.material = tinted('Meeting ring diffuser', 'M_led_warm', '#FFD2A0', 9)
    # The kit diffuser points downward. A narrow upper lip makes the ring readable from above.
    bpy.ops.mesh.primitive_torus_add(major_radius=.854, minor_radius=.011, major_segments=64,
                                     minor_segments=8, location=blender((x, 5.656, z)))
    diffuser = bpy.context.object
    diffuser.name = 'Meeting ring luminous lip'
    diffuser.data.materials.append(bpy.data.materials['Meeting ring diffuser'])
    ao.box('Pendant mounting beam', (.135, z, .115), blender((x, 6.392, z / 2)), 'M_metal_black')
    office.practical('meeting_ring', (x, 5.59, z), 133, '#FFCB91', 1.04, 12, 5.5, target=(x, 4.1, z))
    glass_board(office, 'meeting_board', (14.16, level, .63), -.21, 1.11)
    office.sconce('meeting_left', (10.48, 5.70, .14))
    office.sconce('meeting_right', (15.6, 5.70, .14))
    office.plant('plant_tall', (15.2, level, .72), .3, .96)
    office.plant('plant_tall', (10.46, level, 4.43), .6, .76)
    for x0, z0, yaw, scale in ((10.51, 4.73, .42, 1.05), (12.05, 4.71, -.35, .71),
                                (13.78, 4.66, 1.9, 1.12), (10.20, 2.15, .76, .83)):
        office.plant('plant_hanging', (x0, 3.08 - 1.20 * scale, z0), yaw, scale)
    office.zone('meeting', 'Meeting Room', 'users', (12.46, 5.00, 3.6))


def build_workstations(office):
    stations = [
        ('lead-1', 'lead', 'desk_exec', 5.55, 2.41, -.25),
        ('lead-2', 'lead', 'desk_pod', 8.08, 3.12, .24),
        ('codex-1', 'codex', 'desk_pod', 5.50, 5.62, -.50),
        ('agy-1', 'agy', 'desk_pod', 8.64, 6.05, 1.91),
        ('res-1', 'research', 'desk_pod', 1.91, 1.75, PI / 2),
        ('res-2', 'research', 'desk_pod', 2.24, 4.03, 1.45),
    ]
    for role, first, x, z, yaw, gap in (('qa', 1, 11.89, 3.91, PI / 2, 1.02),
                                       ('dev', 1, 5.15, 8.56, PI / 2, .99),
                                       ('dev', 3, 8.75, 10.13, 0, .99),
                                       ('dev', 5, 12.05, 8.32, PI / 2, .99)):
        for index, sign in enumerate((-1, 1)):
            dx, _, dz = offset((x, 0, z), yaw, 0, 0, sign * gap / 2)
            stations.append((f'{role}-{first + index}', role, 'desk_pod', dx, dz,
                             (yaw + PI) % math.tau if sign == -1 else yaw))

    accents = {'lead-1': '#D9844F', 'codex-1': '#678DCC', 'agy-1': '#AA79C8'}
    for desk_id, role, kind, x, z, yaw in stations:
        pos = (x, 0, z)
        office.desks.append(dict(id=desk_id, role=role, kind=kind, pos=rounded(pos),
                                 rot=round(yaw, 6), wp='w_' + desk_id))
        executive = kind == 'desk_exec'
        office.add((FURNITURE if executive else STUDIO) + kind, pos, yaw, obstacle=True)
        height = .76 if executive else .75

        def prop(piece, dx, dz, angle=0, scale=1, *, level=height, export_item=False):
            return office.add(FURNITURE + piece, offset(pos, yaw, dx, level, dz),
                              yaw + angle, scale, item=export_item)

        if executive:
            for side in (-1, 1):
                prop('monitor_27', side * .36, -.18, side * .095)
            prop('monitor_vertical', -.78, -.17, .30, .84, export_item=True)
            prop('desk_lamp', .84, -.12, -.4)
        prop('keyboard', 0 if executive else -.12, .14 if executive else .18)
        prop('mug', -.74 if executive else -.68, .12 if executive else .20, .38)
        for layer, material in enumerate(('M_walnut', 'M_paper', 'M_wood_slat')):
            book = furnishing_box('Desk field notebook', offset(pos, yaw, -.67 + layer * .011,
                                                                 height + .011 + layer * .019, -.062),
                                  (.207 - layer * .017, .018, .153 - layer * .012), material, .003)
            book.rotation_euler.z = yaw + (.13 if layer == 2 else -.18)
        if desk_id not in accents:
            prop('plant_small', .50, -.235, .6, .58, export_item=True)
        if desk_id in accents:
            mat = tinted(desk_id + ' desk mat', 'M_rubber', accents[desk_id])
            marker = ao.box(desk_id + ' felt desk mat', (.80 if executive else .68, .302, .009),
                            blender(offset(pos, yaw, -.02, height + .007, .195)), 'M_rubber')
            marker.rotation_euler.z = yaw
            marker.data.materials[0] = mat
            prop('plant_small', .61 if executive else .57, -.23, .27, .56, export_item=True)
            if role == 'agy':
                prop('laptop', .55, .19, -.24, .73, export_item=True)
            studio.point_light(desk_id + ' coloured reflection', blender(offset(pos, yaw, -.22, .94, .16)),
                               5, ao.hex_rgb(accents[desk_id]), .19)
        chair_pos = offset(pos, yaw, 0, 0, .68 if executive else .62)
        office.add(FURNITURE + 'chair_office', chair_pos, yaw, obstacle=True, obstacle_id=desk_id)
        lamp_x, lamp_z, lamp_y = (.86, -.07, 1.085) if executive else (.759, -.041, 1.015)
        office.practical(desk_id + '_task', offset(pos, yaw, lamp_x, lamp_y, lamp_z),
                         17 if desk_id in accents else 12, WARM, .22, 3.1, 2.45,
                         target=offset(pos, yaw, .23, .54, .20))
        studio.point_light(desk_id + ' screen bounce', blender(offset(pos, yaw, -.05, 1.11, .19)),
                           2.0 if desk_id in accents else .9, ao.hex_rgb(COOL), .20)


def build_ground_zones(office):
    add = office.add
    office.zone('lead', 'Lead Studio', 'users', (5.60, 1.87, 2.65))
    office.zone('library', 'Library', 'book', (.78, 2.66, 2.60))
    office.zone('server', 'Server', 'server', (1.10, 2.40, 5.5))
    office.zone('qa', 'Review & QA', 'check', (12.05, 2.4, 4.45))
    office.zone('lounge', 'Lounge', 'coffee', (1.85, 1.72, 9.76))
    office.zone('dev', 'Dev Studio', 'users', (8.28, 1.65, 8.9))

    for i, z in enumerate((1.1, 2.32, 3.54)):
        bookshelf(office, f'library_{i + 1}', (.41, 0, z), PI / 2, tall=True)
    bookshelf(office, 'lead_books', (5.51, 0, .49))
    bookshelf(office, 'lead_side_books', (7.72, 0, .38), tall=True)
    bookshelf(office, 'research_end_books', (1.91, 0, 2.855), scale=(.60, .91, .68))
    for pos, scale in (((.42, 2.4, 1.1), .83), ((4.91, .9, .48), 1), ((6.06, .9, .48), .76)):
        office.plant('plant_small', pos, .7, scale)
    office.plant('plant_tall', (3.76, 0, .54), .55, .80)
    for i, z in enumerate((4.93, 5.6, 6.27)):
        add(FURNITURE + 'server_rack', (.76, 0, z), PI / 2, item=True, obstacle=True)
        office.practical(f'server_status_{i + 1}', (1.27, 1.1, z), 6, '#79DBB5', .24, 1.7, 1.6)
    office.plant('plant_tall', (.65, 0, 7.05), 1.18, .88)
    office.plant('plant_hanging', (.31, 3.75, 6.76), -.55, 1.17)
    office.plant('plant_hanging', (8.14, 5.10, .38), .19, 1.13)
    office.plant('plant_floor_large', (9.45, 0, .67), -.45, .85)
    office.sconce('lead_left_sconce', (3.73, 2.86, .14))
    office.sconce('lead_right_sconce', (6.7, 2.88, .14))
    office.sconce('library_sconce', (.15, 2.94, 3.64), PI / 2)
    office.sconce('server_sconce', (.15, 2.7, 7.54), PI / 2)
    office.sconce('qa_sconce', (14.63, 2.41, .14))
    glass_board(office, 'qa_board_a', (14.24, 0, 3.75), .31)
    glass_board(office, 'qa_board_b', (15.24, 0, 3.70), .47)
    bookshelf(office, 'qa_books', (14.31, 0, .49))
    office.plant('plant_tall', (15.43, 0, .74), .64, .9)
    office.plant('plant_floor_large', (14.23, 0, 1.66), -.24, .66)
    office.plant('plant_tall', (15.29, 0, 11.20), .5, .95)

    bookshelf(office, 'dev_left_books', (5.02, 0, 9.84))
    office.plant('plant_small', (4.54, .9, 9.84), -.15, .88)
    bookshelf(office, 'dev_middle_books', (8.55, 0, 7.96), -.06, scale=(.97, 1, .85))
    office.plant('plant_small', (8.99, .90, 7.96), -.53, .90)
    bookshelf(office, 'dev_right_books', (12.05, 0, 9.55))
    office.plant('plant_small', (12.57, .9, 9.55), .91, 1.22)
    office.plant('plant_floor_large', (10.5, 0, 10.69), .97, .81)
    rug = add(STUDIO + 'rug_large', (2.00, 0, 9.63), PI / 2, (1.29, 1, 1.48), item=True)
    striped_lounge_rug(rug)
    sofa, sofa_yaw = (.89, .02, 9.73), PI / 2
    sofa_obj = add(FURNITURE + 'sofa_3', sofa, sofa_yaw, item=True, obstacle=True, obstacle_id='sofa')
    cream = tinted('Lounge warm cream upholstery', 'M_fabric_grey', '#D7C4A9')
    for slot in sofa_obj.material_slots:
        if slot.material == ao.mat('M_fabric_grey'):
            slot.link, slot.material = 'OBJECT', cream
    for x, angle in ((-.83, -.19), (.81, .25)):
        cushion = furnishing_box('Lounge chestnut throw pillow', offset(sofa, sofa_yaw, x, .58, -.06),
                                 (.33, .32, .158), 'M_leather_tan', .066)
        cushion.rotation_euler = (.13, angle, sofa_yaw)
    armchairs = [((2.64, .018, 8.08), -.34, STUDIO + 'armchair'),
                 ((2.73, .018, 10.93), 3.39, FURNITURE + 'lounge_chair')]
    for index, (pos, yaw, model) in enumerate(armchairs, 1):
        add(model, pos, yaw, item=True, obstacle=True, obstacle_id=f'arm-{index}')
    table, table_yaw = (2.53, .019, 9.70), PI / 2
    add(FURNITURE + 'coffee_table', table, table_yaw, item=True, obstacle=True)
    add(FURNITURE + 'mug', offset(table, table_yaw, -.31, .402, -.065), .8, item=True)
    office.plant('plant_small', offset(table, table_yaw, .29, .402, .051), .44, .83)
    office.plant('plant_tall', (.80, 0, 11.47), 2.4, .91)
    office.plant('plant_floor_large', (3.37, 0, 11.6), -.74, .68)
    globe = (.89, 0, 8.0)
    add(STUDIO + 'globe_lamp', globe, item=True, obstacle=True)
    # The visible globe is opaque so place its radiating light just outside the diffuser.
    office.practical('lounge_globe', (globe[0] + .14, 1.24, globe[2] + .093), 46, '#FFC38A', .21, 7.2, 4.8)
    for name, pos in (
        ('library_lamp_near', (.42, 2.40, 2.48)), ('library_lamp_far', (.42, 2.40, 3.60)),
        ('research_end_lamp', (2.18, .82, 2.85)), ('lead_books_lamp', (5.48, .90, .49)),
        ('lead_side_lamp', (7.68, 2.40, .40)), ('qa_shelf_lamp', (14.06, .90, .49)),
        ('dev_left_lamp', (5.51, .90, 9.84)), ('dev_middle_lamp', (8.10, .90, 7.96)),
        ('dev_right_lamp', (11.55, .90, 9.55)), ('lounge_table_lamp', (2.53, .422, 9.70)),
    ):
        table_lamp(office, name, pos)
    office.plant('plant_floor_large', (8.64, 0, .51), .25, .89)
    office.plant('plant_tall', (5.18, 0, 11.58), -.59, .64)
    glass_nook(office)
    add(FURNITURE + 'floor_lamp', (7.13, 0, 4.21), -.29, .9, item=True, obstacle=True)
    office.practical('studio_floor_lamp', (7.13, 1.25, 4.24), 44, WARM, .31, 5, 3.6,
                     target=(6.8, .05, 4.61))

    for index, across in enumerate((-.599, 0, .599), 1):
        x, _, z = offset(sofa, sofa_yaw, across, 0, .04)
        office.lounge.append(dict(id=f'sofa-{index}', pos=rounded((x, 0, z)), rot=sofa_yaw, anim='rest'))
    for index, (pos, yaw, _) in enumerate(armchairs, 1):
        x, _, z = offset(pos, yaw, 0, 0, .04)
        office.lounge.append(dict(id=f'arm-{index}', pos=rounded((x, 0, z)), rot=yaw, anim='rest'))


def furnishing_box(name, pos, size, material, bevel=.008):
    width, height, depth = size
    return ao.box(name, (width, depth, height), blender(pos), material, bevel)


def ball(name, pos, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, location=blender(pos))
    obj = bpy.context.object
    obj.name = name
    obj.scale = (scale[0], scale[2], scale[1])
    obj.data.materials.append(ao.mat(material))
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def recreation_spot(office, name, pos, yaw, zone, anim='idle'):
    office.lounge.append(dict(id=name, pos=rounded(pos), rot=round(yaw, 6), anim=anim, zone=zone))


def build_ping_pong(office):
    center = (19.85, 0, 9.34)
    width, depth, height = 2.74, 1.525, .76
    office.obstacles.append((center[0], center[2], 1, 0, width / 2, depth / 2, 'ping-table'))

    def box(name, x, y, z, size, mat, bevel=.006):
        return furnishing_box(name, offset(center, 0, x, y, z), size, mat, bevel)

    box('Ping pong regulation surface', 0, height - .022, 0, (width, .044, depth), 'M_fabric_sage')
    box('Ping pong underframe', 0, .679, 0, (2.62, .115, 1.41), 'M_metal_black')
    for sign in (-1, 1):
        box('Ping pong end line', sign * (width / 2 - .014), height + .001, 0,
            (.020, .002, depth - .008), 'M_paper', 0)
        box('Ping pong sideline', 0, height + .001, sign * (depth / 2 - .014),
            (width - .05, .002, .020), 'M_paper', 0)
        box('Ping pong leg brace', sign * .91, .24, 0, (.049, .047, 1.14), 'M_metal_black')
        box('Net clamp', 0, .748, sign * .798, (.078, .083, .079), 'M_metal_black')
        box('Net post', 0, .825, sign * .833, (.023, .173, .023), 'M_metal_black')
        for side in (-1, 1):
            box('Ping pong steel leg', sign * .91, .33, side * .55, (.058, .66, .058), 'M_metal_black')
            box('Ping pong foot', sign * .91, .021, side * .55, (.115, .042, .114), 'M_rubber')
    box('Ping pong doubles line', 0, height + .001, 0, (width - .052, .002, .008), 'M_paper', 0)
    box('Ping pong net tape', 0, .907, 0, (.014, .012, 1.665), 'M_paper')
    for index in range(76):
        box('Ping pong net warp', 0, .832, -.822 + 1.644 * index / 75,
            (.0018, .143, .0025), 'M_fabric_grey', 0)
    for index in range(7):
        box('Ping pong net weft', 0, .769 + index * .020, 0,
            (.0025, .0025, 1.645), 'M_fabric_grey', 0)
    ball('Ping pong ball in play', offset(center, 0, .27, 1.005, -.11), (.020,) * 3, 'M_paper')
    for name, side, lateral in (('ping-west', -1, -.16), ('ping-east', 1, .18)):
        pos = offset(center, 0, side * 1.88, 0, lateral)
        yaw = math.atan2(center[0] - pos[0], center[2] - pos[2])
        recreation_spot(office, name, pos, yaw, 'recreation')
    office.practical('ping_table_pool', (center[0], 3.02, center[2]), 63, '#DAE5FF', 1.45, 6, 4.5,
                     target=offset(center, 0, 0, .6, 0))
    target = blender((21.64, .92, 9.54))
    pbr.area_light('Ping pong cool rim', target, blender((23.3, 2.8, 11.38)) - target,
                   48, (.57, .72, 1), 2.1)


def cut_pocket(surface, pos):
    cutter = ao.cylinder('Pocket cutter', .086, .30, blender(pos), verts=24)
    modifier = surface.modifiers.new('Pocket opening', 'BOOLEAN')
    modifier.object = cutter
    bpy.context.view_layer.objects.active = surface
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def build_pool(office):
    center = (19.78, 0, 5.31)
    width, depth = 2.5, 1.4
    office.obstacles.append((center[0], center[2], 1, 0, width / 2, depth / 2, 'pool-table'))
    office.add(STUDIO + 'rug_large', center, scale=(1.28, 1, 1.25), item=True)

    def box(name, x, y, z, size, mat, bevel=.01):
        return furnishing_box(name, offset(center, 0, x, y, z), size, mat, bevel)

    bed = box('Pool playing cloth', 0, .725, 0, (2.40, .068, 1.30), 'M_fabric_sage')
    box('Pool cabinet', 0, .604, 0, (2.42, .172, 1.32), 'M_walnut', .018)
    for x in (-.85, .85):
        for z in (-.45, .45):
            box('Pool leg', x, .285, z, (.139, .57, .139), 'M_walnut', .025)
            box('Pool brass foot', x, .040, z, (.157, .055, .157), 'M_copper')
    for side in (-1, 1):
        box('Pool end rail', side * 1.194, .750, 0, (.112, .100, 1.05), 'M_walnut', .014)
        box('Pool end cushion', side * 1.124, .769, 0, (.032, .035, 1.04), 'M_fabric_sage')
        for x in (-.624, .624):
            box('Pool long rail', x, .750, side * .649, (.960, .100, .102), 'M_walnut', .015)
            box('Pool long cushion', x, .768, side * .585, (.965, .038, .033), 'M_fabric_sage')
            for dx in (-.26, 0, .26):
                box('Pool rail marker', x + dx, .799, side * .658, (.027, .002, .014), 'M_paper', .001)
        for x in (-1.162, 0, 1.162):
            pos = offset(center, 0, x, .75, side * .597)
            cut_pocket(bed, pos)
            connector = box('Pool rail pocket cap', x, .751, side * .626,
                            (.176 if x else .288, .098, .148), 'M_metal_black')
            cut_pocket(connector, pos)
            ao.cylinder('Pool pocket shadow', .081, .013,
                        blender(offset(center, 0, x, .697, side * .597)), 'M_rubber', verts=24)

    radius, pitch = .0285, .061
    colors = ('M_paper', 'M_copper', 'M_rubber', 'M_leather_tan', 'M_leaf', 'M_oak')
    for row in range(5):
        for col in range(row + 1):
            pos = offset(center, 0, .38 + row * pitch * .866, .759 + radius, (col - row / 2) * pitch)
            ball('Racked pool ball', pos, (radius,) * 3, colors[(row * 2 + col) % len(colors)])
    ball('Pool cue ball', offset(center, 0, -.71, .759 + radius, -.16), (radius,) * 3, 'M_paper')
    for z, skew in ((.355, .025), (.46, -.037)):
        start = offset(center, 0, -.92, .774, z)
        grip = offset(center, 0, -.57, .774, z + skew * .25)
        end = offset(center, 0, .50, .769, z + skew)
        studio.rod('Pool cue handle', blender(start), blender(grip), .013, 'M_walnut')
        studio.rod('Pool cue shaft', blender(grip), blender(end), .008, 'M_oak')

    for side in (-1, 1):
        box('Billiards slim suspension', side * .72, 2.98, 0, (.012, .32, .012), 'M_copper')
    box('Billiards pendant rail', 0, 2.82, 0, (1.81, .068, .080), 'M_walnut', .015)
    for index, x in enumerate((-.60, 0, .60), 1):
        pos = offset(center, 0, x, 2.48, 0)
        studio.spun('Billiards conical brass shade',
                    [(.224, 0), (.200, .035), (.076, .226), (.032, .251)],
                    blender(pos), 'M_copper', sides=28)
        ao.cylinder('Billiards warm diffuser', .199, .018,
                    blender(offset(pos, 0, 0, -.010, 0)), 'M_led_warm', verts=28)
        box('Billiards shade stem', x, 2.759, 0, (.030, .13, .030), 'M_metal_black')
        office.practical(f'pool_pendant_{index}', offset(pos, 0, 0, -.038, 0), 38, '#FFD5A5', .48, 5, 3.5,
                         target=offset(center, 0, x, .72, 0))
    for name, x, z in (('pool-west', -1.78, -.11), ('pool-front', -.40, 1.22), ('pool-east', 1.80, .10)):
        recreation_spot(office, name, offset(center, 0, x, 0, z), math.atan2(-x, -z),
                        'recreation', 'think' if name == 'pool-west' else 'idle')


def build_bar(office):
    center = (19.62, 0, 2.11)
    office.obstacles.extend(((center[0], center[2], 1, 0, 1.51, .40, 'bar-counter'),
                             (center[0], .33, 1, 0, 1.57, .225, 'bar-back')))

    def box(name, x, y, z, size, mat, bevel=.009):
        return furnishing_box(name, offset(center, 0, x, y, z), size, mat, bevel)

    box('Bar walnut body', 0, .49, 0, (2.88, .97, .64), 'M_walnut', .015)
    box('Bar black marble counter', 0, 1.015, 0, (3.02, .088, .80), 'M_marble_black', .018)
    box('Bar under-counter diffuser', 0, .949, .380, (2.94, .014, .024), 'M_led_warm', .003)
    box('Bar recessed plinth', 0, .072, .345, (2.83, .142, .062), 'M_metal_black')
    for index in range(36):
        box('Bar fluted walnut', -1.365 + index * .078, .507, .335, (.047, .775, .052), 'M_wood_slat')
    box('Bar foot rail', 0, .246, .429, (2.68, .040, .038), 'M_copper', .012)

    for index, x in enumerate((-1.11, -.37, .37, 1.11), 1):
        pos = offset(center, 0, x, 0, .78)
        seat_id = f'bar-stool-{index}'
        office.obstacles.append((pos[0], pos[2], 1, 0, .225, .225, seat_id))
        for label, radius, height, y, mat in (
            ('upholstered seat', .214, .076, .702, 'M_leather_tan'),
            ('walnut shell', .217, .035, .649, 'M_walnut'),
            ('pedestal', .031, .59, .329, 'M_metal_black'),
            ('plinth', .221, .053, .028, 'M_metal_black'),
        ):
            ao.cylinder(f'Stool {label}', radius, height, blender(offset(pos, 0, 0, y, 0)), mat, verts=24)
        bpy.ops.mesh.primitive_torus_add(major_radius=.154, minor_radius=.012, major_segments=24,
                                        minor_segments=8, location=blender(offset(pos, 0, 0, .276, 0)))
        bpy.context.object.name = 'Stool circular foot rest'
        bpy.context.object.data.materials.append(ao.mat('M_copper'))
        recreation_spot(office, seat_id, (pos[0], .260, pos[2]), PI, 'bar', 'sit_idle')

    back = .33 - center[2]
    box('Back bar cabinetry', 0, .475, back, (3.12, .95, .44), 'M_walnut')
    box('Back bar worktop', 0, .956, back, (3.13, .066, .445), 'M_marble_black')
    for y in (1.48, 1.98):
        box('Walnut display shelf', 0, y, back - .085, (3.12, .048, .332), 'M_walnut')
        box('Back bar shelf light', 0, y - .028, back + .06, (2.92, .012, .022), 'M_led_warm')
        office.practical(f'bar_shelf_{y}', offset(center, 0, 0, y - .05, back + .10), 19, AMBER, 1.05, 4, 2.8,
                         target=offset(center, 0, 0, y - .41, back + .10))
    for x in (-1.5, 1.5):
        box('Back bar shelf upright', x, 1.54, back - .212, (.038, 1.20, .058), 'M_metal_black')
    for index, x in enumerate((-1.21, -.99, -.81, -.59, -.35, -.12, .19, .41, .67, .91, 1.18)):
        shelf = 1.505 if index % 3 else 2.006
        height = (.19, .27, .23, .30)[index % 4]
        radius = (.036, .044, .049)[index % 3]
        material = ('M_leaf', 'M_copper', 'M_glass_smoked', 'M_walnut')[index % 4]
        studio.spun('Back bar bottle',
                    [(radius, .006), (radius, height * .72), (.021, height * .85), (.017, height)],
                    blender(offset(center, 0, x, shelf, back - .07)), material)
        box('Bottle neck seal', x, shelf + height + .004, back - .07,
            (.034, .014, .034), 'M_copper', .005)
        if index % 3 == 1:
            box('Bottle paper label', x, shelf + height * .45, back - .069 + radius,
                (.062, .064, .005), 'M_paper', .001)
    for index in range(6):
        studio.spun('Back bar glass',
                    [(.033, .003), (.047, .107), (.044, .107), (.030, .013), (.001, .013)],
                    blender(offset(center, 0, .81 + index * .108, 1.505, back + .04)), 'M_glass', sides=12)
    box('Espresso machine', -.86, 1.139, back + .01, (.54, .298, .34), 'M_metal_black', .019)
    box('Espresso machine brushed controls', -.86, 1.217, back + .189, (.455, .049, .018), 'M_aluminum')
    box('Espresso drip tray', -.86, 1.005, back + .20, (.425, .037, .10), 'M_aluminum')
    for x in (-.98, -.74):
        box('Espresso coffee spout', x, 1.105, back + .182, (.047, .063, .045), 'M_copper')
    office.add(FURNITURE + 'mug', offset(center, 0, -.74, 1.024, back + .225), .1, .79, item=True)
    for x, z in ((-.32, .07), (1.20, -.12)):
        office.add(FURNITURE + 'mug', offset(center, 0, x, 1.059, z), -.25, item=True)
    office.plant('plant_small', offset(center, 0, -1.23, 1.06, -.17), .64, .81)

    for index, x in enumerate((-1.05, 0, 1.05), 1):
        pos = offset(center, 0, x, 2.25, -.04)
        studio.spun('Bar pendant copper shade',
                    [(.16, 0), (.14, .028), (.085, .128), (.039, .17)], blender(pos), 'M_copper', sides=24)
        ao.cylinder('Bar pendant warm diffuser', .143, .015,
                    blender(offset(pos, 0, 0, -.009, 0)), 'M_led_warm', verts=24)
        ao.cylinder('Bar pendant drop', .009, .62, blender(offset(pos, 0, 0, .48, 0)), 'M_metal_black')
        office.practical(f'bar_pendant_{index}', offset(pos, 0, 0, -.035, 0), 47, '#FFCF9D', .34, 6.5, 3.5,
                         target=offset(center, 0, x, .82, .08))
    box('Bar pendant rail', 0, 3.035, -.04, (2.46, .067, .067), 'M_metal_black')
    for x in (-1.14, 1.14):
        box('Bar pendant bracket', x, 3.035, -.98, (.067, .067, 2.02), 'M_metal_black')
    office.practical('bar_counter_edge', offset(center, 0, 0, .92, .39), 15, AMBER, 1.10, 2.6, 2.9,
                     target=offset(center, 0, 0, .40, .50))


GAME_LETTERS = {
    'G': ('01110', '10000', '10000', '10111', '10001', '10001', '01110'),
    'A': ('01110', '10001', '10001', '11111', '10001', '10001', '10001'),
    'M': ('10001', '11011', '10101', '10101', '10001', '10001', '10001'),
    'E': ('11111', '10000', '10000', '11110', '10000', '10000', '11111'),
    'Z': ('11111', '00001', '00010', '00100', '01000', '10000', '11111'),
    'O': ('01110', '10001', '10001', '10001', '10001', '10001', '01110'),
    'N': ('10001', '11001', '11001', '10101', '10011', '10011', '10001'),
}


def dartboard(pos):
    rim = ao.cylinder('Darts wall cabinet rim', .306, .055, blender(pos), 'M_walnut', verts=40)
    rim.rotation_euler.x = PI / 2
    colors = ('M_wall_charcoal', 'M_paper', 'M_leaf', 'M_copper')
    for band, (inner, outer) in enumerate(((.024, .153), (.153, .180), (.180, .237), (.237, .259))):
        points = [[], []]
        for index in range(20):
            angles = [math.tau * (index + step / 4) / 20 for step in range(5)]
            patch = [blender(offset(pos, 0, radius * math.cos(a), radius * math.sin(a), .030))
                     for radius, arc in ((outer, angles), (inner, reversed(angles))) for a in arc]
            points[index % 2].append(patch)
        for side, sectors in enumerate(points):
            indices = [tuple(range(i * 10, (i + 1) * 10)) for i in range(len(sectors))]
            studio.mesh('Dartboard scoring sectors', [point for poly in sectors for point in poly],
                        indices, colors[2 * (band % 2) + side])
    center = ao.cylinder('Dartboard bull', .024, .007,
                         blender(offset(pos, 0, 0, 0, .033)), 'M_copper', verts=18)
    center.rotation_euler.x = PI / 2


def games_seating(office):
    rug = office.add(STUDIO + 'rug_large', (18.21, 0, 7.99), 0, (.68, 1, .72), item=True)
    striped_lounge_rug(rug)
    for index, (x, z, yaw, mat) in enumerate(((17.79, 8.29, 1.51, 'M_leather_tan'),
                                             (18.69, 7.78, 3.03, 'M_fabric_sage')), 1):
        name = f'games-pouf-{index}'
        pos = (x, .018, z)
        office.obstacles.append((x, z, 1, 0, .365, .365, name))
        studio.spun('Games lounge upholstered pouf',
                    [(.263, .014), (.324, .043), (.357, .13), (.352, .23),
                     (.316, .36), (.248, .412), (.12, .424)],
                    blender(pos), mat, sides=32)
        studio.spun('Pouf lower piping',
                    [(.354, .198), (.358, .205), (.356, .213)], blender(pos), mat, sides=32)
        recreation_spot(office, name, (x, -.036, z), yaw, 'recreation', 'rest')
    office.practical('recreation_lounge_warm', (17.99, 3.11, 7.64), 111, '#FFD4A6', 1.82, 7.5, 5.5,
                     target=(18.09, .24, 8.03))


def build_recreation(office):
    build_ping_pong(office)
    build_pool(office)
    build_bar(office)
    office.zone('recreation', 'Game Zone', 'users', (19.85, 1.85, 7.40))
    office.zone('bar', 'Bar', 'coffee', (19.62, 1.79, 2.44))
    games_seating(office)
    office.plant('plant_floor_large', (22.16, 0, .68), .28, .91)
    office.plant('plant_tall', (22.65, 0, 5.60), -.34, .99)
    office.plant('plant_tall', (22.17, 0, 11.35), -.41, .78)
    sign = (16.99, 2.12, .157)
    furnishing_box('Game Zone sign back', sign, (1.42, .73, .072), 'M_walnut', .023)
    furnishing_box('Game Zone score board', offset(sign, 0, 0, 0, .042), (1.30, .61, .018), 'M_metal_black')
    for index, letter in enumerate('GAME ZONE'):
        for row, line in enumerate(GAME_LETTERS.get(letter, ())):
            for col, pixel in enumerate(line):
                if pixel == '1':
                    x = (index * 6 + col - 26) * .021
                    furnishing_box('Game Zone pixel letter', offset(sign, 0, x, .218 - row * .021, .055),
                                   (.019, .019, .008), 'M_led_warm', .001)
    for x in (-.24, .24):
        furnishing_box('Manual scoreboard card', offset(sign, 0, x, -.14, .061), (.30, .202, .023), 'M_rubber')
        for index in range(4):
            furnishing_box('Scoreboard tally', offset(sign, 0, x - .074 + index * .048, -.139, .074),
                           (.013, .103, .006), 'M_paper', .001)
    office.sconce('game_sign', offset(sign, 0, 0, .57, -.017))
    dartboard((16.99, 1.43, .20))


def build_routes(office):
    # Use obstacle footprints from the assembled scene so a furniture move also moves its clearance.
    clearance, step = .31, .25

    def free(point, radius=clearance, ignore=None):
        x, z = point
        if not (.18 + radius <= x <= ROOM['width'] - radius and
                .18 + radius <= z <= ROOM['depth'] - radius):
            return False
        for cx, cz, c, s, half_x, half_z, obstacle_id in office.obstacles:
            if ignore is not None and obstacle_id == ignore:
                continue
            dx, dz = x - cx, z - cz
            u, v = dx * c - dz * s, dx * s + dz * c
            if math.hypot(max(0, abs(u) - half_x), max(0, abs(v) - half_z)) < radius:
                return False
        return True

    def walkable(a, b, seat=None, radius=clearance):
        distance = math.dist(a, b)
        count = max(1, math.ceil(distance / .06))
        for i in range(count + 1):
            fraction = i / count
            point = (a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction)
            available = radius if seat is None else min(radius, .125 + distance * (1 - fraction) * .48)
            if not free(point, available, seat):
                return False
        return True

    aisles = (
        ('dev pods 1–2', ((7.17, 7.42), (7.17, 10.86))),
        ('dev pods 2–3', ((10.02, 7.40), (10.02, 8.78), (10.14, 8.95), (10.24, 9.12), (10.24, 9.90))),
        ('dev pod 3 to stairs', ((14.07, 5.88), (14.07, 10.10))),
        ('office to recreation', ((16.67, 1.1), (16.67, 11.25))),
        ('behind the bar', ((17.4, 1.12), (21.43, 1.12))),
        ('bar to pool', ((17.25, 3.82), (22.26, 3.82))),
        ('pool to ping pong', ((17.25, 6.75), (22.13, 6.75))),
        ('in front of recreation', ((16.67, 11.04), (21.37, 11.04))),
    )
    for label, points in aisles:
        if not all(walkable(a, b, radius=.55) for a, b in zip(points, points[1:])):
            raise ValueError(f'Aisle between {label} is narrower than 1.10 m')
    print(f'[office] {len(aisles)} office and recreation aisles verified with 1.10 m clearance', flush=True)

    grid = {(i, j) for i in range(1, round(ROOM['width'] / step))
            for j in range(1, round(ROOM['depth'] / step)) if free((i * step, j * step))}

    def world(cell):
        return tuple(axis * step for axis in cell)

    root = (27, 25)
    if root not in grid:
        raise ValueError('Central aisle is obstructed')
    parent = {root: None}
    queue = deque([root])
    neighbors = ((0, -1), (-1, 0), (1, 0), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1))
    while queue:
        cell = queue.popleft()
        for dx, dz in neighbors:
            candidate = (cell[0] + dx, cell[1] + dz)
            if candidate in grid and candidate not in parent and walkable(world(cell), world(candidate)):
                parent[candidate] = cell
                queue.append(candidate)

    waypoints, edges = office.layout['waypoints'], office.layout['edges']
    waypoints['w_main'] = world(root)

    def nearest(point, excluded=()):
        return min((cell for cell in parent if cell not in excluded),
                   key=lambda cell: (math.dist(world(cell), point), cell))

    def approach(name, pos, aims, seat):
        candidates = [(min(math.dist(world(cell), point) + index * .035 for index, point in enumerate(aims)), cell)
                      for cell in parent if math.dist(world(cell), pos) < 1.14 and walkable(world(cell), pos, seat)]
        if not candidates:
            raise ValueError(f'No walkable approach to {name}')
        return min(candidates)[1]

    def route(name, cell):
        path = [world(cell)]
        while cell != root:
            cell = parent[cell]
            path.append(world(cell))
        waypoints[name] = path[0]
        previous, index = name, 0
        while index < len(path) - 1:
            end = len(path) - 1
            while not walkable(path[index], path[end]):
                end -= 1
            node = 'w_main' if end == len(path) - 1 else f'w_{round(path[end][0] / step)}_{round(path[end][1] / step)}'
            waypoints[node] = path[end]
            edge = sorted((previous, node))
            if edge not in edges:
                edges.append(edge)
            previous, index = node, end
        if len(path) == 1:
            edges.append(sorted((name, 'w_main')))

    for desk in office.desks:
        seat_depth = .68 if desk['kind'] == 'desk_exec' else .62
        approaches = [offset(desk['pos'], desk['rot'], x, 0, seat_depth + dz)[::2]
                      for x, dz in ((0, .69), (-.69, .17), (.69, .17))]
        seat = offset(desk['pos'], desk['rot'], 0, 0, seat_depth - .06)[::2]
        route(desk['wp'], approach(desk['id'], seat, approaches, desk['id']))
    for spot in office.lounge:
        name = spot['id']
        spot['wp'] = 'w_' + name
        position = spot['pos'][::2]
        if spot['anim'] in ('idle', 'think'):
            route(spot['wp'], approach(name, position, [position], None))
        else:
            reach = -.68 if spot.get('zone') == 'bar' else .68
            target = offset(spot['pos'], spot['rot'], 0, 0, reach)[::2]
            seat = 'sofa' if name.startswith('sofa') else name
            route(spot['wp'], approach(name, position, [target], seat))
    standing = ((3.40, 7.78), (3.38, 9.50), (3.55, 10.95), (4.30, 11.28), (1.76, 7.49),
                (2.40, 6.60), (2.85, 5.77), (3.62, 4.86), (3.54, 3.04), (3.69, 1.09),
                (7.47, 1.03), (7.68, 4.83), (6.54, 6.76), (7.05, 8.69), (7.17, 10.43),
                (10.22, 7.02), (10.61, 5.81), (14.16, 3.56), (13.86, 6.45), (13.48, 11.04))
    used = set()
    for index, point in enumerate(standing, 1):
        cell = nearest(point, used)
        if math.dist(world(cell), point) > .8:
            raise ValueError(f'No open standing position near {point}')
        used.add(cell)
        name = f'stand-{index}'
        x, z = world(cell)
        office.lounge.append(dict(id=name, pos=[x, 0, z], rot=round(math.atan2(2.3 - x, 9.65 - z), 6),
                                  anim='idle', wp='w_' + name))
        route('w_' + name, cell)


def build_people(office):
    desks = {desk['id']: desk for desk in office.desks}
    focus = [('lead-1', ('#CA734F', '#45333A', '#F4D9C1', '#E3B18D', '#482921'), 'lanyard', 'sock_back'),
             ('codex-1', ('#548DC5', '#303944', '#B0D7EE', '#AF7456', '#242D41'), 'headset', 'sock_head_top'),
             ('agy-1', ('#9B5AB4', '#382C42', '#CE9ADF', '#CD9875', '#562867'), 'visor', 'sock_head_top')]
    cast = []
    for name, colors, accessory, socket in focus:
        desk = desks[name]
        pos = offset(desk['pos'], desk['rot'], 0, 0, .62 if name == 'lead-1' else .56)
        cast.append((name, pos, desk['rot'] + PI, 'sit_type', colors, accessory, socket, 0))
    for spot, colors, lift in ((office.lounge[1], ('#687C65', '#3E4247', '#D6D1AB', '#9C6145', '#30231F'), -.009),
                               (office.lounge[3], ('#AF8C63', '#41404D', '#F2DBBD', '#E7B999', '#6C4130'), -.016)):
        cast.append((spot['id'], spot['pos'], spot['rot'], 'rest', colors, None, None, lift))
    game_cast = {
        'ping-west': ('idle', ('M_leaf_light', 'M_wall_charcoal', 'M_paper', 'C_skin', 'C_hair')),
        'ping-east': ('idle', ('M_copper', 'M_metal_black', 'M_paper', 'C_skin', 'C_hair')),
        'bar-stool-2': ('sit_idle', ('M_fabric_sage', 'M_walnut_dark', 'M_paper', 'C_skin', 'C_hair')),
    }
    for spot in office.lounge:
        if spot['id'] in game_cast:
            clip, colors = game_cast[spot['id']]
            cast.append((spot['id'], spot['pos'], spot['rot'], clip, colors, None, None, 0))

    scene = bpy.context.scene
    scene.render.fps = 24
    for index, (name, pos, yaw, clip, colors, accessory, socket, lift) in enumerate(cast):
        before = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(ASSETS / 'characters/base.glb'),
                                  bone_heuristic='BLENDER', disable_bone_shape=True)
        imported = set(scene.objects) - before
        rig = next(obj for obj in imported if obj.type == 'ARMATURE')
        root = next(obj for obj in imported if obj.parent is None)
        root.name = 'Agent at ' + name
        root.matrix_world = Matrix.Translation(blender((pos[0], pos[1] + lift, pos[2]))) @ Matrix.Rotation(yaw, 4, 'Z')
        animation = rig.animation_data
        track = next(track for track in animation.nla_tracks if track.name == clip)
        strip = track.strips[0]
        for candidate in animation.nla_tracks:
            candidate.mute = True
        animation.action = strip.action
        animation.action_slot = strip.action_slot
        # Freeze each character at a different moment without changing the supplied motion.
        scene.frame_set(round(strip.action.frame_range[0]) + 4 + index * 4)
        pose = [(bone.name, bone.matrix_basis.copy()) for bone in rig.pose.bones]
        rig.animation_data_clear()
        for bone_name, basis in pose:
            rig.pose.bones[bone_name].matrix_basis = basis
        if name.startswith('ping-'):
            pose_ping_player(rig, name == 'ping-west')
        bpy.context.view_layer.update()
        hips = rig.matrix_world @ rig.pose.bones['hips'].head
        if clip in characters.SEATED and abs(hips.z - (.48 + pos[1] + lift)) > .025:
            raise ValueError(f'{name} did not land at seated hips height: {hips.z:.3f}')
        shirts = dict(zip(('C_top', 'C_bottom', 'C_accent', 'C_skin', 'C_hair'), colors))
        for body in (obj for obj in imported if obj.type == 'MESH'):
            for slot in body.material_slots:
                material = slot.material.name.split('.', 1)[0]
                if material in shirts:
                    color = shirts[material]
                    slot.link = 'OBJECT'
                    slot.material = tinted(name + ' ' + material, material, color) if color.startswith('#') else ao.mat(color)
        if name.startswith('ping-'):
            hand = rig.pose.bones['hand.R']
            grip = rig.matrix_world @ hand.head.lerp(hand.tail, .57)
            ping_paddle(grip, yaw, name == 'ping-west')
        if accessory:
            attachment = next(obj for obj in imported if obj.name.split('.', 1)[0] == socket)
            prop = office.add('characters/acc_' + accessory, (0, 0, 0))
            prop.matrix_world = attachment.matrix_world.copy()


def ping_paddle(grip, yaw, serving):
    axis = blender((.54 * math.sin(yaw), .84, .54 * math.cos(yaw))).normalized()
    normal = (VIEW - axis * VIEW.dot(axis)).normalized()
    across = normal.cross(axis).normalized()
    rotation = Matrix((across, normal, axis)).transposed().to_euler()
    studio.rod('Ping pong paddle handle', grip - axis * .034, grip + axis * .09, .016, 'M_walnut')
    center = grip + axis * .144
    pos = (center.x, center.z, -center.y)
    blade = ball('Ping pong paddle blade', pos, (.077, .090, .010), 'M_oak')
    rubber = ball('Ping pong paddle rubber', pos, (.073, .086, .012), 'M_copper' if serving else 'M_rubber')
    blade.rotation_euler = rubber.rotation_euler = rotation


def pose_ping_player(rig, serving):
    pose_offset, angles = characters.clip_pose('idle', 20 if serving else 44)
    if serving:
        angles.update({'spine': (-9, 0, -12), 'head': (12, 4, 4),
                       'upper_arm.R': (-22, -13, 7), 'lower_arm.R': (-64, 0, -21),
                       'upper_arm.L': (-25, 18, 0), 'lower_arm.L': (-37, 0, 14)})
    else:
        angles.update({'spine': (-6, 0, 10), 'head': (13, -8, -4),
                       'upper_arm.R': (-32, -19, -3), 'lower_arm.R': (-39, 0, -21),
                       'upper_arm.L': (-16, 15, 4), 'lower_arm.L': (-50, 0, 17)})
    characters.apply_pose(rig, pose_offset, angles)


def configure_scene(quick):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24 if quick else 128
    scene.cycles.adaptive_threshold = .045 if quick else .022
    scene.cycles.seed = 19
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.time_limit = 530
    scene.render.use_persistent_data = True
    preferences = bpy.context.preferences.addons['cycles'].preferences
    device_name = 'CPU'
    for backend in ('OPTIX', 'CUDA'):
        try:
            preferences.compute_device_type = backend
            preferences.refresh_devices()
            devices = [device for device in preferences.devices if device.type == backend]
            if not devices:
                continue
            for device in preferences.devices:
                device.use = device in devices
            scene.cycles.device = 'GPU'
            device_name = f'{backend} ({", ".join(device.name for device in devices)})'
            break
        except (RuntimeError, TypeError, ValueError) as error:
            print(f'[office] {backend}: {error}', flush=True)
    print(f'[office] Cycles device: {device_name}', flush=True)

    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.render.resolution_percentage = 50 if quick else 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .86
    world = bpy.data.worlds.new('Night over the office')
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes['Background']
    background.inputs['Color'].default_value = (.188, .185, .213, 1)
    background.inputs['Strength'].default_value = .23

    stage = ao.box('Charcoal to slate preview stage', (160, 160, .05), (8, -6, -.34), 'M_rubber', bevel=0)
    stage_mat = tinted('Muted charcoal stage gradient', 'M_rubber', '#21232A', .20)
    stage_tree = stage_mat.node_tree
    world_axes = stage_tree.nodes.new('ShaderNodeSeparateXYZ')
    stage_tree.links.new(stage_tree.nodes.new('ShaderNodeNewGeometry').outputs['Position'], world_axes.inputs[0])
    depth = stage_tree.nodes.new('ShaderNodeMapRange')
    depth.inputs['From Min'].default_value = -24
    depth.inputs['From Max'].default_value = 18
    stage_tree.links.new(world_axes.outputs['Y'], depth.inputs['Value'])
    gradient = stage_tree.nodes.new('ShaderNodeValToRGB')
    gradient.color_ramp.elements[0].color = (*ao.hex_rgb('#29282A'), 1)
    gradient.color_ramp.elements[1].color = (*ao.hex_rgb('#272930'), 1)
    stage_tree.links.new(depth.outputs['Result'], gradient.inputs[0])
    for socket in ('Base Color', 'Emission Color'):
        stage_tree.links.new(gradient.outputs['Color'], shader(stage_mat).inputs[socket])
    stage.data.materials[0] = stage_mat
    for name, location, target, energy, color, size in (
        ('Muted blue cutaway rim', (-5, 10.5, -5.7), (6.3, 3.4, 4.1), 1060, (.60, .69, .89), 9),
        ('Open front warm bounce', (10, 6.9, 15.7), (7.2, .8, 6.6), 459, (1, .85, .71), 11),
        ('Broad ceiling wash over desks', (5.7, 7.4, 6.2), (6.2, .5, 5.4), 390, (1, .79, .59), 7.3),
        ('Broad ceiling wash over recreation', (19.5, 6.25, 6.7), (19.5, .5, 6.3), 248, (1, .78, .56), 6.1),
        ('Warm pool of stair light', (14.65, 3.8, 8.2), (15.1, 1.6, 7.8), 67, (1, .62, .38), 2.6),
        ('Wall spill for the office sign', (6.15, 5.8, 3.5), (6.15, 4.20, .12), 78, (1, .81, .65), 3.15),
    ):
        center = blender(target)
        pbr.area_light(name, center, blender(location) - center, energy, color, size)

    studio.add_bloom(scene)
    tree = scene.compositing_node_group
    glare = next(node for node in tree.nodes if node.type == 'GLARE')
    glare.inputs['Threshold'].default_value = 1.03
    glare.inputs['Strength'].default_value = .41
    glare.inputs['Size'].default_value = .25
    output = next(node for node in tree.nodes if node.type == 'GROUP_OUTPUT')
    grade = tree.nodes.new('CompositorNodeColorBalance')
    grade.name = 'Amber highlights and cool shadows'
    grade.inputs[4].default_value = (.998, 1.0, 1.008, 1)
    grade.inputs[6].default_value = (1.012, 1.0, .987, 1)
    grade.inputs[8].default_value = (1.044, 1.002, .959, 1)
    tree.links.new(glare.outputs['Image'], grade.inputs['Image'])
    mask = tree.nodes.new('CompositorNodeEllipseMask')
    mask.inputs['Size'].default_value = (.99, .88)
    blur = tree.nodes.new('CompositorNodeBlur')
    blur.inputs['Size'].default_value = (420, 280)
    multiply = tree.nodes.new('ShaderNodeMix')
    multiply.data_type = 'RGBA'
    multiply.blend_type = 'MULTIPLY'
    multiply.inputs[0].default_value = .21
    tree.links.new(mask.outputs['Mask'], blur.inputs['Image'])
    tree.links.new(grade.outputs['Image'], multiply.inputs[6])
    tree.links.new(blur.outputs['Image'], multiply.inputs[7])
    tree.links.new(multiply.outputs[2], output.inputs['Image'])
    return scene


def camera_at(scene, name, points, padding):
    horizontal = [RIGHT.dot(blender(point)) for point in points]
    vertical = [UP.dot(blender(point)) for point in points]
    hmin, hmax = min(horizontal), max(horizontal)
    vmin, vmax = min(vertical), max(vertical)
    scale = max(hmax - hmin, (vmax - vmin) * 1920 / 1080) / padding
    center = RIGHT * ((hmax + hmin) / 2) + UP * ((vmax + vmin) / 2)
    data = bpy.data.cameras.new(name)
    data.type, data.ortho_scale = 'ORTHO', scale
    data.clip_end = 180
    camera = bpy.data.objects.new(name, data)
    scene.collection.objects.link(camera)
    camera.location = center + VIEW * 41
    camera.rotation_euler = (-VIEW).to_track_quat('-Z', 'Y').to_euler()
    return camera


def camera_views():
    width, depth, height = ROOM['width'], ROOM['depth'], ROOM['height']
    structure = [(x, -.30, z) for x in (0, width) for z in (0, depth)]
    structure += [(0, height, 0), (ROOM['mezz']['x1'], height, 0), (0, 3.55, depth), (width, 3.1, 0)]
    focus = [(0, height, 0), (ROOM['mezz']['x1'], height, 0), (0, 2.7, 11.8),
             (width, 2.75, 0), (21.70, .23, 9.55), (16.11, 0, 11.90)]
    wing = [(16.7, 0, 11.45), (22.68, 0, 11.16), (16.45, 2.75, .25), (22.75, 3.11, .18),
            (17.67, 1.82, 9.62), (22.0, 1.82, 9.65)]
    return (('still', structure, .90), ('hero', focus, .98), ('recreation', wing, .95))


def render(scene, quick, destination=None, only=None):
    destination = destination or (SCRATCH if quick else ASSETS / '_preview')
    destination.mkdir(parents=True, exist_ok=True)
    for name, points, padding in camera_views():
        if only and name != only:
            continue
        scene.camera = camera_at(scene, 'Office ' + name, points, padding)
        scene.render.filepath = str(destination / f'office-{name}.png')
        start = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        print(f'[office] {name}: {time.perf_counter() - start:.2f}s, ortho {scene.camera.data.ortho_scale:.3f}m', flush=True)


def assemble(quick, on_build=None):
    ao.reset_scene()
    office = Office()
    configure_materials(office)
    for group, builder in (
        ('walls', build_shell), ('mezzanine', build_meeting), ('desks', build_workstations),
        ('furniture', build_ground_zones), ('recreation', build_recreation), ('routes', build_routes),
        ('people', build_people), ('upper', decorate_upper_walls),
    ):
        before = set(bpy.context.scene.objects) if on_build else None
        builder(office)
        if on_build:
            on_build(group, set(bpy.context.scene.objects) - before)
    scene = configure_scene(quick)
    bpy.context.view_layer.update()
    return scene, office


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    quick = '--quick' in args
    SCRATCH.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault('OPTIX_CACHE_PATH', str(SCRATCH))
    scene, office = assemble(quick)
    if '--verify-still' in args:
        render(scene, quick, destination=Path(args[args.index('--verify-still') + 1]), only='still')
        return
    triangles = sum(ao.tris(obj) for obj in scene.objects if not obj.hide_render)
    print(f'[office] {triangles:,} scene tris, {len(office.desks)} desks, {len(office.lounge)} lounge spots, '
          f'{len(office.layout["waypoints"])} waypoints', flush=True)
    folder = SCRATCH if quick else ASSETS / 'office'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'layout.json').write_text(json.dumps(office.layout, ensure_ascii=False, indent=2) + '\n',
                                        encoding='utf-8')
    render(scene, quick)


if __name__ == '__main__':
    ao.run(main)
