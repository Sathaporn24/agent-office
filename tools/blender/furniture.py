"""Build loose office furnishings in Blender metres, with asset fronts along -Y."""

import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao


BLACK = 'M_metal_black'
OAK = 'M_oak'
WALNUT = 'M_walnut'
TAN = 'M_leather_tan'
GREY = 'M_fabric_grey'
SAGE = 'M_fabric_sage'
RUBBER = 'M_rubber'
POT = 'M_pot'
WHITE = 'M_plastic_white'
ALUMINUM = 'M_aluminum'
PAPER = 'M_paper'


def box(name, size, loc, material=OAK, bevel=.006, segments=1, tilt=0):
    obj = ao.box(name, size, loc, material, bevel, segments)
    if tilt:
        obj.rotation_euler.x = tilt
        bpy.context.view_layer.update()
        ao.world_uv(obj)
    return obj


def strut(name, start, end, width, depth, material=BLACK):
    start, end = Vector(start), Vector(end)
    obj = box(name, (width, depth, (end - start).length), (start + end) / 2, material)
    obj.rotation_euler = (end - start).to_track_quat('Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def rod(name, start, end, radius, material=BLACK, verts=12):
    start, end = Vector(start), Vector(end)
    obj = ao.cylinder(name, radius, (end - start).length, (start + end) / 2, material, verts)
    obj.rotation_euler = (end - start).to_track_quat('Z', 'Y').to_euler()
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def mesh(name, points, faces, material, world_uv=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    data.materials.append(ao.mat(material))
    if world_uv:
        ao.world_uv(obj)
    return obj


def spun(name, rings, loc, material, sides=16):
    """Turn a closed radial section into a vessel or a shade with a real inner wall."""
    x, y, z = loc
    angles = [math.tau * i / sides for i in range(sides)]
    points = [(x + radius * math.cos(a), y + radius * math.sin(a), z + height)
              for radius, height in rings for a in angles]
    faces = [tuple(reversed(range(sides)))]
    for layer in range(len(rings) - 1):
        base = layer * sides
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((base + i, base + j, base + sides + j, base + sides + i))
    faces.append(tuple(range(len(points) - sides, len(points))))
    obj = mesh(name, points, faces, material)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj


def screen(width, height, bottom, front, tilt=0):
    points = [(-width / 2, 0, -height / 2), (width / 2, 0, -height / 2),
              (width / 2, 0, height / 2), (-width / 2, 0, height / 2)]
    obj = mesh('screen', points, [(0, 1, 2, 3)], 'M_screen', world_uv=False)
    obj.location = (0, front, bottom + height / 2)
    obj.rotation_euler.x = tilt
    uv = obj.data.uv_layers.new()
    for loop, coord in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = coord
    return obj


def make_desk(width, depth, height, wood, frame_width, setback):
    top = .048 if wood == WALNUT else .037
    underside = height - top
    leg_height = underside - .014
    parts = [box('worktop', (width, depth, top), (0, 0, height - top / 2), wood, .009, 2)]
    for x in (-width / 2 + setback, width / 2 - setback):
        half_span = depth / 2 - .083
        for y in (-half_span, half_span):
            parts.append(box('upright', (frame_width, frame_width, leg_height),
                             (x, y, .014 + leg_height / 2), BLACK))
        rail_length = 2 * half_span + frame_width
        for z in (.036, underside - .023):
            parts.append(box('frame rail', (frame_width, rail_length, .044), (x, 0, z), BLACK))
        parts.append(box('floor glide', (frame_width - .007, rail_length - .025, .016),
                         (x, 0, .008), RUBBER, .004))
    parts.append(box('rear stretcher', (width - 2 * setback, .039, .055),
                     (0, depth / 2 - .10, underside - .043), BLACK))
    return parts


def desk_dev():
    return make_desk(1.6, .8, .75, OAK, .043, .093)


def desk_exec():
    parts = make_desk(2.2, .95, .76, WALNUT, .061, .145)
    parts.append(box('modesty panel', (1.82, .032, .25), (0, .293, .577), WALNUT, .008, 2))
    return parts


def chair_office():
    parts = [
        box('seat support', (.36, .34, .044), (0, .015, .367), BLACK),
        box('seat shell', (.49, .455, .060), (0, .018, .398), BLACK, .012, 2),
        box('leather seat', (.505, .478, .067), (0, .021, .4465), TAN, .012, 3),
        box('back shell', (.50, .047, .554), (0, -.263, .825), BLACK, .012, 3, .16),
        box('leather back', (.462, .063, .534), (0, -.225, .826), TAN, .012, 3, .16),
        box('lumbar pad', (.393, .037, .121), (0, -.171, .668), TAN, .012, 3, .13),
        strut('back carrier', (0, -.10, .358), (0, -.259, .585), .084, .052),
        rod('gas lift', (0, 0, .096), (0, 0, .359), .035),
        rod('piston', (0, 0, .278), (0, 0, .365), .024, ALUMINUM),
        ao.cylinder('spider hub', .060, .048, (0, 0, .106), BLACK, 12),
        strut('height lever', (.13, -.03, .357), (.249, -.03, .357), .019, .02),
    ]
    for back in parts[3:5]:
        for vertex in back.data.vertices:
            height = vertex.co.z
            vertex.co.x *= .97 - .14 * abs(height / .28) + .17 * height / .28
        back.data.update()
        ao.world_uv(back)
    for sign in (-1, 1):
        x = sign * .292
        parts.extend([
            strut('arm support', (sign * .205, -.052, .387), (x, -.067, .629), .040, .042),
            box('arm pad', (.066, .284, .035), (x, -.006, .644), TAN, .010, 2),
        ])
    for i in range(5):
        angle = math.pi / 2 + i * math.tau / 5
        direction = Vector((math.cos(angle), math.sin(angle), 0))
        tangent = Vector((-direction.y, direction.x, 0))
        end = direction * .289
        parts.append(strut('spider spoke', direction * .041 + Vector((0, 0, .112)),
                           end + Vector((0, 0, .077)), .042, .034))
        parts.append(box('caster fork', (.041, .045, .039), (*end.xy, .065), BLACK, .005))
        hub = end + Vector((0, 0, .033))
        for side in (-1, 1):
            parts.append(rod('rubber caster', hub + tangent * side * .010,
                             hub + tangent * side * .028, .033, RUBBER, 12))
        parts.append(rod('caster axle', hub - tangent * .029, hub + tangent * .029,
                         .010, BLACK, 8))
    return parts


def monitor(width, height, bottom, vertical=False):
    foot = .257 if vertical else .308
    parts = [
        box('display foot', (foot, .205, .021), (0, -.025, .0105), BLACK, .006, 2),
        box('stand', (.052, .044, bottom + .16), (0, .043, (bottom + .16) / 2), ALUMINUM),
        box('mount', (.117, .047, .106), (0, .003, bottom + .16), BLACK),
        box('display bezel', (width, .038, height), (0, -.044, bottom + height / 2), BLACK, .007, 2),
        box('rear electronics cover', (width * .56, .025, height * .56),
            (0, -.018, bottom + height / 2), BLACK),
    ]
    return parts, [screen(width - .024, height - .023, bottom + .013, -.0632)]


def laptop():
    tilt = -.23
    height, y, z = .226, .091, .128
    parts = [
        box('bottom case', (.353, .246, .019), (0, -.026, .0095), ALUMINUM, .007, 2),
        box('display lid', (.353, .016, height), (0, y, z), ALUMINUM, .006, 1, tilt),
        box('keyboard well', (.306, .095, .008), (0, .027, .020), RUBBER, .004),
        box('trackpad', (.118, .063, .007), (0, -.081, .0195), BLACK, .004),
    ]
    parts.append(key_grid([[(i, 1) for i in range(12)] for _ in range(4)],
                          -.139, .057, .023, .021, .0244, .002, ALUMINUM))
    inset = .0083
    return parts, [screen(.327, .199, z - .199 / 2 - inset * math.sin(tilt),
                          y - inset * math.cos(tilt), tilt)]


def key_grid(rows, x, y, pitch_x, pitch_y, z, gap, material):
    """Inset key faces keep a readable keyboard pattern within the desktop prop budget."""
    points, faces = [], []
    for row, keys in enumerate(rows):
        cy = y - row * pitch_y
        for col, units in keys:
            left = x + col * pitch_x
            right = left + pitch_x * units - gap
            bottom = cy - pitch_y + gap
            n = len(points)
            points.extend([(left, bottom, z), (right, bottom, z), (right, cy, z), (left, cy, z)])
            faces.append(tuple(range(n, n + 4)))
    return mesh('keycaps', points, faces, material)


def keyboard():
    rows = [
        [(i, 1) for i in range(14)],
        [(i, 1) for i in range(13)] + [(13, 2)],
        [(0, 1.5)] + [(i + 1.5, 1) for i in range(12)] + [(13.5, 1.5)],
        [(0, 2)] + [(i + 2, 1) for i in range(11)] + [(13, 2)],
        [(0, 2.5)] + [(i + 2.5, 1) for i in range(10)] + [(12.5, 2.5)],
        [(0, 1.5), (1.5, 1), (2.5, 1.5), (4, 7), (11, 1.5), (12.5, 1), (13.5, 1.5)],
    ]
    return [
        box('keyboard case', (.437, .148, .022), (0, 0, .011), BLACK, .006, 2),
        box('key tray', (.386, .126, .008), (0, 0, .023), RUBBER, .004),
        key_grid(rows, -.184, .057, .025, .019, .0274, .0035, ALUMINUM),
    ]


def mug():
    cup = spun('ceramic cup', [(.038, .004), (.043, .009), (.045, .085), (.047, .091),
                               (.044, .095), (.039, .091), (.036, .015)], (0, 0, 0), WHITE, 16)
    points, faces = [], []
    sides, steps = 6, 9
    for i in range(steps):
        angle = -1.74 + 3.48 * i / (steps - 1)
        centre = Vector((.047 + .025 * math.cos(angle), 0, .049 + .030 * math.sin(angle)))
        for j in range(sides):
            a = math.tau * j / sides
            points.append(centre + .007 * Vector((math.cos(angle) * math.cos(a),
                          math.sin(a), math.sin(angle) * math.cos(a))))
    for i in range(steps - 1):
        for j in range(sides):
            first = i * sides + j
            next_side = i * sides + (j + 1) % sides
            faces.append((first, next_side, next_side + sides, first + sides))
    faces.extend([tuple(reversed(range(sides))), tuple(range(len(points) - sides, len(points)))])
    handle = mesh('ceramic handle', points, faces, WHITE)
    for face in handle.data.polygons:
        face.use_smooth = True
    foot = ao.cylinder('ceramic foot', .037, .008, (0, 0, .004), WHITE, 12)
    return [cup, handle, foot]


def desk_lamp():
    shade = spun('copper shade', [(.087, 0), (.092, .005), (.086, .019), (.037, .083),
                                 (.029, .088), (.023, .081), (.079, .007), (.079, .003)],
                 (0, -.067, .351), 'M_copper', 10)
    return [
        ao.cylinder('weighted foot', .084, .021, (0, .044, .0105), BLACK, 10),
        rod('lower arm', (0, .044, .019), (0, .083, .242), .009, BLACK, 8),
        rod('upper arm', (0, .083, .242), (0, -.067, .431), .009, BLACK, 8),
        rod('pivot', (-.013, .083, .242), (.013, .083, .242), .016, 'M_copper', 8),
        ao.cylinder('diffuser', .056, .009, (0, -.067, .367), 'M_led_warm', 10),
        shade,
    ]


def meeting_table_8():
    parts = [
        box('meeting worktop', (3.2, 1.3, .049), (0, 0, .7255), OAK, .012, 3),
        box('underside stiffener', (2.67, .58, .055), (0, 0, .682), BLACK),
        box('cable hatch', (.278, .12, .01), (0, 0, .746), WALNUT, .004),
    ]
    for x in (-1.00, 1.00):
        parts.append(box('trestle foot', (.146, 1.04, .045), (x, 0, .0225), BLACK, .009, 2))
        for y in (-1, 1):
            parts.append(strut('splayed support', (x, y * .456, .027), (x, y * .212, .676),
                               .068, .063))
    return parts


def sofa_3():
    parts = [
        box('underslung wood rail', (2.05, .795, .053), (0, 0, .151), WALNUT, .012, 2),
        box('upholstered deck', (2.075, .868, .167), (0, -.016, .254), GREY, .012, 3),
        box('upholstered back frame', (2.08, .177, .503), (0, .3615, .5485), GREY, .012, 3),
    ]
    for x in (-1.005, 1.005):
        parts.append(box('rolled arm', (.19, .84, .364), (x, -.016, .418), GREY, .012, 3))
    for x in (-.598, 0, .598):
        parts.extend([
            box('seat cushion', (.585, .658, .125), (x, -.083, .3875), GREY, .012, 3),
            box('back cushion', (.584, .166, .348), (x, .198, .596), GREY, .012, 3, -.145),
        ])
    for x in (-.935, .935):
        for y in (-.310, .310):
            parts.append(strut('tapered stance', (x, y, .012), (x * .968, y * .89, .15),
                               .048, .050, BLACK))
            parts.append(box('sofa glide', (.046, .048, .014), (x, y, .007), RUBBER, .004))
    return parts


def lounge_chair():
    parts = [
        box('walnut seat shell', (.657, .664, .058), (0, -.007, .329), WALNUT, .010, 3, .13),
        box('sage seat cushion', (.606, .592, .098), (0, -.035, .389), SAGE, .012, 3, .13),
        box('walnut back shell', (.655, .062, .496), (0, .296, .565), WALNUT, .012, 3, -.21),
        box('sage back cushion', (.596, .101, .462), (0, .235, .582), SAGE, .012, 3, -.21),
    ]
    for x in (-.331, .331):
        parts.extend([
            strut('front leg', (x, -.324, .005), (x * .89, -.222, .353), .039, .045),
            strut('back leg', (x, .333, .005), (x * .89, .214, .355), .039, .045),
            strut('front arm support', (x * .89, -.229, .334), (x, -.234, .553), .025, .030),
            strut('back arm support', (x * .89, .197, .335), (x, .197, .573), .025, .030),
            box('walnut arm rest', (.072, .485, .034), (x, -.014, .575), WALNUT, .010, 2, .038),
        ])
    return parts


def coffee_table():
    parts = [
        box('oak tabletop', (1.22, .64, .052), (0, 0, .379), OAK, .012, 3),
        box('lower walnut shelf', (.998, .497, .029), (0, 0, .135), WALNUT, .008, 2),
    ]
    for x in (-.507, .507):
        for y in (-.239, .239):
            parts.append(strut('splayed leg', (x, y, .006), (x * .93, y * .90, .36), .043, .041))
    return parts


def bookshelf():
    parts = [
        box('recessed oak back', (1.14, .032, 1.876), (0, .166, 1.024)),
        box('inset plinth', (1.10, .32, .089), (0, .006, .0445), BLACK),
        box('top cap', (1.2, .38, .036), (0, 0, 1.982), WALNUT, .009, 2),
    ]
    for x in (-.582, .582):
        parts.append(box('oak upright', (.036, .38, 1.891), (x, 0, 1.0325)))
    rng = random.Random(642)
    spines = (SAGE, WALNUT, GREY, TAN, 'M_concrete_dark')
    for row in range(5):
        z = .105 + row * .378
        parts.append(box('oak shelf', (1.143, .351, .033), (0, -.007, z)))
        x = (-.43, .15, -.25, -.47, .005)[row]
        for column in range((3, 2, 2, 3, 1)[row]):
            width = rng.uniform(.058, .095)
            height = rng.uniform(.198, .298)
            depth = rng.uniform(.148, .209)
            y = -.040 + rng.uniform(-.011, .013)
            centre_z = z + .0165 + height / 2
            parts.append(box('page block', (width - .008, depth, height - .012),
                             (x, y, centre_z), PAPER, .004))
            parts.append(box('bound spine', (width, .012, height),
                             (x, y - depth / 2, centre_z), spines[(row * 3 + column) % len(spines)], .004))
            x += width + .025
    return parts


def cabinet_low():
    parts = [
        box('toe kick', (1.52, .396, .078), (0, .012, .039), BLACK),
        box('oak case', (1.65, .477, .561), (0, .017, .3575), OAK, .009, 2),
        box('walnut top', (1.68, .514, .038), (0, 0, .645), WALNUT, .009, 2),
    ]
    for x in (-.54, 0, .54):
        parts.extend([
            box('oak door', (.529, .033, .527), (x, -.235, .357), OAK, .007, 2),
            box('finger pull', (.161, .017, .025), (x, -.257, .557), BLACK, .005),
        ])
    return parts


def face_panels(name, rectangles, material):
    points, faces = [], []
    for x, y, z, width, height in rectangles:
        start = len(points)
        points.extend([(x - width / 2, y, z - height / 2), (x + width / 2, y, z - height / 2),
                       (x + width / 2, y, z + height / 2), (x - width / 2, y, z + height / 2)])
        faces.append(tuple(range(start, start + 4)))
    return mesh(name, points, faces, material)


def server_rack():
    parts = [
        box('cabinet roof', (.6, 1.0, .074), (0, 0, 1.963), BLACK, .008, 2),
        box('cabinet plinth', (.6, 1.0, .089), (0, 0, .0445), BLACK, .008, 2),
        box('rear access panel', (.536, .047, 1.857), (0, .467, 1.0105), BLACK),
    ]
    for x in (-.277, .277):
        parts.extend([
            box('side skin', (.046, .915, 1.853), (x, .015, 1.0105), BLACK),
            box('rack rail', (.035, .053, 1.844), (x, -.455, 1.01), ALUMINUM),
        ])
    vents, indicators = [], []
    for slot in range(9):
        z = .204 + slot * .190
        parts.append(box('rack unit', (.506, .055, .163), (0, -.445, z), BLACK))
        for row in range(3):
            for bay in range(4):
                vents.append((-.193 + bay * .084, -.473, z - .038 + row * .037, .064, .012))
        for led in range(2):
            indicators.append((.179 + led * .036, -.474, z + .021, .019, .009))
    parts.append(face_panels('air intake grille', vents, RUBBER))
    return parts, [face_panels('status', indicators, 'M_status')]


def foliage(name, loc, radii, material, yaw):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    for vertex in obj.data.vertices:
        vertex.co = Vector(coord * radius for coord, radius in zip(vertex.co, radii))
    obj.rotation_euler.z = yaw
    obj.data.materials.append(ao.mat(material))
    bpy.context.view_layer.update()
    ao.world_uv(obj)
    return obj


def planter_long():
    parts = [
        box('planter bottom', (1.57, .34, .079), (0, 0, .071), OAK, .009, 2),
        box('inset soil bed', (1.50, .268, .058), (0, 0, .24), 'M_soil'),
    ]
    for y in (-.156, .156):
        parts.append(box('long oak wall', (1.57, .032, .222), (0, y, .180), OAK, .007, 2))
    for x in (-.769, .769):
        parts.append(box('oak end cap', (.032, .286, .222), (x, 0, .180), OAK, .007, 2))
    rng = random.Random(91)
    for i in range(12):
        x = -.674 + i * .123
        y = rng.uniform(-.063, .063)
        z = rng.uniform(.348, .420)
        parts.append(foliage('shrub crown', (x, y, z), (.115, .100, rng.uniform(.113, .155)),
                             'M_leaf' if i % 3 else 'M_leaf_light', rng.uniform(0, math.tau)))
        parts.append(foliage('side shoot', (x + .012, -.078 if i % 2 else .078, z - .046),
                             (.082, .082, .084), 'M_leaf_light' if i % 3 else 'M_leaf',
                             rng.uniform(0, math.tau)))
    for part in parts:
        part.location.z += .50
    bpy.context.view_layer.update()
    for part in parts:
        ao.world_uv(part)
    for x in (-.66, .66):
        for y in (-.115, .115):
            parts.append(box('planter frame leg', (.035, .035, .542), (x, y, .271), BLACK))
        parts.append(box('planter frame crossbar', (.035, .264, .033), (x, 0, .095), BLACK))
    return parts


def leaf_blade(start, end, width, material):
    start, end = Vector(start), Vector(end)
    direction = end - start
    side = direction.cross(Vector((0, 0, 1))).normalized()
    points = [start, start + direction * .33 + side * width * .44,
              start + direction * .68 + side * width * .35, end,
              start + direction * .68 - side * width * .35,
              start + direction * .33 - side * width * .44,
              start + direction * .49 + Vector((0, 0, width * .16))]
    faces = [(6, i, (i + 1) % 6) for i in range(6)]
    return mesh('folded leaf', points, faces, material)


def plant_floor_large():
    parts = [
        spun('stone planter', [(.168, 0), (.184, .018), (.218, .386), (.217, .399),
                               (.196, .399), (.185, .346)], (0, 0, 0), POT, 20),
        ao.cylinder('soil', .191, .022, (0, 0, .363), 'M_soil', 20),
    ]
    rng = random.Random(17)
    for i in range(7):
        a = i * 2.39996
        reach = rng.uniform(.14, .33)
        tip = Vector((math.cos(a) * reach, math.sin(a) * reach, rng.uniform(.96, 1.55)))
        elbow = tip * .48 + Vector((0, 0, .29))
        parts.extend([
            rod('ascending stalk', (0, 0, .36), elbow, .013, 'M_leaf', 8),
            rod('stalk tip', elbow, tip, .009, 'M_leaf', 8),
        ])
        for j in range(4):
            azimuth = a + j * 2.05
            start = elbow.lerp(tip, j / 3)
            end = start + Vector((math.cos(azimuth) * .287, math.sin(azimuth) * .287,
                                  rng.uniform(.05, .18)))
            parts.append(leaf_blade(start, end, rng.uniform(.11, .19),
                                    'M_leaf_light' if (i + j) % 3 == 0 else 'M_leaf'))
    return parts


def plant_small():
    parts = [
        spun('stoneware planter', [(.052, 0), (.059, .006), (.073, .117), (.071, .124),
                                   (.062, .124), (.058, .096)], (0, 0, 0), POT, 12),
        ao.cylinder('soil', .063, .012, (0, 0, .109), 'M_soil', 12),
    ]
    for i in range(13):
        angle = i * 2.39996
        reach = .132 - .0072 * i
        parts.append(leaf_blade((0, 0, .114), (reach * math.cos(angle), reach * math.sin(angle),
                                 .174 + .0077 * i), .036,
                                'M_leaf_light' if i % 3 == 0 else 'M_leaf'))
    return parts


def wall_display():
    return [
        box('mounting plate', (.70, .035, .360), (0, .039, .49), BLACK),
        box('large display bezel', (1.72, .058, .98), (0, 0, .49), BLACK, .009, 2),
        box('lower trim', (1.65, .009, .018), (0, -.026, .026), ALUMINUM, .004),
    ], [screen(1.672, .921, .044, -.0293)]


def coffee_counter():
    parts = [
        box('black toe kick', (1.68, .556, .105), (0, 0, .0525), BLACK, .006, 2),
        box('oak buffet case', (1.81, .644, .841), (0, .009, .5055), OAK, .009, 2),
        box('stone counter top', (1.87, .695, .050), (0, 0, .9515), 'M_marble_black', .010, 2),
    ]
    for x in (-.597, 0, .597):
        parts.extend([
            box('walnut cabinet front', (.576, .03, .782), (x, -.315, .519), WALNUT),
            box('horizontal pull', (.139, .022, .021), (x, -.337, .827), BLACK, .004),
        ])
    parts.extend([
        box('espresso machine chassis', (.48, .305, .287), (-.44, .057, 1.122), BLACK, .011, 2),
        box('steel housing', (.483, .304, .085), (-.44, .056, 1.23), ALUMINUM, .011, 2),
        box('drip tray', (.454, .369, .045), (-.44, -.019, .994), ALUMINUM, .008, 2),
        ao.cylinder('espresso group', .043, .05, (-.442, -.14, 1.176), BLACK, 12),
        rod('portafilter handle', (-.442, -.142, 1.175), (-.436, -.255, 1.175), .012, BLACK, 8),
        box('service tray', (.479, .259, .022), (.431, -.018, .9875), OAK, .008, 2),
    ])
    for x in (.35, .49):
        parts.append(spun('espresso cup', [(.022, 0), (.033, .014), (.041, .058), (.037, .062),
                                          (.032, .056), (.024, .009)], (x, -.048, .998), WHITE, 10))
    return parts


def floor_lamp():
    return [
        spun('weighted disc', [(.152, 0), (.172, .007), (.172, .029), (.159, .039)],
             (0, 0, 0), BLACK, 14),
        rod('floor lamp stem', (0, 0, .032), (0, 0, 1.43), .015, BLACK, 10),
        ao.cylinder('brass collar', .024, .08, (0, 0, 1.37), 'M_copper', 10),
        spun('linen shade', [(.242, 0), (.247, .006), (.171, .263), (.165, .269),
                            (.158, .264), (.230, .012)], (0, 0, 1.36), POT, 14),
        ao.cylinder('warm diffuser', .145, .012, (0, 0, 1.425), 'M_led_warm', 10),
    ]


def base_center(objects):
    coords = [obj.matrix_world @ vertex.co for obj in objects for vertex in obj.data.vertices]
    low = Vector(tuple(min(p[i] for p in coords) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in coords) for i in range(3)))
    return Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))


