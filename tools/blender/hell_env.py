"""Hell architecture kit. One metre per unit, front is -Y in Blender."""

import json
import math
from pathlib import Path
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bmesh
import bpy
from mathutils import Matrix, Vector

import ao_common as ao
import hell_palette


BATCH = 'hell/env'
BASALT = 'H_basalt'
DARK = 'H_basalt_dark'
OBSIDIAN = 'H_obsidian'
CRACKED = 'H_cracked_stone'
IRON = 'H_iron_rust'
GOLD = 'H_gold_trim'
LAVA = 'LAVA_flow'
EMBER = 'EMBER_glow'


def emissive(name, rgb, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = (*ao.hex_rgb(rgb), 1)
    shader.inputs['Emission Color'].default_value = (*ao.hex_rgb(rgb), 1)
    shader.inputs['Emission Strength'].default_value = strength
    return mat


def mesh(name, vertices, faces, materials, slots=(), closed=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    for name_ in materials:
        data.materials.append(bpy.data.materials.get(name_) or ao.mat(name_))
    for face, index in zip(data.polygons, slots):
        face.material_index = index
    if closed:
        bm = bmesh.new()
        bm.from_mesh(data)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.000001)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(data)
        bm.free()
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    ao.world_uv(obj)
    return obj


def loft(name, rings, materials, bands=None, cap=0, start_cap=0):
    n = len(rings[0])
    bands = bands or [0] * (len(rings) - 1)
    last = (len(rings) - 1) * n
    faces = [tuple(reversed(range(n)))]
    slots = [start_cap]
    for level, material in enumerate(bands):
        for j in range(n):
            a, b = level * n + j, level * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
            slots.append(material)
    faces.append(tuple(range(last, last + n)))
    return mesh(name, [v for ring in rings for v in ring], faces, materials, slots + [cap])


def assemble(name, parts):
    # Preserve authored grid, socket and walking-surface coordinates through the shared join.
    bpy.context.view_layer.update()
    points = [o.matrix_world @ v.co for o in parts for v in o.data.vertices]
    shift = Vector(((min(p.x for p in points) + max(p.x for p in points)) / 2,
                    (min(p.y for p in points) + max(p.y for p in points)) / 2,
                    min(p.z for p in points)))
    obj = ao.join(parts, name)
    obj.data.transform(Matrix.Translation(shift))
    return obj


def box(name, size, loc, material, bevel=.008):
    obj = ao.box(name, size, loc, material, bevel, segments=1)
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def rod(name, a, b, radius, material, sides=6):
    a, b = Vector(a), Vector(b)
    obj = ao.cylinder(name, radius, (b - a).length, (a + b) / 2, material, sides)
    obj.rotation_euler = (b - a).to_track_quat('Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def radial(name, axis, rings, material, sides=5, angle=0):
    axis = Vector(axis).normalized()
    orient = axis.to_track_quat('Z', 'Y')
    angles = [angle + math.tau * i / sides for i in range(sides)]
    points = [[tuple(Vector(center) + orient @ Vector((radius * math.cos(a), radius * math.sin(a), 0)))
               for a in angles] for center, radius in rings]
    if rings[-1][1] == 0:
        # Merge the coincident last ring to make a closed tip without a zero-area cap.
        points[-1] = [tuple(rings[-1][0])] * sides
    return loft(name, points, [material])


def rect_ring(w, d, cut, z, y=0):
    x, lo, hi = w / 2, y - d / 2, y + d / 2
    return [(-x + cut, lo, z), (x - cut, lo, z), (x, lo + cut, z), (x, hi - cut, z),
            (x - cut, hi, z), (-x + cut, hi, z), (-x, hi - cut, z), (-x, lo + cut, z)]


def floor(name, variant):
    rng = random.Random(910 + variant)
    rim = []
    for turn in range(4):
        angle = turn * math.pi / 2
        c, s = round(math.cos(angle)), round(math.sin(angle))
        outline = [(-.48 + rng.uniform(.03, .10), -.48),
                   (rng.uniform(-.22, .22), -.48), (.48 - rng.uniform(.03, .10), -.48)]
        rim.extend((x * c - y * s, x * s + y * c) for x, y in outline)
    tilt_x, tilt_y, lift = [(-.018, .011, .002), (.022, .008, -.005),
                            (-.009, -.021, .006), (.012, -.018, -.002)][variant]
    bottom = [(x * .993, y * .993, -.30) for x, y in rim]
    bevel, surface = [], []
    for x, y in rim:
        inset = rng.uniform(.010, .034)
        height = x * tilt_x + y * tilt_y + lift
        bevel.append((x, y, height - rng.uniform(.023, .066)))
        sx, sy = x * (1 - inset), y * (1 - inset)
        surface.append((sx, sy, sx * tilt_x + sy * tilt_y + lift))
    obj = loft(name, [bottom, bevel, surface], [BASALT, CRACKED, DARK], [2, 0], cap=1)
    uv = obj.data.uv_layers.active.data
    angle = variant * math.pi / 2
    for face in obj.data.polygons:
        if face.material_index == 1:
            for index in face.loop_indices:
                u, v = uv[index].uv
                uv[index].uv = (u * math.cos(angle) - v * math.sin(angle) + variant * .223,
                                u * math.sin(angle) + v * math.cos(angle) + variant * .317)
    return [obj]


def edge(name, corner):
    # +Y faces the tiles. The corner shares the straight piece's end profiles at both sockets.
    def point(t, y, z):
        if not corner:
            return (t - .5, y, z)
        if t <= .5:
            return (-.55 + 2 * t * (.55 - y), y, z)
        return (-y, y + (2 * t - 1) * (.55 - y), z)

    stops = (0, .23, .5, .74, 1)
    parts = []
    for side, title in [(1, 'Inner bank'), (-1, 'Outer bank')]:
        tops = [-.024, -.009, -.075, -.052, -.024] if side > 0 else [-.14, -.085, -.11, -.073, -.14]
        rings = []
        for i, (t, top) in enumerate(zip(stops, tops)):
            inner = (.397, .365, .391, .372, .397)[i]
            profile = [(.32, -.57), (.55, -.65), (.55, top - .12),
                       (.523, top - .022), (.493, top), (inner, top - .045), (.389, -.39)]
            rings.append([point(t, side * y, z) for y, z in profile])
        parts.append(loft(title, rings, [BASALT]))
    base = [[point(t, y, z) for y, z in [(-.55, -1.10), (.55, -1.10), (.55, -.49), (-.55, -.49)]]
            for t in (0, .5, 1)]
    parts.append(loft('Cutaway bedrock', base, [DARK]))
    rock = assemble(name, parts)
    stops = (0, .5, 1) if corner else (0, 1)
    vertices = [point(t, y, -.35) for t in stops for y in (-.4, .4)]
    faces = [(i, i + 2, i + 3, i + 1) for i in range(0, len(vertices) - 2, 2)]
    lava = mesh(f'{name}_surface', vertices, faces, [LAVA], closed=False)
    lava.parent = rock
    return [rock, lava]


def wall(name, variant):
    rng = random.Random(170 + variant)
    crest = [4.97, 5.00 + rng.uniform(-.04, .11), 5.01 + rng.uniform(-.05, .13), 4.97]
    xs = (-.5, -.22, .20, .5)
    profile = [(-.5, 0), (.5, 0)] + list(zip(reversed(xs), reversed(crest)))
    parts = [loft('Continuous wall core', [[(x, y, z) for x, z in profile] for y in (-.218, .218)], [DARK])]
    for row in range(10):
        bottom = row * .497 + .007
        cuts = (-.5, .5) if row % 2 == 0 else (-.5, rng.uniform(-.1, .1), .5)
        for left, right in zip(cuts, cuts[1:]):
            field = (-.303 if row % 3 else -.287) + rng.uniform(.003, .016)
            low_left, low_right = bottom + rng.uniform(0, .018), bottom + rng.uniform(0, .018)
            height = .482 if row < 9 else .461
            back = [(left + .005, -.211, low_left), (right - .005, -.211, low_right),
                    (right - .005, -.211, low_right + height), (left + .005, -.211, low_left + height)]
            rim = [(x + (.038 if i in (0, 3) else -.035), field + rng.uniform(0, .015),
                    z + (.044 if i < 2 else -.048)) for i, (x, _, z) in enumerate(back)]
            parts.append(loft('Oblique masonry', [back, rim], [BASALT if rng.random() < .72 else DARK]))
    parts.append(loft('Broken coping', [rect_ring(.985, .59, .045, 4.89),
                                        [(x, y, 5.01 + rng.uniform(-.04, .075))
                                         for x, y, _ in rect_ring(.975, .546, .052, 0)]], [BASALT]))
    for i, x in enumerate((-.28, .04, .31)):
        height = 5.5 if i == variant else rng.uniform(5.17, 5.36)
        parts.append(radial('Obsidian tooth', (0, 0, 1), [((x, .018, 4.96), .114),
                           ((x + rng.uniform(-.064, .064), rng.uniform(-.07, .055), height), 0)], OBSIDIAN))
    return [assemble(name, parts)]


def banner_mount(name, width):
    parts = [rod('Hex iron crossbar', (-width / 2 + .13, -.105, .085),
                 (width / 2 - .13, -.105, .085), .039, IRON)]
    for s in (-1, 1):
        x = s * width * .34
        parts.append(loft('Hammered wall plate', [[(x + a, y, b + .085)
                         for a, b, _ in rect_ring(.11, .17, .018, 0)] for y in (.067, .103)], [IRON]))
        parts.append(rod('Bracket', (x, .077, .071), (x, -.111, .085), .034, IRON, 4))
        parts.append(radial('Gilded spear finial', (s, 0, 0), [((s * (width / 2 - .178), -.105, .085), .036),
                            ((s * (width / 2 - .115), -.105, .085), .067),
                            ((s * width / 2, -.105, .085), 0)], GOLD, 4))
    return [assemble(name, parts)]


def pillar(name, height):
    r = .31 if height < 1.5 else .41 if height < 3 else .47
    parts = [radial('Chiselled basalt plinth', (0, 0, 1), [((0, 0, 0), r * .91),
                    ((0, 0, .036), r), ((0, 0, .19), r * .86),
                    ((0, 0, .245), r * .70)], DARK, 6, math.pi / 6)]
    parts.append(radial('Obsidian crystal', (0, 0, 1), [((0, 0, .155), r * .67),
                        ((-.03, .01, height * .39), r * .57),
                        ((.028, .027, height * .81), r * .41), ((0, 0, height), 0)], OBSIDIAN))
    for s in [-1, 1]:
        parts.append(radial('Side shard', (0, 0, 1), [((s * r * .40, -.05, .16), r * .29),
                            ((s * r * .63, -.055, height * .35), 0)], OBSIDIAN, 4))
    obj = assemble(name, parts)
    if height != 1.2:
        return [obj]
    socket = bpy.data.objects.new('FLAME_0', None)
    bpy.context.scene.collection.objects.link(socket)
    socket.parent = obj
    socket.location.z = height
    return [obj, socket]


def chain_ring(name, z, turn):
    # Six elongated stations and a triangular wire section leave the hole open at 36 tris.
    vertices = []
    n, sides = 6, 3
    q = Matrix.Rotation(turn, 3, 'Z')
    for i in range(n):
        a = i * math.tau / n
        r, h = math.sin(a), math.cos(a)
        for j in range(sides):
            b = j * math.tau / sides
            delta = .014 * math.cos(b)
            vertices.append(tuple(q @ Vector(((.049 + delta) * r, .014 * math.sin(b),
                                               z + (.086 + delta) * h))))
    faces = []
    for i in range(n):
        for j in range(sides):
            k = (j + 1) % sides
            a, b = i * sides, (i + 1) % n * sides
            faces.append((a + j, a + k, b + k, b + j))
    return mesh(name, vertices, faces, [IRON])


def chain(name, count):
    if count == 1:
        return [chain_ring(name, 0, 0)]
    return [assemble(name, [chain_ring('Interlocked link', .10 + .8 * i / (count - 1), i * math.pi / 2)
                            for i in range(count)])]


def dais(name):
    parts = []
    for w, d, y, bottom, mat in [(4.2, 3, 0, 0, BASALT), (3.4, 2.2, .25, .29, DARK)]:
        z = bottom + (.3 if bottom == 0 else .31)
        rings = [rect_ring(w - .025, d - .02, .22, bottom, y), rect_ring(w, d, .23, bottom + .039, y),
                 rect_ring(w - .025, d - .025, .22, z - .048, y),
                 rect_ring(w - .025, d - .025, .22, z - .026, y),
                 rect_ring(w - .046, d - .046, .215, z, y)]
        parts.append(loft('Octagonal dais tier', rings, [mat, GOLD], [0, 0, 1, 0]))
    return [assemble(name, parts)]


def stairs(name):
    # The back of the third tread meets the upper tier at the same walking height.
    parts = []
    for i, front in enumerate((-.855, -.505, -.155)):
        z, back = (i + 1) * .2, .855 - .008 * i
        width, depth, y = 1.4 - .016 * i, back - front, (back + front) / 2
        bottom = max(0, z - .209)
        rings = [rect_ring(width - .016, depth - .012, .055, bottom, y),
                 rect_ring(width, depth, .059, z - .039, y),
                 rect_ring(width, depth, .059, z - .021, y),
                 rect_ring(width - .018, depth - .014, .054, z, y)]
        parts.append(loft('Stair tread', rings, [BASALT, GOLD], [0, 1, 0]))
    return [assemble(name, parts)]


def gate(name):
    parts = []
    spring = 2.46
    backing = [(r * math.cos(i * math.pi / 11), .065, spring + h * math.sin(i * math.pi / 11))
               for i in range(12) for r, h in ((.90, .951), (1.155, 1.135))]
    parts.append(mesh('Dark mortar behind arch stones', backing,
                      [(i, i + 1, i + 3, i + 2) for i in range(0, 22, 2)], [DARK], closed=False))
    # Alternating keystones have a raised, bevelled face and a deep reveal.
    for i in range(11):
        a, b = (i + .045) * math.pi / 11, (i + .955) * math.pi / 11
        outer = 1.19 + .011 * (i % 2)
        rise = 1.17 + .028 * (i % 3)
        rings = []
        for y, inset in [(.20, 0), (-.238 - .017 * (i % 3), 0), (-.287 - .017 * (i % 3), .027)]:
            ring = []
            for r, h, t in [(.89 + inset, .95 + inset, a + inset), (outer - inset, rise - inset, a + inset),
                            (outer - inset, rise - inset, b - inset), (.89 + inset, .95 + inset, b - inset)]:
                ring.append((r * math.cos(t), y, spring + h * math.sin(t)))
            rings.append(ring)
        parts.append(loft('Obsidian voussoir', rings, [OBSIDIAN if i % 3 else DARK]))

    for side in (-1, 1):
        for i in range(4):
            x = side * (1.044 + .013 * (i % 2))
            z = .614 * i
            parts.append(loft('Jamb block', [[(x + px, y, pz) for px, y, pz in ring] for ring in
                               [rect_ring(.291, .50, .03, z, -.033),
                                rect_ring(.306, .515, .045, z + .615, -.036)]], [OBSIDIAN]))
        parts.append(loft('Jamb foot', [[(x + side * 1.046, y, z) for x, y, z in rect_ring(.328, .586, .054, h, -.031)]
                                        for h in (0, .175)], [DARK]))
        for x, z, reach in [(1.10, .78, .14), (1.10, 1.72, .16), (.96, 2.96, .23), (.53, 3.46, .26)]:
            tip = (side * (x + .105), -.38, z + reach)
            parts.append(radial('Gate thorn', (side * .28, -.45, 1), [((side * x, -.19, z), .092), (tip, 0)], OBSIDIAN))
    parts.append(radial('Crown thorn', (0, -.19, 1), [((0, -.195, 3.55), .143), ((0, -.275, 4), 0)], OBSIDIAN))

    for side in (-1, 1):
        def mirrored(outline, y):
            return [(x * side, y, z) for x, z in outline]

        door = [(.020, .025), (.904, .025)] + [(.904 * math.cos(i * math.pi / 16),
                 spring + .969 * math.sin(i * math.pi / 16)) for i in range(8)] + [(.020, spring + .969)]
        parts.append(loft('Closed forged door leaf', [mirrored(door, .078), mirrored(door, -.132)], [IRON]))
        for x in (.075, .315, .57, .82):
            top = spring + .925 * math.sqrt(1 - (x / .904) ** 2) - .07
            parts.append(box('Forged gate rib', (.043, .055, top - .14), (side * x, -.15, (top + .14) / 2), IRON, 0))
        for z in (.33, 2.10):
            parts.append(loft('Iron hinge strap', [[(x + side * .458, y, h + z)
                             for x, h, _ in rect_ring(.79, .113, .034, 0)] for y in (-.139, -.192)], [IRON]))
            for x in (.12, .46, .80):
                parts.append(rod('Hinge rivet', (side * x, -.181, z), (side * x, -.211, z), .026, DARK, 4))

        slit_base = [(0, -.056), (.032, 0), (0, .057), (-.032, 0)]
        for x in (.29, .57):
            z = 1.46 + (.20 if x == .29 else -.05)
            diamond = [(x + dx, z + dz * 2.55) for dx, dz in slit_base]
            rim = [(x + dx * 1.42, z + dz * 2.93) for dx, dz in slit_base]
            parts.append(loft('Vent recess', [mirrored(rim, -.131), mirrored(rim, -.147)], [DARK]))
            parts.append(mesh('Ember vent', mirrored(diamond, -.149), [(0, 1, 2, 3) if side > 0 else (3, 2, 1, 0)],
                              [EMBER], closed=False))
        parts.append(radial('Lock stud', (0, -1, 0), [((side * .134, -.155, 1.16), .101),
                            ((side * .134, -.242, 1.16), .065), ((side * .134, -.265, 1.16), .025)], IRON, 5))
    parts.append(mesh('Ember behind meeting seam', [(-.027, -.105, .034), (.027, -.105, .034),
                      (.027, -.105, 3.385), (-.027, -.105, 3.385)], [(0, 1, 2, 3)], [EMBER], closed=False))
    parts.append(box('Sill', (2.36, .55, .055), (0, -.045, .0275), OBSIDIAN, .009))
    return [assemble(name, parts)]


def preview_materials():
    settings = json.loads((Path(ao.ASSETS) / 'hell/materials.json').read_text(encoding='utf-8'))
    for name in (BASALT, DARK, CRACKED, IRON, OBSIDIAN, GOLD):
        mat = ao.mat(name)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = nodes['Principled BSDF']
        uv = nodes.new('ShaderNodeTexCoord')
        repeat = nodes.new('ShaderNodeVectorMath')
        repeat.operation = 'SCALE'
        repeat.inputs['Scale'].default_value = 1 / settings[name]['tile']
        links.new(uv.outputs['UV'], repeat.inputs[0])
        for key, socket in [('albedo', 'Base Color'), ('rough', 'Roughness'), ('normal', 'Normal'),
                            ('emissive', 'Emission Color')]:
            file = settings[name]['maps'].get(key)
            if not file:
                continue
            tex = nodes.new('ShaderNodeTexImage')
            tex.image = bpy.data.images.load(str(Path(ao.ASSETS) / file), check_existing=True)
            links.new(repeat.outputs[0], tex.inputs['Vector'])
            output = tex.outputs['Color']
            if key != 'albedo':
                tex.image.colorspace_settings.name = 'Non-Color'
            if key == 'normal':
                normal = nodes.new('ShaderNodeNormalMap')
                normal.inputs['Strength'].default_value = .40
                links.new(output, normal.inputs['Color'])
                output = normal.outputs['Normal']
            links.new(output, shader.inputs[socket])
        if name == CRACKED:
            shader.inputs['Emission Strength'].default_value = 2.1

    mat = bpy.data.materials[LAVA]
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    geometry = nodes.new('ShaderNodeNewGeometry')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 3.6
    noise.inputs['Detail'].default_value = 3.0
    links.new(geometry.outputs['Position'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = .24
    ramp.color_ramp.elements[0].color = (*ao.hex_rgb('#501414'), 1)
    ramp.color_ramp.elements[1].position = .64
    ramp.color_ramp.elements[1].color = (*ao.hex_rgb('#FFAE30'), 1)
    ramp.color_ramp.elements.new(.44).color = (*ao.hex_rgb('#DF3015'), 1)
    links.new(noise.outputs['Fac'], ramp.inputs[0])
    shader = nodes['Principled BSDF']
    shader.inputs['Emission Strength'].default_value = 1.35
    for socket in ['Base Color', 'Emission Color']:
        links.new(ramp.outputs['Color'], shader.inputs[socket])


def place(kit, name, position, yaw=0, scale=1):
    xform = Matrix.Translation(position) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(scale, 4)
    copies = []
    for obj in kit[name]:
        if obj.type == 'MESH':
            instance = bpy.data.objects.new(name, obj.data)
            bpy.context.scene.collection.objects.link(instance)
            instance.matrix_world = xform @ obj.matrix_world
            copies.append(instance)
    return copies


def render(name, copies, target, width, resolution):
    backdrop = box('Studio ground', (65, 65, .04), (0, 0, .025), OBSIDIAN, 0)
    backdrop.data.materials[0] = studio_ground()
    lights = []
    for pos, color, power, radius in [((3, -6, 8), (1, .35, .16), 1150, 6),
                                      ((-5, 3, 7), (.54, .61, 1), 1400, 6)]:
        data = bpy.data.lights.new('Studio fill', 'AREA')
        data.energy, data.color, data.size = power, color, radius
        light = bpy.data.objects.new('Studio fill', data)
        bpy.context.scene.collection.objects.link(light)
        light.location = Vector(target) + Vector(pos)
        light.rotation_euler = (-Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
        lights.append(light)
    ao.preview('hell-A', name, target=target, ortho_scale=width, res=resolution)
    for obj in [*copies, backdrop, *lights]:
        bpy.data.objects.remove(obj, do_unlink=True)


def studio_ground():
    mat = bpy.data.materials.get('Studio matte')
    if mat is None:
        mat = emissive('Studio matte', '#1D171B', 0)
        mat.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .92
    return mat


def room(kit):
    rng = random.Random(83)
    lift = 1.16
    copies = []

    def add(name, x, y, yaw=0):
        copies.extend(place(kit, name, (x, y, lift), yaw))

    for x in range(6):
        for row in range(5):
            add('floor_basalt_1x1_' + rng.choice('abcd'), x + .5, -row - .5)
        add('wall_volcanic_1m_' + 'abc'[x % 3], x + .5, 0)
        add('floor_edge_lava', x + .5, -5.55)
    for row in range(5):
        add('wall_volcanic_1m_' + 'bca'[row % 3], 0, -row - .5, math.pi / 2)
        add('floor_edge_lava', 6.55, -row - .5, math.pi / 2)
    add('floor_edge_lava_corner', 6.55, -5.55)
    add('dais_2tier', 3, -1.84)
    add('stairs_dais', 3, -3.499)
    add('pillar_spike_s', 1.95, -3.60)
    add('pillar_spike_s', 4.05, -3.60)

    # The prototype's illuminated substrate fills the intentional tile joints in this assembly.
    copies.append(box('Room cut section', (6, 5, .82), (3, -2.5, lift - .69), DARK, 0))
    glow = emissive('Slab joint preview', '#9D2811', 1.6)
    slab_gap = box('Floor joint glow', (5.995, 4.995, .02), (3, -2.5, lift - .112), BASALT, 0)
    slab_gap.data.materials[0] = glow
    copies.append(slab_gap)
    render('room', copies, (3.38, -2.86, 3.00), 14.0, (1580, 1300))


def gallery(kit):
    rows = [
        [(f'floor_basalt_1x1_{v}', f'FLOOR BASALT / {v.upper()}', 2.15) for v in 'abcd'],
        [('floor_edge_lava', 'LAVA EDGE', 1.63), ('floor_edge_lava_corner', 'LAVA CORNER', 1.63),
         ('wall_banner_mount_s', 'BANNER MOUNT / S', 1.34), ('wall_banner_mount_l', 'BANNER MOUNT / L', .75)],
        [(f'wall_volcanic_1m_{v}', f'VOLCANIC WALL / {v.upper()}', .51) for v in 'abc']
        + [('hell_gate', 'HELL GATE', .60)],
        [(f'pillar_spike_{v}', f'SPIKE PILLAR / {v.upper()}', .85) for v in 'sml']
        + [('chain_1m', 'CHAIN / ONE METRE', 2.60)],
        [('chain_link', 'CHAIN LINK', 10.5), ('stairs_dais', 'DAIS STAIRS', 1.38), ('dais_2tier', 'TWO-TIER DAIS', .68)],
    ]
    direction = Vector((1, -1, 1)).normalized()
    rotation = (-direction).to_track_quat('-Z', 'Y')
    right, up = rotation @ Vector((1, 0, 0)), rotation @ Vector((0, 1, 0))
    ground_up = Vector((up.x, up.y, 0)) * 3
    copies = []
    for row, tiles in enumerate(rows):
        v = (2 - row) * 3.13
        for col, (name, label, scale) in enumerate(tiles):
            u = (col - (len(tiles) - 1) / 2) * 4.12
            points = [obj.matrix_world @ vertex.co for obj in kit[name] if obj.type == 'MESH'
                      for vertex in obj.data.vertices]
            x = [p.dot(right) * scale for p in points]
            y = [p.dot(up) * scale for p in points]
            anchor = (right * (u - (min(x) + max(x)) / 2)
                      + ground_up * (v - (min(y) + max(y)) / 2 - .096) + Vector((0, 0, .20)))
            min_z = min(p.z for p in points) * scale
            anchor += (Vector((0, 0, 1)) - ground_up * up.z) * max(0, -min_z)
            copies.extend(place(kit, name, anchor, scale=scale))

            font = bpy.data.curves.new(label, 'FONT')
            font.body, font.align_x, font.size = label, 'CENTER', .225
            font.materials.append(ao.mat('C_accent'))
            caption = bpy.data.objects.new(label, font)
            bpy.context.scene.collection.objects.link(caption)
            caption.location = right * u + up * (v - 1.40) + direction * 17
            caption.rotation_euler = rotation.to_euler()
            caption.visible_shadow = False
            copies.append(caption)
    render('all', copies, (0, 0, 0), 18.7, (1720, 1550))


def main():
    ao.reset_scene()
    hell_palette.register()
    emissive(LAVA, '#FF5A1F', 2.3)
    emissive(EMBER, '#FF3B1F', 3.0)
    recipes = [
        *[(f'floor_basalt_1x1_{v}', 120, floor, i) for i, v in enumerate('abcd')],
        ('floor_edge_lava', 200, edge, False), ('floor_edge_lava_corner', 200, edge, True),
        *[(f'wall_volcanic_1m_{v}', 260, wall, i) for i, v in enumerate('abc')],
        ('wall_banner_mount_s', 150, banner_mount, 1.6), ('wall_banner_mount_l', 150, banner_mount, 5.4),
        *[(f'pillar_spike_{v}', 180, pillar, h) for v, h in zip('sml', (1.2, 2.2, 3.4))],
        ('chain_link', 40, chain, 1), ('chain_1m', 400, chain, 8),
        ('dais_2tier', 400, dais), ('stairs_dais', 400, stairs), ('hell_gate', 1200, gate),
    ]
    kit, entries = {}, []
    for name, budget, build, *args in recipes:
        parts = build(name, *args)
        tris = sum(ao.tris(obj) for obj in parts)
        if tris > budget:
            raise ValueError(f'{name}: {tris} tris exceeds budget {budget}')
        entry = ao.export_glb(parts, f'{BATCH}/{name}.glb')
        entries.append({**entry, 'animations': []})
        kit[name] = parts
        for obj in parts:
            bpy.context.scene.collection.objects.unlink(obj)
    ao.write_manifest(BATCH, entries)

    preview_materials()
    room(kit)
    render('gate', place(kit, 'hell_gate', (0, 0, .08), math.radians(24)),
           (0, -.03, 1.98), 4.9, (1220, 1300))
    gallery(kit)


if __name__ == '__main__':
    ao.run(main)
