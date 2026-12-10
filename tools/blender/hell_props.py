"""Build Hell props in metres. Blender -Y is the front (+Z in glTF)."""

import os
import sys
from math import cos, pi, sin, sqrt, tau

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao
import hell_palette

BATCH = 'hell/props'
IRON = 'H_iron_rust'
COPPER = 'H_copper'
STONE = 'H_basalt'
DARK = 'H_basalt_dark'
GLASS = 'H_obsidian'
GOLD = 'H_gold_trim'
BONE = 'H_bone'
LAVA = 'LAVA_flow'
EMBER = 'EMBER_glow'
RUNE = 'RUNE_circle'
HOOK_X = .18
HOOK_Y = -1.8
HOOK_HEIGHT = 4.62
CAGE_EYE_HEIGHT = 2.67


def special_material(name):
    material = bpy.data.materials.get(name)
    if material:
        return material
    emission = {LAVA: '#FF5A1F', EMBER: '#FF3B1F', RUNE: '#FF7A3A'}.get(name)
    assert emission or name.startswith('SIGN_'), name
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = False
    bsdf = material.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*ao.hex_rgb(emission or '#1B0B0A'), 1)
    bsdf.inputs['Roughness'].default_value = .78
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*ao.hex_rgb(emission), 1)
        bsdf.inputs['Emission Strength'].default_value = 1.6 if name == RUNE else .8
    return material