def assemble(name, parts, children):
    bpy.context.view_layer.update()
    child_origins = [(child, child.location.copy()) for child in children]
    full_base = base_center([*parts, *children])
    body_base = base_center(parts)
    body = ao.join(parts, name)
    body.data.transform(Matrix.Translation(body_base - full_base))
    for child, origin in child_origins:
        child.parent = body
        child.location = origin - full_base
    bpy.context.view_layer.update()
    return body


BUILDERS = {
    'desk_dev': desk_dev,
    'desk_exec': desk_exec,
    'chair_office': chair_office,
    'monitor_27': lambda: monitor(.62, .356, .107),
    'monitor_vertical': lambda: monitor(.356, .62, .107, vertical=True),
    'laptop': laptop,
    'keyboard': keyboard,
    'mug': mug,
    'desk_lamp': desk_lamp,
    'meeting_table_8': meeting_table_8,
    'sofa_3': sofa_3,
    'lounge_chair': lounge_chair,
    'coffee_table': coffee_table,
    'bookshelf': bookshelf,
    'cabinet_low': cabinet_low,
    'server_rack': server_rack,
    'planter_long': planter_long,
    'plant_floor_large': plant_floor_large,
    'plant_small': plant_small,
    'wall_display': wall_display,
    'coffee_counter': coffee_counter,
    'floor_lamp': floor_lamp,
}


def preview_materials():
    """Show fine wood grain in the renders while keeping the GLBs ready for shared materials."""
    for name in (OAK, WALNUT):
        material = ao.mat(name)
        nodes, links = material.node_tree.nodes, material.node_tree.links
        bsdf = nodes.get('Principled BSDF')
        base = bsdf.inputs['Base Color'].default_value[:3]
        uv = nodes.new('ShaderNodeTexCoord')
        stretch = nodes.new('ShaderNodeVectorMath')
        stretch.operation = 'MULTIPLY'
        stretch.inputs[1].default_value = (4, 132, 1)
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 1
        noise.inputs['Detail'].default_value = 2.3
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].position = .22
        ramp.color_ramp.elements[0].color = (*(c * .72 for c in base), 1)
        ramp.color_ramp.elements[1].position = .81
        ramp.color_ramp.elements[1].color = (*(c * 1.15 for c in base), 1)
        links.new(uv.outputs['UV'], stretch.inputs[0])
        links.new(stretch.outputs[0], noise.inputs['Vector'])
        links.new(noise.outputs['Fac'], ramp.inputs[0])
        links.new(ramp.outputs[0], bsdf.inputs['Base Color'])
    for name, scale, strength in ((TAN, 290, .14), (GREY, 430, .20), (SAGE, 430, .20)):
        tree = ao.mat(name).node_tree
        uv = tree.nodes.new('ShaderNodeTexCoord')
        noise = tree.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = scale
        bump = tree.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = strength
        bump.inputs['Distance'].default_value = .00045
        tree.links.new(uv.outputs['UV'], noise.inputs['Vector'])
        tree.links.new(noise.outputs['Fac'], bump.inputs['Height'])
        tree.links.new(bump.outputs['Normal'], tree.nodes.get('Principled BSDF').inputs['Normal'])
    for name, strength in (('M_status', .24), ('M_led_warm', .16)):
        bsdf = ao.mat(name).node_tree.nodes.get('Principled BSDF')
        bsdf.inputs['Emission Strength'].default_value = strength