def mesh(name, points, faces, material, uv=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    data.materials.append(ao.mat(material) if material in ao.PALETTE else special_material(material))
    if uv is None:
        ao.world_uv(obj)
    else:
        layer = data.uv_layers.new()
        for loop in data.loops:
            layer.data[loop.index].uv = uv[loop.vertex_index]
    return obj


def outline(radius, z, sides, phase=0, offsets=None, center=(0, 0)):
    return [
        (center[0] + r * cos(a), center[1] + r * sin(a), z)
        for i in range(sides)
        for a, r in [(phase + i * tau / sides, radius * (offsets[i] if offsets else 1))]
    ]


def loft(name, rings, material, caps=True, loop=False):
    sides = len(rings[0])
    faces = []
    for row in range(len(rings) if loop else len(rings) - 1):
        lower, upper = row * sides, ((row + 1) % len(rings)) * sides
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((lower + i, lower + j, upper + j, upper + i))
    if caps:
        faces.extend((tuple(reversed(range(sides))), tuple(range(len(rings) * sides - sides, len(rings) * sides))))
    return mesh(name, [point for ring in rings for point in ring], faces, material)


def profile(name, sections, material, sides, center=(0, 0), phase=0, caps=True):
    rings = [outline(r, z, sides, phase, center=center) for z, r in sections]
    return loft(name, rings, material, caps)


def box(name, size, loc, material, bevel=.008):
    return ao.box(name, size, loc, material, bevel=bevel, segments=1)


def strut(name, start, end, width, material, sides=4, end_width=None):
    start, end = Vector(start), Vector(end)
    delta = end - start
    if sides == 4 and end_width is None:
        obj = box(name, (width, width, delta.length), (start + end) / 2, material, bevel=0)
    else:
        end_width = width if end_width is None else end_width
        obj = profile(name, [(0, width / 2), (delta.length, end_width / 2)], material, sides)
        obj.location = start
    obj.rotation_euler = delta.to_track_quat('Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def point(name, base, tip, radius, material, sides=4):
    base, tip = Vector(base), Vector(tip)
    direction = tip - base
    rotation = direction.to_track_quat('Z', 'Y')
    verts = [base + rotation @ Vector(v) for v in outline(radius, 0, sides)] + [tip]
    faces = [(i, (i + 1) % sides, sides) for i in range(sides)]
    faces.append(tuple(reversed(range(sides))))
    return mesh(name, verts, faces, material)


def join_at(parts, name, pivot=(0, 0, 0)):
    # ao.join recentres the footprint. Recover the authored positions before applying a runtime pivot.
    bpy.context.view_layer.update()
    anchor = parts[0].matrix_world @ parts[0].data.vertices[0].co
    obj = ao.join(parts, name)
    pivot = Vector(pivot)
    obj.data.transform(Matrix.Translation(anchor - obj.data.vertices[0].co - pivot))
    obj.location = pivot
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def sign(name, width, height, y, bottom):
    x = width / 2
    points = [(-x, y, bottom), (x, y, bottom), (x, y, bottom + height), (-x, y, bottom + height)]
    return mesh(name, points, [(0, 1, 2, 3)], name, [(0, 0), (1, 0), (1, 1), (0, 1)])


def flame(parent, index, position):
    marker = bpy.data.objects.new(f'FLAME_{index}', None)
    bpy.context.scene.collection.objects.link(marker)
    marker.parent = parent
    marker.location = position


def eye(name, center, rx, rz, thickness, material, sides=8):
    return hook_curve(name, center, rx, rz, thickness, material, sides, 0, tau, closed=True)


def hook_curve(name, center, rx, rz, thickness, material, sides, start, sweep, closed=False):
    rings = []
    for i in range(sides if closed else sides + 1):
        a = start + sweep * i / sides
        rings.append([
            (center[0] + (rx + thickness * cos(b)) * cos(a),
             center[1] + thickness * sin(b),
             center[2] + (rz + thickness * cos(b)) * sin(a))
            for b in (0, tau / 3, 2 * tau / 3)
        ])
    return loft(name, rings, material, caps=not closed, loop=closed)


def cage_hanging():
    angles = [-pi / 2 - pi / 4 + i * tau / 12 for i in range(12)]
    xy = [(cos(a) * .62, sin(a) * .62) for a in angles]
    fixed = [
        profile('floor', [(-.06, .59), (.018, .656), (.05, .63)], IRON, 12, phase=angles[0]),
        profile('roof', [(2.02, .66), (2.067, .70), (2.59, .062)], IRON, 12, phase=angles[0]),
        eye('hanging_eye', (0, 0, CAGE_EYE_HEIGHT), .093, .095, .025, IRON),
    ]
    moving = []
    for i, (x, y) in enumerate(xy):
        parts = moving if i in (0, 1, 2) else fixed
        parts.append(strut('bar', (x, y, .042), (x, y, 2.034), .048, IRON))
    for z in (.30, 1.78):
        x, y = xy[0]
        fixed.append(strut('hinge_pin', (x, y, z - .047), (x, y, z + .047), .112, IRON, sides=3))
    for i in range(8):
        a = i * tau / 8
        x, y = .57 * cos(a), .57 * sin(a)
        fixed.append(point('floor_spike', (x, y, -.04), (x * 1.13, y * 1.13, -.235), .056, IRON))

    for indices, parts in ((range(4), moving), ([*range(3, 12), 0], fixed)):
        rings = [
            [(cos(angles[i]) * r, sin(angles[i]) * r, z)
             for r, z in ((.589, .96), (.589, 1.035), (.654, 1.035), (.654, .96))]
            for i in indices
        ]
        parts.append(loft('mid_rail', rings, IRON))

    body = join_at(fixed, 'cage_hanging')
    door = join_at(moving, 'door', (*xy[0], .05))
    door.parent = body
    plaque = sign('SIGN_ratelimit', .95, .26, -.655, 1.49)
    plaque.parent = door
    plaque.location = -door.location
    return body


def gallows_post():
    radii = [1, .91, 1.05, .94, 1.03, .96]
    shaft = [outline(r, z, 6, phase, radii, center) for z, r, phase, center in (
        (.18, .35, .37, (0, 0)), (.73, .29, .34, (-.02, .01)),
        (2.34, .275, .42, (.02, -.01)), (4.50, .26, .32, (-.025, .02)),
        (4.94, .29, .42, (0, 0)), (5, .23, .42, (0, 0)),
    )]
    parts = [
        profile('plinth', [(0, .53), (.075, .57), (.25, .45), (.33, .39)], DARK, 7),
        loft('basalt_post', shaft, STONE),
        point('post_finial', (0, 0, 4.97), (-.045, .05, 5.48), .21, GLASS, 5),
        strut('iron_arm', (0, .19, 4.77), (HOOK_X, HOOK_Y, 4.77), .154, IRON),
        strut('arm_brace', (0, -.15, 3.87), (HOOK_X * .62, -1.22, 4.74), .111, IRON),
        box('arm_socket', (.47, .30, .33), (0, -.14, 4.76), IRON),
        box('hook_collar', (.19, .19, .20), (HOOK_X, HOOK_Y, 4.72), IRON),
        hook_curve('hook', (HOOK_X + .015, HOOK_Y, HOOK_HEIGHT), .097, .115, .031, IRON, 6, pi * .86, pi * 1.16),
    ]
    return join_at(parts, 'gallows_post')


def torch_cup(y, lip):
    return [
        profile('iron_cup', [(lip - .215, .062), (lip - .034, .135), (lip, .152),
                             (lip, .125), (lip - .071, .096)], IRON, 6, (0, y)),
        mesh('ember_bed', outline(.096, lip - .065, 6, center=(0, y)), [tuple(range(6))], EMBER),
    ]


def torch_wall():
    y, lip = -.36, .37
    parts = torch_cup(y, lip)
    parts += [
        box('wall_plate', (.15, .055, .27), (0, .006, .135), IRON),
        strut('bracket', (0, -.02, .084), (0, y, .163), .067, IRON),
    ]
    body = join_at(parts, 'torch_wall')
    flame(body, 0, (0, y, lip))
    return body


def torch_stand():
    parts = torch_cup(0, 1.6)
    parts += [
        profile('iron_foot', [(0, .275), (.043, .294), (.16, .095)], IRON, 5),
        profile('shaft', [(.1, .071), (1.39, .042)], IRON, 4),
        profile('collar', [(1.16, .057), (1.23, .079), (1.29, .052)], IRON, 4),
    ]
    body = join_at(parts, 'torch_stand')
    flame(body, 0, (0, 0, 1.6))
    return body


def ico(name, location, radii, material):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = radii
    obj.data.materials.append(ao.mat(material) if material in ao.PALETTE else special_material(material))
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def cauldron_copper():
    bowl_base = .44
    sections = [
        (0, .52), (.11, .82), (.33, 1.19), (.63, 1.46), (.90, 1.545),
        (.955, 1.60), (1, 1.60), (1.032, 1.549), (1.01, 1.477),
        (.90, 1.454), (.62, 1.384), (.13, .69),
    ]
    parts = [profile('rolled_bowl', [(bowl_base + z, r) for z, r in sections], COPPER, 16)]
    for a in (pi / 2, pi / 2 + tau / 3, pi / 2 + 2 * tau / 3):
        x, y = cos(a), sin(a)
        parts += [
            strut('splayed_leg', (1.08 * x, 1.08 * y, .04), (.64 * x, .64 * y, .57), .17, IRON),
            box('iron_foot', (.25, .22, .10), (1.08 * x, 1.08 * y, .05), IRON, bevel=0),
        ]
    for i in range(7):
        a = i * tau / 7
        parts.append(ico('hearth_stone', (.72 * cos(a), .72 * sin(a), .095),
                         (.20, .16, .115), DARK if i % 2 else STONE))
    for a in (-.32, .45, 1.65):
        x, y = .55 * cos(a), .55 * sin(a)
        parts.append(strut('charred_log', (-x, -y, .11), (x, y, .21), .19, IRON, sides=5))
    parts.append(profile('ember_bed', [(.04, .38), (.115, .46)], EMBER, 8))

    liquid_z = bowl_base + .85
    liquid = mesh('boiling_surface', outline(1.452, liquid_z, 16), [tuple(range(16))], LAVA)
    bubbles = [
        ico('lava_bubble', (x, y, liquid_z), (r, r, r * .68), LAVA)
        for x, y, r in ((-.79, -.42, .12), (-.28, .41, .18), (.52, .73, .107),
                        (.91, -.08, .155), (.34, -.69, .08), (-.08, -.36, .072))
    ]
    body = join_at(parts, 'cauldron_copper')
    join_at([liquid, *bubbles], 'lava').parent = body
    for i, (x, y) in enumerate(((-.39, -.31), (.37, -.32), (-.31, .30), (.29, .35))):
        flame(body, i, (x, y, .19))
    return body


def cauldron_rock():
    offsets = [1, 1.05, .86, 1.01, .91, 1.08, .90]
    rings = [outline(r, z, 7, phase, offsets, center) for z, r, phase, center in (
        (0, .34, .2, (0, 0)), (.092, .435, .23, (-.03, .025)),
        (.385, .404, .16, (.015, -.015)), (.48, .315, .18, (.015, -.015)),
    )]
    obj = loft('cauldron_rock', rings, STONE)
    obj.data.materials.append(ao.mat(DARK))
    for index in (1, 3, 7, 9, 15, 17):
        obj.data.polygons[index].material_index = 1
    return obj


def altar_summon():
    edges = [1, .97, 1.01, .98, 1, .91, .98, 1, 1.01, .96, 1, .92, .98, 1.02, .96, 1, .94, 1]
    rings = [outline(r, z, len(edges), .11, edges) for z, r in (
        (0, 1.36), (.043, 1.48), (.139, 1.49), (.2, 1.414),
    )]
    body = loft('altar_summon', rings, STONE)
    body.data.materials.append(ao.mat(DARK))
    for index in (1, 5, 11, 17, 23, 31, 39, 47):
        body.data.polygons[index].material_index = 1

    z = .205
    parts = []
    for r in (1.04, 1.21):
        outer = outline(r, z, 32)
        inner = outline(r - .024, z, 32)
        faces = [(i, (i + 1) % 32, (i + 1) % 32 + 32, i + 32) for i in range(32)]
        parts.append(mesh('circle', outer + inner, faces, RUNE))

    def stroke(start, end, width=.021):
        a, b = Vector(start), Vector(end)
        n = (b - a).orthogonal().normalized() * width / 2
        points = [(*(a + n), z), (*(a - n), z), (*(b - n), z), (*(b + n), z)]
        if (b - a).cross(n) < 0:
            points.reverse()
        return mesh('rune_stroke', points, [(0, 1, 2, 3)], RUNE)

    star = outline(.98, z, 5, -pi / 2)
    for i in range(5):
        parts.append(stroke(star[i][:2], star[(i + 2) % 5][:2], .027))
    for i in range(10):
        a = i * tau / 10 + .15
        radial = Vector((cos(a), sin(a)))
        tangent = Vector((-sin(a), cos(a)))
        center = 1.115 * radial
        tip = center + .04 * radial
        parts.extend(stroke(tip, center - .035 * radial + offset * tangent) for offset in (-.037, .037))
        if i % 2 == 0:
            parts.append(stroke(center - .042 * tangent, center + .042 * tangent, .013))
    join_at(parts, 'rune').parent = body
    return body


def banner(size, width, height):
    hem = [0, .10, .035, .16, .075, .19, .065, .113, 0, .15, .055, .11, .015]
    points, uv = [], []
    for row in range(3):
        for i, tear in enumerate(hem):
            u = i / (len(hem) - 1)
            x = (u - .5) * width
            z = (tear, .55 * height + .015 * sin(u * 8), height)[row]
            y = (.033 * sin(u * 13) + .014 * cos(u * 22)) * (1, .54, .13)[row]
            points.append((x, y, z))
            uv.append((u, row / 2))
    n = len(hem)
    faces = [(i, i + 1, i + 1 + n, i + n) for i in range(2 * n) if i % n != n - 1]
    return mesh(f'banner_torn_{size}', points, faces, f'SIGN_banner_{size}', uv)


def board(kind):
    outer = [(-.86, .0), (.86, .0), (.90, .04), (.90, 1.155),
             (.855, 1.2), (-.855, 1.2), (-.90, 1.155), (-.90, .04)]
    rings = []
    for y, scale in ((.048, .98), (-.016, 1), (-.058, .984), (-.059, .902), (-.031, .861)):
        rings.append([(x * scale, y, (z - .6) * scale + .6) for x, z in outer])
    body = loft(f'board_{kind}', rings, GLASS)
    sign(f'SIGN_{kind}', 1.54, 1.026, -.035, .087).parent = body
    return body


def symbol_trident():
    parts = [
        profile('staff', [(0, .035), (.075, .063), (.18, .039), (.72, .039)], GOLD, 5),
        strut('crossbar', (-.325, 0, .73), (.325, 0, .73), .079, GOLD),
        ico('boss', (0, -.015, .74), (.115, .07, .115), GOLD),
        strut('middle_tine', (0, 0, .74), (0, 0, 1.155), .077, GOLD),
        point('middle_tip', (0, 0, 1.145), (0, 0, 1.43), .103, GOLD),
    ]
    for side in (-1, 1):
        parts += [
            strut('outer_tine', (.29 * side, 0, .73), (.34 * side, 0, 1.035), .077, GOLD),
            point('outer_tip', (.34 * side, 0, 1.025), (.38 * side, 0, 1.26), .084, GOLD),
        ]
    return join_at(parts, 'symbol_trident')


def skull_pile():
    parts = []
    for x, y, z, turn, size in [
        (-.24, -.20, 0, .38, 1), (.22, -.18, 0, .68, 1.04),
        (-.24, .19, 0, -.56, .93), (.21, .20, 0, 1.38, .98),
        (0, .055, .335, .48, 1.08),
    ]:
        cranium = [outline(r, height, 6, -2 * pi / 3, center=(0, shift)) for height, r, shift in (
            (0, .128, -.034), (.218, .234, 0), (.378, .154, .018),
        )]
        sockets, faces = [], []
        for side in (-1, 1):
            eye_x = side * .065
            i = len(sockets)
            sockets += [(eye_x - .047, -.208, .225), (eye_x + .047, -.208, .225),
                        (eye_x + .034, -.185, .264), (eye_x - .032, -.185, .272)]
            faces.append((i, i + 1, i + 2, i + 3))
        i = len(sockets)
        sockets += [(-.023, -.193, .169), (.023, -.193, .169), (0, -.206, .198)]
        faces.append((i, i + 1, i + 2))
        i = len(sockets)
        sockets += [(-.055, -.164, .077), (.055, -.164, .077),
                    (.062, -.168, .090), (-.062, -.168, .090)]
        faces.append((i, i + 1, i + 2, i + 3))
        for piece in (loft('skull', cranium, BONE), mesh('eye_sockets', sockets, faces, DARK)):
            piece.scale = (size, size, size)
            piece.rotation_euler.z = turn
            piece.location = (x, y, z)
            bpy.context.view_layer.update()
            ao.world_uv(piece)
            parts.append(piece)
    return join_at(parts, 'skull_pile')


def spike_rock():
    parts = [profile('rubble_foot', [(0, .45), (.07, .57), (.25, .41), (.32, .25)], STONE, 7)]
    for x, y, r, height, dx, dy in (
        (-.11, .15, .205, 1.15, -.12, .07), (.24, .065, .174, .86, .14, .085),
        (-.26, -.16, .165, .69, -.14, -.09), (.11, -.27, .149, .53, .065, -.16),
        (.19, .28, .13, .63, .075, .07),
    ):
        collar = outline(r, .14, 5, .25, center=(x, y))
        shoulder = outline(r * .72, height * .59, 5, .25, center=(x + dx * .4, y + dy * .4))
        faces = [(i, (i + 1) % 5, (i + 1) % 5 + 5, i + 5) for i in range(5)]
        faces += [(i + 5, (i + 1) % 5 + 5, 10) for i in range(5)]
        faces.append((4, 3, 2, 1, 0))
        parts.append(mesh('fractured_shard', collar + shoulder + [(x + dx, y + dy, height)], faces, GLASS))
    return join_at(parts, 'spike_rock')


def scale_judgement():
    pivot = (0, 0, 1.19)
    parts = [
        profile('stone_plinth', [(0, .315), (.045, .347), (.16, .32), (.2, .279)], STONE, 7),
        profile('scale_column', [(.2, .155), (.235, .155), (.28, .09), (.99, .051), (1.23, .083)], COPPER, 5),
        point('finial', (0, 0, 1.22), (0, 0, 1.4), .093, COPPER, 5),
    ]
    moving = [strut('balance_beam', (-.76, 0, 1.16), (.76, 0, 1.16), .062, COPPER),
              ico('axle_cap', (0, -.036, 1.19), (.105, .065, .10), COPPER)]
    for x in (-.7, .7):
        moving.append(profile('balance_pan', [(.424, .108), (.46, .196), (.5, .227),
                                             (.504, .199), (.470, .134)], COPPER, 6, (x, 0)))
        for tip in outline(.191, .498, 3, -pi / 2, center=(x, 0)):
            moving.append(strut('pan_suspension', (x, 0, 1.152), tip, .022, COPPER, sides=3))
    body = join_at(parts, 'scale_judgement')
    join_at(moving, 'beam', pivot).parent = body
    return body


ASSETS = {
    'cage_hanging': (cage_hanging, 500),
    'gallows_post': (gallows_post, 500),
    'torch_wall': (torch_wall, 120),
    'torch_stand': (torch_stand, 120),
    'cauldron_copper': (cauldron_copper, 900),
    'cauldron_rock': (cauldron_rock, 900),
    'altar_summon': (altar_summon, 400),
    'banner_torn_s': (lambda: banner('s', 1.6, 1.3), 60),
    'banner_torn_m': (lambda: banner('m', 3, 1.2), 60),
    'banner_torn_l': (lambda: banner('l', 5.4, 1.2), 60),
    'board_backlog': (lambda: board('backlog'), 150),
    'board_deadline': (lambda: board('deadline'), 150),
    'symbol_trident': (symbol_trident, 200),
    'skull_pile': (skull_pile, 200),
    'spike_rock': (spike_rock, 200),
    'scale_judgement': (scale_judgement, 300),
}


def render(name, res=(1280, 880)):
    bpy.context.view_layer.update()
    right = Vector((1, 1, 0)).normalized()
    up = Vector((-1, 1, 2)).normalized()
    points = [obj.matrix_world @ v.co for obj in bpy.context.scene.objects
              if obj.type == 'MESH' for v in obj.data.vertices]
    xmin, xmax = min(p.dot(right) for p in points), max(p.dot(right) for p in points)
    ymin, ymax = min(p.dot(up) for p in points), max(p.dot(up) for p in points)
    target = right * ((xmin + xmax) / 2) + up * ((ymin + ymax) / 2)
    scale = max(xmax - xmin, (ymax - ymin) * res[0] / res[1]) * 1.20
    ao.preview('hell-C', name, target=target, ortho_scale=scale, res=res)


def previews():
    ao.reset_scene()
    grid = [
        [('gallows_post', -6.4), ('banner_torn_l', -2.05), ('cage_hanging', 2.65), ('torch_stand', 5.9)],
        [('banner_torn_m', -6.3), ('banner_torn_s', -2.8), ('board_backlog', .10),
         ('board_deadline', 3), ('symbol_trident', 6)],
        [('scale_judgement', -6.3), ('cauldron_copper', -2.7), ('altar_summon', 1.85), ('spike_rock', 5.7)],
        [('torch_wall', -5), ('skull_pile', -.6), ('cauldron_rock', 4)],
    ]
    for row, entries in enumerate(grid):
        depth = (-8.2, -2.25, 2.55, 6.1)[row]
        for name, across in entries:
            x, y = (across + depth) / sqrt(2), (across - depth) / sqrt(2)
            obj = ASSETS[name][0]()
            z = .235 if name == 'cage_hanging' else 0
            obj.location = (x, y, z)
    render('all', res=(1600, 1200))

    ao.reset_scene()
    gallows_post()
    cage_hanging().location = (HOOK_X, HOOK_Y, .76)
    bottom = .76 + CAGE_EYE_HEIGHT
    for i in range(8):
        link = eye('preview_chain', (0, 0, 0), .053, .092, .017, IRON, sides=6)
        link.rotation_euler.z = i % 2 * pi / 2
        link.location = (HOOK_X, HOOK_Y, bottom + .16 * i)
    render('cage')

    ao.reset_scene()
    cauldron_copper()
    for i, (across, depth) in enumerate(((-2.01, -.99), (2.01, -.99), (-1.48, 1.72), (1.48, 1.72))):
        rock = cauldron_rock()
        rock.location = ((across + depth) / sqrt(2), (across - depth) / sqrt(2), 0)
        rock.rotation_euler.z = i * tau / 4 + .29
    render('cauldron')

    ao.reset_scene()
    altar_summon()
    render('altar')


def main():
    hell_palette.register()
    entries = []
    for name, (build, budget) in ASSETS.items():
        ao.reset_scene()
        root = build()
        bpy.context.view_layer.update()
        assert root.name == name
        all_objects = [root, *root.children_recursive]
        count = ao.stats(all_objects)['tris']
        assert 0 < count <= budget, f'{name}: {count} tris exceeds budget of {budget}'
        entries.append(ao.export_glb([root], f'{BATCH}/{name}.glb'))
    ao.write_manifest(BATCH, entries)
    previews()


if __name__ == '__main__':
    ao.run(main)