def preview_light():
    for name, loc, energy, size in (
        ('soft fill', (2, -5, 6), 520, 8),
        ('overhead bounce', (-3, 4, 6), 370, 7),
    ):
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size = energy, size
        obj = bpy.data.objects.new(name, lamp)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = loc
        obj.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


def gallery_grid(u, v):
    return ((u * math.sqrt(2) - v * math.sqrt(6)) / 2,
            (u * math.sqrt(2) + v * math.sqrt(6)) / 2)


def gallery_items():
    rows = [
        (3.0, [('meeting_table_8', -3.43), ('desk_exec', -.65),
               ('server_rack', 2.28), ('bookshelf', 4.07)]),
        (1.12, [('sofa_3', -4.05), ('desk_dev', -1.87), ('coffee_counter', .22),
                ('planter_long', 2.42), ('plant_floor_large', 4.34)]),
        (-.76, [('lounge_chair', -4.48), ('chair_office', -2.93), ('coffee_table', -1.37),
                ('cabinet_low', .40), ('wall_display', 2.48), ('floor_lamp', 4.22)]),
        (-2.57, [('monitor_27', -3.91), ('monitor_vertical', -2.62), ('laptop', -1.33),
                 ('keyboard', 0), ('mug', 1.33), ('desk_lamp', 2.62), ('plant_small', 3.91)]),
    ]
    result = []
    for v, row in rows:
        for name, u in row:
            x, y = gallery_grid(u, v)
            result.append((name, (x, y, .185 if v == -2.57 else 0),
                           math.pi if name == 'chair_office' else 0))
    return result


def render_previews(models):
    settings = bpy.context.scene.render
    settings.use_stamp_date = False
    settings.use_stamp_time = False
    settings.use_stamp_render_time = False
    for root in models.values():
        for obj in [root, *root.children_recursive]:
            obj.hide_render = True
    preview_materials()
    preview_light()

    def render(name, placements, target, scale, size, plinths=False):
        copies = []
        for model, loc, yaw in placements:
            source = models[model]
            parent = source.copy()
            bpy.context.scene.collection.objects.link(parent)
            parent.hide_render = False
            parent.rotation_euler.z = yaw
            parent.location = loc
            copies.append(parent)
            for child in source.children:
                detail = child.copy()
                bpy.context.scene.collection.objects.link(detail)
                detail.hide_render = False
                detail.parent = parent
                copies.append(detail)
            if plinths and loc[2]:
                copies.append(box('display plinth', (.76, .50, .185),
                                  (loc[0], loc[1], .0925), 'M_plaster', .008, 2))
        ao.preview('furniture', name, target, scale, size)
        for obj in reversed(copies):
            bpy.data.objects.remove(obj, do_unlink=True)

    devset = [('planter_long', (0, 0, 0), 0)]
    for side in (-1, 1):
        yaw = math.pi if side > 0 else 0
        devset.extend([
            ('desk_dev', (0, .582 * side, 0), yaw),
            ('chair_office', (.11 * side, 1.248 * side, 0), yaw),
            ('monitor_27', (.13 * side, .389 * side, .750), yaw),
            ('keyboard', (.13 * side, .687 * side, .750), yaw),
            ('mug', (-.49 * side, .658 * side, .750), yaw),
        ])
    render('devset', devset, (0, 0, .41), 3.95, (1320, 1050))
    render('chair', [('chair_office', (0, 0, 0), math.pi)], (0, 0, .54),
           1.55, (1040, 1040))
    lounge = [
        ('sofa_3', (-.23, .64, 0), 0),
        ('lounge_chair', (1.30, -.09, 0), -.95),
        ('coffee_table', (-.25, -.43, 0), .035),
        ('floor_lamp', (-1.52, .48, 0), 0),
        ('plant_floor_large', (1.23, .79, 0), 0),
    ]
    render('lounge', lounge, (.055, .43, .74), 4.28, (1320, 1050))
    render('all', gallery_items(), gallery_grid(0, .54) + (.43,), 10.95, (1760, 1450),
           plinths=True)


def main():
    ao.reset_scene()
    models, entries = {}, []
    for name, builder in BUILDERS.items():
        result = builder()
        parts, children = result if isinstance(result, tuple) else (result, [])
        model = assemble(name, parts, children)
        entry = ao.export_glb([model], f'furniture/{name}.glb')
        entry['animations'] = []
        entries.append(entry)
        models[name] = model
        for child in children:
            child.name = f'{name}_{child.name}'
            child.data.name = child.name
    ao.write_manifest('furniture', entries)
    render_previews(models)


if __name__ == '__main__':
    ao.run(main)
