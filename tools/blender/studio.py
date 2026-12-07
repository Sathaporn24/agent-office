"""Build the Night Studio kit and its Blender-only lighting previews."""

import json
import math
import os
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao
import materials as pbr
from furniture import mesh, rod, screen, spun


ASSETS = Path(ao.ASSETS)
BLACK = 'M_metal_black'
CHARCOAL = 'M_wall_charcoal'
DARK_WOOD = 'M_walnut_dark'
SLAT = 'M_wood_slat'
WALNUT = 'M_walnut'
CONCRETE = 'M_concrete_dark'
WARM = 'M_led_warm'
EDGE = 'M_led_edge'
GLYPH = 'M_glyph'
BOARD = 'M_glass_board'
CITY = 'M_city_window'
BOOK = 'M_book_mix'
RUG = 'M_rug'
POT = 'M_pot'
SOIL = 'M_soil'
COPPER = 'M_copper'
GREY = 'M_fabric_grey'
TAN = 'M_leather_tan'

EMISSION = {WARM: 2.4, EDGE: 3.4, BOARD: .22, GLYPH: 1.65, CITY: .62}
TEXTURED = (DARK_WOOD, CHARCOAL, SLAT, RUG, BOOK)
NEW_MATERIALS = (*TEXTURED, EDGE, BOARD, GLYPH, CITY)
BOOK_COLORS = ('#A58161', '#704839', '#545A61', '#AD9B78', '#797A61', '#3F5556',
               '#927358', '#B5A48E', '#805B50', '#656668', '#B38650', '#534744',
               '#929281', '#604B42', '#827454', '#737F82')


def periodic_noise(rng, x, y, columns, rows):
    grid = rng.random((rows, columns), dtype=np.float32)
    ix, iy = (x * columns).astype(int), (y * rows).astype(int)
    fx, fy = x * columns - ix, y * rows - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    bottom = grid[iy, ix] * (1 - fx) + grid[iy, (ix + 1) % columns] * fx
    top = grid[(iy + 1) % rows, ix] * (1 - fx) + grid[(iy + 1) % rows, (ix + 1) % columns] * fx
    return (bottom * (1 - fy) + top * fy).astype(np.float32)


def edge_distance(x):
    return np.abs(np.mod(x + .5, 1) - .5)


def texture_fields(name):
    axis = (np.arange(pbr.BAKE_SIZE, dtype=np.float32) + .5) / pbr.BAKE_SIZE
    u, v = axis[None, :], axis[:, None]
    rng = np.random.default_rng(1705 + TEXTURED.index(name))
    color, roughness, *_ = ao.PALETTE[name]
    base = np.asarray(ao.hex_rgb(color), dtype=np.float32)

    def noise(columns, rows):
        return periodic_noise(rng, u, v, columns, rows)

    if name == DARK_WOOD:
        row = (v * 6).astype(int)
        stagger = np.array([.03, .53, .29, .79, .41, .88], dtype=np.float32)[row]
        seam = np.minimum(edge_distance(v * 6) / .014, edge_distance(u + stagger) / .004)
        seam = np.clip(seam, 0, 1)
        grain = .65 * noise(5, 135) + .35 * noise(19, 200)
        board = np.array([1.4, 1.05, 1.27, .91, 1.11, 1.27], dtype=np.float32)[row]
        factor = (.42 + .58 * seam) * (board + .60 * (grain - .5))
        roughness = roughness + .12 * (1 - seam) + .10 * (.5 - grain)
        height, relief = .76 * seam + .24 * grain, .00115
    elif name == SLAT:
        grain = .63 * noise(40, 4) + .37 * noise(166, 17)
        wave = np.sin(math.tau * (u * 19 + .24 * noise(13, 4)))
        factor = .73 + .57 * grain + .11 * wave
        roughness = roughness + .14 * (.5 - grain)
        height, relief = .83 * grain + .085 * (1 + wave), .00042
    elif name == CHARCOAL:
        aggregate = noise(104, 103)
        cloud = noise(7, 8)
        factor = .81 + .27 * cloud + .10 * aggregate
        roughness = roughness + .11 * (.5 - aggregate)
        height, relief = .77 * aggregate + .23 * cloud, .00034
    elif name == RUG:
        warp = (.5 + .5 * np.cos(math.tau * u * 122)) ** 2
        weft = (.5 + .5 * np.cos(math.tau * v * 122)) ** 2
        weave = .54 * np.cos(math.tau * u * 61) * np.cos(math.tau * v * 61) + .5
        height = warp * weave + weft * (1 - weave)
        pattern = .5 + .5 * np.cos(math.tau * v * 9)
        factor = .86 + .20 * height + .12 * pattern + .13 * (noise(27, 31) - .5)
        roughness = .98 + .02 * height
        relief = .00040
    else:
        spine = np.mod(u * len(BOOK_COLORS), 1)
        band = np.asarray([ao.hex_rgb(c) for c in BOOK_COLORS], dtype=np.float32)
        base = band[(u * len(BOOK_COLORS)).astype(int)]
        guide = ((edge_distance(v - .17) < .024) | (edge_distance(v - .80) < .010))
        foil = guide & (.10 < spine) & (spine < .90)
        grain = noise(87, 91)
        factor = .87 + .19 * grain + .35 * foil
        roughness = roughness - .23 * foil + .07 * (.5 - grain)
        height, relief = .68 * grain + .32 * foil, .00022

    return {
        'albedo': factor[..., None] * base,
        'normal': pbr.normal_vectors(height.astype(np.float32), relief),
        'rough': np.repeat(np.clip(roughness, 0, 1)[..., None], 3, axis=-1),
    }


def write_materials():
    scene = bpy.context.scene
    pbr.configure_bake(scene)
    if scene.render.image_settings.file_format != 'WEBP':
        raise RuntimeError('Studio requires WebP support in Blender')
    (ASSETS / 'textures').mkdir(exist_ok=True)
    entries = {}
    for name in NEW_MATERIALS:
        color, roughness, metalness, *opacity = ao.PALETTE[name]
        entry = {'color': color, 'roughness': roughness, 'metalness': metalness}
        if opacity:
            entry['opacity'] = opacity[0]
        if name in EMISSION:
            entry['emissive'] = color
        if name in TEXTURED:
            print(f'[studio] Textures {name}', flush=True)
            paths = {}
            for kind, data in texture_fields(name).items():
                paths[kind] = pbr.save_map(scene, name, kind, '1k', data)
                pbr.save_map(scene, name, kind, '512', pbr.shrink(data))
            entry.update(tile=1.0, maps=paths)
        entries[name] = entry

    path = ASSETS / 'materials.json'
    original = path.read_bytes()
    existing = json.loads(original)
    for name, entry in entries.items():
        if name in existing and existing[name] != entry:
            raise ValueError(f'Material entry already differs: {name}')
    additions = {name: entry for name, entry in entries.items() if name not in existing}
    if additions:
        # Preserve the formatting and values of the shared library as well as its keys.
        newline = b'\r\n' if b'\r\n' in original else b'\n'
        head = original.rstrip().removesuffix(b'}').rstrip()
        tail = json.dumps(additions, indent=2)[2:].encode().replace(b'\n', newline)
        path.write_bytes(head + b',' + newline + tail + newline)
    return {**existing, **entries}


def configure_emission():
    for name, strength in EMISSION.items():
        bsdf = ao.mat(name).node_tree.nodes.get('Principled BSDF')
        bsdf.inputs['Emission Color'].default_value = (*ao.hex_rgb(ao.PALETTE[name][0]), 1)
        bsdf.inputs['Emission Strength'].default_value = strength


def box(name, size, loc, material, bevel=.006, segments=1):
    obj = ao.box(name, size, loc, material, bevel, segments)
    for face in obj.data.polygons:
        face.use_smooth = segments > 1 and max(abs(c) for c in face.normal) < .999
    return obj


def panels(name, rectangles, material):
    vertices, faces = [], []
    for x, y, z, width, height in rectangles:
        start = len(vertices)
        left, right = x - width / 2, x + width / 2
        bottom, top = z - height / 2, z + height / 2
        vertices.extend([(left, y, bottom), (right, y, bottom),
                         (right, y, top), (left, y, top)])
        faces.append(tuple(range(start, start + 4)))
    return mesh(name, vertices, faces, material)


def floor(edge=False):
    parts = [box('Walnut decking', (1, 1, .038), (0, 0, .281), DARK_WOOD, .004)]
    # The edge profile keeps the diffuser inside the 1 m tile.
    depth = .991 if edge else 1
    parts.append(box('Concrete slab', (1, depth, .265), (0, (1 - depth) / 2, .1325),
                     CONCRETE, .005))
    if edge:
        parts.extend([
            box('Fascia shadow line', (1, .024, .058), (0, -.485, .211), BLACK, .004),
            box('Edge diffuser', (1, .014, .030), (0, -.493, .212), EDGE, .004),
        ])
    return parts


def wall_charcoal():
    return [box('Charcoal plaster panel', (1, .15, 3.1), (0, 0, 1.55), CHARCOAL)]


def wall_slat():
    parts = [box('Charcoal backing', (1, .105, 3.1), (0, .0225, 1.55), CHARCOAL)]
    for i in range(8):
        parts.append(box('Walnut slat', (.081, .048, 3.09), (-.4375 + .125 * i, -.051, 1.55),
                         SLAT, .004))
    return parts


def wall_window():
    parts = [box('Window jamb', (.045, .15, 3.1), (x, 0, 1.55), BLACK)
             for x in (-.4775, .4775)]
    parts.append(box('Central mullion', (.030, .089, 3.05), (0, 0, 1.55), BLACK))
    for z in (.0225, 2.49, 3.0775):
        parts.append(box('Transom', (.918, .123, .045), (0, 0, z), BLACK))
    panes = [(x, .012, z, .452, h) for x in (-.236, .236) for z, h in ((1.253, 2.44), (2.784, .572))]
    parts.append(panels('Full-height smoked panes', panes, 'M_glass_smoked'))
    return parts


# Straight-edged letter outlines keep the raised wordmark readable without an imported font.
LETTERS = {
    'A': ('00 27 47 60 50 42 22 10', '23 34 43'),
    'G': ('10 01 06 17 57 66 56 55 45 46 26 16 11 51 53 33 34 64 61 50',),
    'E': ('00 07 67 66 16 14 54 53 13 11 61 60',),
    'N': ('00 07 17 52 57 67 60 50 15 10',),
    'T': ('26 06 07 67 66 46 40 20',),
    'O': ('10 01 06 17 57 66 61 50', '21 41 51 56 16 11'),
    'F': ('00 07 67 66 16 14 54 53 13 10',),
    'I': ('20 27 47 40',),
    'C': ('10 01 06 17 57 66 56 46 16 11 41 51 61 50',),
}


def wordmark():
    data = bpy.data.curves.new('Night Studio wordmark', 'CURVE')
    data.dimensions = '2D'
    data.fill_mode = 'BOTH'
    data.extrude = .004
    for i, letter in enumerate('AGENT OFFICE'):
        if letter == ' ':
            continue
        for outline in LETTERS[letter]:
            points = [(int(x), int(z)) for x, z in outline.split()]
            spline = data.splines.new('POLY')
            spline.points.add(len(points) - 1)
            for point, (x, z) in zip(spline.points, points):
                point.co = ((i * 8 + x - 47) * .022, z * .025, 0, 1)
            spline.use_cyclic_u = True
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.rotation_euler.x = math.pi / 2
    obj.location = (0, -.086, 1.08)
    data.materials.append(ao.mat('M_paper'))
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target='MESH')
    ao.world_uv(obj)
    return obj


def wall_logo():
    parts = [
        box('Feature wall', (3, .152, 3.1), (0, .024, 1.55), CHARCOAL, .010),
        box('Walnut sign backer', (2.48, .040, 1.94), (0, -.062, 1.64), SLAT, .010),
        wordmark(),
    ]
    points = [(0, -.088, 2.43), (.385, -.088, 2.20), (.385, -.088, 1.76),
              (0, -.088, 1.53), (-.385, -.088, 1.76), (-.385, -.088, 2.20),
              (0, -.088, 1.98)]
    lines = [(i, (i + 1) % 6) for i in range(6)] + [(6, i) for i in (1, 3, 5)]
    for start, end in lines:
        a, b = Vector(points[start]), Vector(points[end])
        extension = (b - a).normalized() * .007
        parts.append(rod('Illuminated isometric cube', a - extension, b + extension, .012, WARM, 6))
    return parts


def book(x, z, width, height, depth, band):
    center_y = .15 - depth / 2
    obj = box('Bound volume', (width, depth, height), (x, center_y, z + height / 2),
              BOOK, .004)
    obj.data.materials.append(ao.mat('M_paper'))
    uv = obj.data.uv_layers.active.data
    for face in obj.data.polygons:
        if face.normal.z > .999 or face.normal.x > .999:
            face.material_index = 1
        for index in face.loop_indices:
            co = obj.data.vertices[obj.data.loops[index].vertex_index].co
            across = (co.x / width + .5) if abs(face.normal.y) > .7 else (co.y / depth + .5)
            uv[index].uv = ((band + .14 + .72 * across) / len(BOOK_COLORS), co.z / height + .5)
    return obj


def bookshelf(tall):
    width, height = (1.2, 2.4) if tall else (1.6, .9)
    levels = (.064, .434, .804, 1.174, 1.544, 1.914, 2.375) if tall else (.08, .457, .875)
    parts = [
        box('Back lining', (width - .069, .025, height - .05), (0, .172, height / 2), DARK_WOOD),
        box('Recessed plinth', (width - .072, .327, .07), (0, .018, .035), BLACK),
    ]
    for sign in (-1, 1):
        parts.append(box('Cabinet side', (.038, .4, height), (sign * (width - .038) / 2, 0, height / 2),
                         WALNUT, .009))
    if not tall:
        parts.append(box('Center divider', (.034, .363, .79), (0, -.007, .458), WALNUT))
    for i, z in enumerate(levels):
        thickness = .050 if z == levels[-1] else .034
        parts.append(box('Walnut shelf', (width, .4, thickness), (0, 0, z), WALNUT, .006))
        if i in ((2, 4, 6) if tall else (2,)):
            parts.append(box('Concealed shelf light', (width - .15, .019, .013),
                             (0, -.133, z - thickness / 2), WARM, .004))
    rng = random.Random(18 if tall else 53)
    for i, z in enumerate(levels[:-1]):
        spans = [(-.50, .50, 7 if i % 2 else 8)] if tall else [(-.72, -.06, 5), (.06, .72, 5)]
        for left, right, count in spans:
            weights = [rng.uniform(.58, 1.46) for _ in range(count)]
            used = right - left - .014 * (count - 1)
            widths = [weight * used / sum(weights) for weight in weights]
            for j, w in enumerate(widths):
                depth = rng.uniform(.18, .29)
                cap = min(levels[i + 1] - z - .070, .336)
                vol_height = rng.uniform(.16, cap)
                resized = w - .018 if j == (i + 3) % count else w
                parts.append(book(left + resized / 2, z + .019, resized, vol_height, depth,
                                  rng.randrange(len(BOOK_COLORS))))
                left += w + .014
    return parts


def glass_board():
    parts = [panels('Pale blue review glass', [(0, .004, 1.235, 1.16, 1.30)], BOARD)]
    for x in (-.584, .584):
        parts.extend([
            box('Powder-coated upright', (.032, .037, 1.90), (x, .012, .950), BLACK),
            box('Low-profile foot', (.032, .10, .033), (x, 0, .0165), BLACK),
        ])
    for z in (.585, 1.886):
        parts.append(box('Frame rail', (1.18, .035, .028), (0, .012, z), BLACK))
    parts.append(box('Pen ledge', (.38, .059, .019), (-.33, -.012, .585), BLACK))
    y = -.011
    marks = [(-.36, y, 1.747, .305, .018), (-.415, y, 1.696, .193, .011),
             (0, y, 1.638, 1.01, .005), (-.132, y, 1.185, .005, .704)]
    rng = random.Random(247)
    for index in range(9):
        z = 1.558 - index * .089
        marks.append((-.502, y, z, .016, .017))
        for x, max_width in ((-.455, .106), (-.335, .149)):
            width = rng.uniform(.04, max_width)
            marks.append((x + width / 2, y, z, width, .008))
    for x, lo, hi in ((.036, .104, 1.522), (.365, .128, 1.522), (.199, .235, 1.268),
                     (.199, .154, .984)):
        h = .101
        marks.extend((x, y, hi + sign * h / 2, lo, .008) for sign in (-1, 1))
        marks.extend((x + sign * lo / 2, y, hi, .008, h) for sign in (-1, 1))
        marks.append((x, y, hi, lo * .53, .008))
    marks.extend([(.036, y, 1.421, .007, .101), (.365, y, 1.421, .007, .101),
                  (.199, y, 1.37, .336, .007), (.199, y, 1.345, .007, .048),
                  (.199, y, 1.126, .007, .177), (.196, y, .768, .62, .008),
                  (.376, y, .715, .26, .008)])
    parts.append(panels('Review checklist and flowchart', marks, GLYPH))
    return parts


def desk_pod():
    parts = [
        box('Walnut worktop', (1.8, .8, .052), (0, 0, .724), WALNUT, .011, 2),
        box('Rear cable channel', (1.6, .059, .090), (0, .312, .652), BLACK),
        box('Drawer pedestal', (.377, .606, .655), (.633, .02, .341), CHARCOAL, .009, 2),
        box('Pedestal base', (.352, .535, .031), (.634, .033, .0155), BLACK),
        box('Side stretcher', (.046, .630, .046), (-.822, 0, .091), BLACK),
    ]
    for y in (-.310, .310):
        parts.append(box('Black steel leg', (.054, .054, .702), (-.822, y, .351), BLACK))
    for z, height in ((.572, .173), (.406, .147), (.197, .254)):
        parts.extend([
            box('Inset drawer front', (.349, .032, height), (.633, -.289, z), WALNUT),
            box('Drawer pull', (.115, .020, .016), (.633, -.311, z + height * .24), BLACK, .004),
        ])
    children = []
    for i, x in enumerate((-.344, .277)):
        angle = -.095 if i == 0 else .095
        center = Vector((x, .169, 1.040))
        bezel = box('Monitor bezel', (.594, .045, .337), center, BLACK, .005)
        bezel.rotation_euler.z = angle
        parts.extend([
            bezel,
            box('Monitor pedestal', (.038, .044, .181), (x, .192, .864), BLACK),
            box('Monitor foot', (.244, .153, .018), (x, .134, .760), BLACK, .005),
        ])
        face = screen(.566, .308, 0, 0)
        face.name = 'screen' if i == 0 else 'screen2'
        face.data.name = face.name
        face.location = center + Vector((math.sin(angle) * .023, -math.cos(angle) * .023, 0))
        face.rotation_euler.z = angle
        children.append(face)
    parts.extend([
        ao.cylinder('Task lamp foot', .056, .018, (.761, .115, .759), BLACK, verts=10),
        rod('Task lamp arm', (.761, .115, .766), (.761, .045, 1.052), .009, BLACK, 8),
        spun('Bronze task lamp shade', [(.073, 0), (.076, .006), (.047, .075), (.037, .087)],
             (.761, .043, 1.04), COPPER, 10),
        ao.cylinder('Task lamp diffuser', .066, .009, (.761, .043, 1.040), WARM, verts=10),
    ])
    return parts, children


def rug_large():
    return [
        box('Bound rug edge', (3, 2, .012), (0, 0, .006), TAN, .004),
        box('Woven rug field', (2.957, 1.957, .014), (0, 0, .013), RUG, .004),
    ]


def rug_round():
    return [
        spun('Round bound edge', [(.996, 0), (1, .004), (1, .009), (.996, .013)], (0, 0, 0), TAN, 48),
        spun('Round woven field', [(.979, .009), (.985, .013), (.981, .020)], (0, 0, 0), RUG, 48),
    ]


def wall_sconce():
    return [
        box('Bronze wall plate', (.117, .033, .238), (0, .075, .119), COPPER),
        rod('Cantilever', (0, .065, .103), (0, -.047, .103), .014, COPPER, 8),
        spun('Bronze hood', [(.089, 0), (.094, .006), (.094, .019), (.084, .153), (.074, .159),
                             (.070, .149), (.083, .012)],
             (0, -.048, .024), BLACK, 16),
        ao.cylinder('Lower wall wash diffuser', .076, .012, (0, -.048, .031), WARM, verts=14),
        ao.cylinder('Upper wall wash diffuser', .062, .009, (0, -.048, .168), WARM, verts=14),
    ]


def globe_lamp():
    slices, stacks, radius, center = 20, 12, .141, 1.259
    vertices = [(0, 0, center - radius)]
    for j in range(1, stacks):
        latitude = math.pi * (j / stacks - .5)
        rim, z = radius * math.cos(latitude), center + radius * math.sin(latitude)
        vertices.extend((rim * math.cos(i * math.tau / slices),
                         rim * math.sin(i * math.tau / slices), z) for i in range(slices))
    vertices.append((0, 0, center + radius))
    faces = []
    for i in range(slices):
        neighbor = (i + 1) % slices
        faces.append((0, 1 + neighbor, 1 + i))
        for j in range(stacks - 2):
            a, b = 1 + j * slices + i, 1 + j * slices + neighbor
            faces.extend(((a, b, b + slices), (a, b + slices, a + slices)))
        a, b = 1 + (stacks - 2) * slices + i, 1 + (stacks - 2) * slices + neighbor
        faces.append((a, b, len(vertices) - 1))
    globe = mesh('Opal glass sphere', vertices, faces, WARM)
    for face in globe.data.polygons:
        face.use_smooth = True
    ao.world_uv(globe)
    return [
        spun('Weighted brass foot', [(.15, 0), (.155, .006), (.155, .025), (.148, .034)],
             (0, 0, 0), COPPER, 16),
        rod('Upright tube', (0, 0, .027), (0, 0, 1.139), .014, BLACK, 12),
        spun('Globe cup', [(.031, 0), (.046, .036), (.060, .046), (.057, .050)],
             (0, 0, 1.101), COPPER, 12),
        globe,
    ]


def pendant_ring():
    sides = 36
    profile = [(.655, -.581), (.661, -.589), (.692, -.589), (.700, -.580),
               (.700, -.554), (.694, -.547), (.661, -.547), (.655, -.555)]
    points = [(r * math.cos(a * math.tau / sides), r * math.sin(a * math.tau / sides), z)
              for r, z in profile for a in range(sides)]
    faces = []
    for i in range(len(profile)):
        lower, upper = i * sides, ((i + 1) % len(profile)) * sides
        faces.extend((lower + a, lower + (a + 1) % sides, upper + (a + 1) % sides, upper + a)
                     for a in range(sides))
    faceplate = mesh('Bronze ring and inset diffuser', points, faces, COPPER)
    faceplate.data.materials.append(ao.mat(WARM))
    for face in faceplate.data.polygons:
        face.use_smooth = True
        if face.index // sides in (1, 2):
            face.material_index = 1
    parts = [faceplate, ao.cylinder('Ceiling canopy', .084, .027, (0, 0, -.0135), BLACK, verts=16)]
    for i in range(3):
        angle = .37 + i * math.tau / 3
        x, y = math.cos(angle), math.sin(angle)
        parts.append(rod('Suspension cable', (x * .055, y * .055, -.022),
                         (x * .680, y * .680, -.55), .0032, BLACK, 6))
    return parts


def leaf(start, end, width, color):
    a, b = Vector(start), Vector(end)
    line = b - a
    side = Vector((-line.y, line.x, 0)).normalized() * width
    rise = Vector((0, 0, .16 * width))
    points = [a, a + line * .25 - side * .34, a + line * .58 - side * .49,
              a + line * .81 - side * .24, b, a + line * .81 + side * .24,
              a + line * .58 + side * .49, a + line * .25 + side * .34,
              a + line * .51 + rise]
    obj = mesh('Folded pointed leaf', points, [(8, i, (i + 1) % 8) for i in range(8)], color)
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def plant_hanging():
    parts = [
        spun('Hanging ceramic planter', [(.129, 0), (.156, .036), (.203, .183),
                                         (.203, .205), (.181, .210), (.174, .159)],
             (0, 0, .671), POT, 18),
        ao.cylinder('Inlaid soil', .179, .019, (0, 0, .846), SOIL, verts=18),
    ]
    rng = random.Random(712)
    for i in range(3):
        angle = .22 + i * math.tau / 3
        parts.append(rod('Bronze hanging cable', (.181 * math.cos(angle), .181 * math.sin(angle), .861),
                         (0, 0, 1.181), .0042, COPPER, 6))
    for i in range(10):
        angle = i * math.tau / 10 + rng.uniform(-.14, .14)
        tuft = angle + .31
        parts.append(leaf((.063 * math.cos(tuft), .063 * math.sin(tuft), .87),
                          (.256 * math.cos(tuft), .256 * math.sin(tuft), rng.uniform(.91, .98)),
                          .104, 'M_leaf_light' if i % 3 == 0 else 'M_leaf'))
        length = .9 if i == 0 else rng.uniform(.40, .82)
        steps = 6
        last = Vector((.092 * math.cos(angle), .092 * math.sin(angle), .891))
        for j in range(steps):
            t = (j + 1) / steps
            reach = .175 + .136 * math.sin(math.pi * .73 * t)
            yaw = angle + .21 * math.sin(t * 5 + i)
            link = Vector((reach * math.cos(yaw), reach * math.sin(yaw), .9 - length * t))
            parts.append(rod('Trailing vine', last, link, .0039 - .0013 * t, 'M_leaf', 5))
            leaf_yaw = yaw + (-1 if j % 2 else 1) * .92
            span = rng.uniform(.099, .167) * (1 - .42 * t)
            tip = link + Vector((span * math.cos(leaf_yaw), span * math.sin(leaf_yaw),
                                 -.055 if link.z > .07 else .02))
            parts.append(leaf(last.lerp(link, .67), tip, span * .69,
                              'M_leaf_light' if (i + j) % 4 == 0 else 'M_leaf'))
            last = link
    return parts


def plant_tall():
    parts = [
        spun('Tapered ceramic floor planter', [(.153, 0), (.185, .022), (.216, .334),
                                               (.215, .352), (.194, .356), (.188, .296)],
             (0, 0, 0), POT, 20),
        ao.cylinder('Soil bed', .196, .021, (0, 0, .322), SOIL, verts=18),
    ]
    rng = random.Random(897)
    for i in range(8):
        angle = i * 2.399963
        x, y = math.cos(angle), math.sin(angle)
        top = 1.713 if i == 0 else rng.uniform(.81, 1.61)
        elbow = Vector((x * .118, y * .118, .33 + (top - .33) * .52))
        bud = Vector((x * .237, y * .237, top))
        parts.extend([
            rod('Rising stalk', (x * .026, y * .026, .331), elbow, .009, 'M_leaf', 8),
            rod('Upper stalk', elbow, bud, .006, 'M_leaf', 8),
        ])
        for j in range(4):
            angle_leaf = angle + (j - 1) * 1.42
            start = elbow.lerp(bud, j / 3)
            reach = rng.uniform(.17, .34)
            tip = start + Vector((reach * math.cos(angle_leaf), reach * math.sin(angle_leaf),
                                  .087 if i == 0 and j == 3 else rng.uniform(.03, .085)))
            parts.append(leaf(start, tip, rng.uniform(.115, .195),
                              'M_leaf_light' if (i + j) % 4 == 0 else 'M_leaf'))
    return parts


def armchair():
    parts = [
        box('Rounded upholstered base', (.833, .745, .181), (0, 0, .263), GREY, .012, 3),
        box('Soft seat cushion', (.621, .613, .113), (0, -.044, .397), GREY, .012, 3),
        box('Back shell', (.822, .172, .590), (0, .273, .553), GREY, .012, 3),
        box('Inset back cushion', (.591, .151, .440), (0, .172, .622), GREY, .012, 3),
    ]
    parts[-1].rotation_euler.x = -.15
    for x in (-.356, .356):
        arm = box('Upholstered arm', (.143, .682, .398), (x, -.009, .440), GREY, .012, 3)
        arm.rotation_euler.x = -.08
        parts.append(arm)
        for y in (-.277, .277):
            direction = math.copysign(1, y)
            parts.append(rod('Splayed walnut foot', (x - math.copysign(.025, x), y, .209),
                             (x + math.copysign(.013, x), y + direction * .035, .016),
                             .026, WALNUT, 8))
            parts.append(ao.cylinder('Felt glide', .025, .024,
                                     (x + math.copysign(.013, x), y + direction * .035, .012),
                                     'M_rubber', verts=8))
    pillow = box('Tan leather throw pillow', (.31, .119, .283), (.123, .059, .573), TAN, .012, 3)
    pillow.rotation_euler = (-.24, -.20, -.135)
    parts.append(pillow)
    return parts


def city_night():
    # A shallow layered card faces the windows and keeps the skyline optically distant.
    rng = random.Random(803)
    parts, windows = [], []
    for row, (count, base, front, material) in enumerate(
        ((18, 5.6, .030, CHARCOAL), (15, 3.1, -.002, BLACK), (13, 0, -.038, 'M_rubber'))
    ):
        spacing = 40 / count
        for col in range(count):
            x = -20 + (col + .5) * spacing
            width = rng.uniform(.52, .92) * spacing
            h = rng.uniform(3.8, 9.4) * (1 if row == 0 else .78)
            crown = (row + col * 2) % 5 in (0, 1)
            if row == 0 and col == 11:
                h, crown = 11.20, True
            if row == 2 and col in (0, count - 1):
                width = spacing
            depth = .020 if row == 0 else .011
            parts.append(box('Tower silhouette', (width, depth, h), (x, front + depth / 2, base + h / 2),
                             material, .004))
            if crown:
                roof = 1.20 if row == 0 and col == 11 else rng.uniform(.20, .90)
                parts.append(box('Setback penthouse', (width * .61, depth, roof),
                                 (x, front + depth / 2, base + h + roof / 2), material, .004))
            bays = rng.randrange(3, 6)
            floors = int(h / .55)
            for floor in range(floors):
                occupied = rng.uniform(.18, .73)
                for bay in range(bays):
                    if rng.random() < occupied:
                        windows.append((x + width * ((bay + .5) / bays - .5) * .88,
                                        front - .001, base + h * (floor + .63) / (floors + .55),
                                        width / bays * rng.uniform(.31, .68), rng.uniform(.09, .19)))
    parts.append(box('South skyline facade trim', (40, .012, .10), (0, -.044, .05), 'M_rubber', .004))
    parts.append(panels('Occupied city windows', windows, CITY))
    return parts


def led_strip():
    return [
        box('Anodized channel', (1, .048, .035), (0, 0, .0275), BLACK, .004),
        box('Amber silicone lens', (.992, .031, .013), (0, 0, .0065), EDGE, .004),
    ]


BUILDERS = {
    'floor_wood_1x1': (floor, 400, (1, .3, 1)),
    'floor_wood_edge': (lambda: floor(True), 400, (1, .3, 1)),
    'wall_charcoal_1m': (wall_charcoal, 400, (1, 3.1, .15)),
    'wall_slat_1m': (wall_slat, 400, (1, 3.1, .15)),
    'wall_window_tall_1m': (wall_window, 400, (1, 3.1, .15)),
    'wall_logo_panel': (wall_logo, 800, (3, 3.1, .2)),
    'bookshelf_tall': (lambda: bookshelf(True), 3000, (1.2, 2.4, .4)),
    'bookshelf_low': (lambda: bookshelf(False), 1500, (1.6, .9, .4)),
    'glass_board': (glass_board, 800, (1.2, 1.9, .1)),
    'desk_pod': (desk_pod, 1500, (1.8, 1.209, .8)),
    'rug_large': (rug_large, 800, (3, .02, 2)),
    'rug_round': (rug_round, 800, (2, .02, 2)),
    'wall_sconce': (wall_sconce, 800, None),
    'globe_lamp': (globe_lamp, 800, (.31, 1.4, .31)),
    'pendant_ring': (pendant_ring, 800, (1.4, .589, 1.4)),
    'plant_hanging': (plant_hanging, 3000, None),
    'plant_tall': (plant_tall, 3000, None),
    'armchair': (armchair, 3000, None),
    'city_night': (city_night, 6000, (40, 18, .1)),
    'led_strip_1m': (led_strip, 800, (1, .045, .048)),
}


def build_models():
    models, entries = {}, []
    configure_emission()
    for name, (builder, cap, dimensions) in BUILDERS.items():
        print(f'[studio] Building {name}', flush=True)
        result = builder()
        parts, children = result if isinstance(result, tuple) else (result, [])
        if len(parts) == 1:
            model = parts[0]
            model.name = model.data.name = name
            ao.origin_bottom_center(model)
        else:
            model = ao.join(parts, name)
        for child in children:
            child.parent = model
        if name == 'pendant_ring':
            model.data.transform(Matrix.Translation((0, 0, -.589)))
        bpy.context.view_layer.update()
        entry = ao.export_glb([model], f'studio/{name}.glb')
        entry.update(animations=[], pivot='top_center' if name == 'pendant_ring' else 'bottom_center')
        if name == 'desk_pod':
            entry.update(seat=[0, 0, .55], worktopHeight=.75)
        if name == 'plant_hanging':
            entry['hangPoint'] = [0, round(entry['bbox'][1], 3), 0]
        if entry['tris'] > cap:
            raise ValueError(f'{name}: {entry["tris"]} tris exceeds {cap}')
        if dimensions and any(abs(a - b) > .002 for a, b in zip(entry['bbox'], dimensions)):
            raise ValueError(f'{name}: bbox {entry["bbox"]}, expected {dimensions}')
        if name == 'plant_tall' and abs(entry['bbox'][1] - 1.8) > .002:
            raise ValueError(f'{name}: height {entry["bbox"][1]}, expected 1.8')
        entries.append(entry)
        models[name] = model
    ao.write_manifest('studio', entries)
    return models


VIEW = Vector((1, -1, 1)).normalized()
RIGHT = Vector((1, 1, 0)).normalized()
UP = VIEW.cross(RIGHT).normalized()
BACK = Vector((-1, 1, 0)).normalized()


def show_materials(library, names):
    for name in names:
        entry = library[name]
        if 'maps' in entry:
            pbr.preview_material(name, entry['maps'])
        else:
            ao.mat(name)


def place(source, loc, yaw=0, scale=1):
    obj = source.copy()
    bpy.context.scene.collection.objects.link(obj)
    obj.hide_render = False
    obj.location = loc
    obj.rotation_euler.z = yaw
    obj.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    for child in source.children_recursive:
        detail = child.copy()
        bpy.context.scene.collection.objects.link(detail)
        detail.hide_render = False
        detail.parent = obj
    return obj


def caption(text, u, v, size, material):
    data = bpy.data.curves.new(text, 'FONT')
    data.body, data.align_x, data.size = text, 'CENTER', size
    data.materials.append(ao.mat(material))
    obj = bpy.data.objects.new(text, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = RIGHT * u + BACK * ((v - UP.z * .048) / VIEW.z) + Vector((0, 0, .048))
    obj.rotation_euler = VIEW.to_track_quat('Z', 'Y').to_euler()
    return obj


def gallery(models):
    # A 5-by-4 contact sheet reserves the same projected space for each model.
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.resolution_percentage = 100
    scene.render.use_stamp_date = False
    scene.render.use_stamp_time = False
    scene.render.use_stamp_render_time = False
    placements = []
    for i, (name, source) in enumerate(models.items()):
        u, v = (i % 5 - 2) * 2.66, (1.5 - i // 5) * 2.38
        direction = .46 if name in ('wall_logo_panel', 'wall_window_tall_1m', 'city_night',
                                    'wall_slat_1m', 'wall_charcoal_1m', 'glass_board') else .13
        rotation = Matrix.Rotation(direction, 3, 'Z')
        points = [rotation @ (obj.matrix_world @ vert.co)
                  for obj in (source, *source.children_recursive) for vert in obj.data.vertices]
        proj_x = [point.dot(RIGHT) for point in points]
        proj_y = [point.dot(UP) for point in points]
        low, high = min(proj_y), max(proj_y)
        scale = min(1.05, 2.30 / (max(proj_x) - min(proj_x)), 1.72 / (high - low))
        if name == 'city_night':
            scale = min(scale, .056)
        mid_x, mid_y = (min(proj_x) + max(proj_x)) / 2, (low + high) / 2
        elevation = .70 if name == 'plant_hanging' else .062
        if name == 'pendant_ring':
            elevation += .589 * scale + .53
        loc = RIGHT * (u - mid_x * scale)
        loc += BACK * ((v + .225 - mid_y * scale - UP.z * elevation) / VIEW.z)
        loc.z = elevation
        placed = place(source, loc, direction, scale)
        placements.extend([placed, *placed.children_recursive])
        label = name.replace('_', ' ').upper()
        placements.append(caption(label, u, v - .936, .112, 'M_rubber'))
    placements.append(caption('N I G H T   S T U D I O', 0, 5.22, .28, 'M_rubber'))
    placements.append(caption('AGENT OFFICE  /  3D ASSET LIBRARY', 0, 4.92, .101, CHARCOAL))
    ao.preview('studio', 'all', target=tuple(BACK * (.28 / VIEW.z)), ortho_scale=14.65, res=(1900, 1460))
    for obj in reversed(placements):
        bpy.data.objects.remove(obj, do_unlink=True)


def library_model(relative, library):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(ASSETS / f'{relative}.glb'))
    imported = set(bpy.data.objects) - before
    for obj in imported:
        obj.hide_render = True
        if obj.type != 'MESH':
            continue
        for slot in obj.material_slots:
            name = slot.material.name.split('.', 1)[0]
            if name in library:
                slot.material = ao.mat(name)
    roots = [obj for obj in imported if obj.parent is None]
    if len(roots) != 1:
        raise ValueError(f'Expected one root in {relative}, got {len(roots)}')
    return roots[0]


def preview_screens():
    material = ao.mat('M_screen')
    tree = material.node_tree
    size = 384
    img = np.zeros((208, size, 4), dtype=np.float32)
    img[:, :, 3] = 1

    def fill(x, y, width, height, color):
        img[y:y + height, x:x + width, :3] = ao.hex_rgb(color)

    fill(0, 0, size, 208, '#202C3E')
    fill(0, 185, size, 23, '#405569')
    fill(13, 12, 83, 160, '#324356')
    fill(106, 12, 264, 159, '#25364A')
    rng = random.Random(917)
    for i in range(12):
        y = 152 - 11 * i
        fill(143 + 12 * (i % 3), y, rng.randint(27, 99), 2,
             ('#E1EFF5', '#83BCBB', '#D9AC75')[i % 3])
        fill(254, y, rng.randint(24, 85), 2, '#9EBAC6')
    for i in range(7):
        fill(23, 146 - 17 * i, 53 - i % 3 * 9, 3, '#839BA8')
    for i in range(3):
        fill(12 + i * 11, 194, 5, 5, ('#E0A685', '#F4D78D', '#92BEA9')[i])
    image = bpy.data.images.new('Procedural preview dashboard', size, 208, alpha=False, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    image.pixels.foreach_set(img.ravel())
    texture = tree.nodes.new('ShaderNodeTexImage')
    texture.image = image
    bsdf = tree.nodes.get('Principled BSDF')
    for socket in ('Base Color', 'Emission Color'):
        tree.links.new(texture.outputs['Color'], bsdf.inputs[socket])
    bsdf.inputs['Emission Strength'].default_value = .54


def point_light(name, position, watts, color, radius):
    light = bpy.data.lights.new(name, 'POINT')
    light.energy, light.color, light.shadow_soft_size = watts, color, radius
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position


def add_bloom(scene):
    tree = bpy.data.node_groups.new('Restrained practical light bloom', 'CompositorNodeTree')
    scene.compositing_node_group = tree
    tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    render = tree.nodes.new('CompositorNodeRLayers')
    glare = tree.nodes.new('CompositorNodeGlare')
    glare.inputs['Type'].default_value = 'Fog Glow'
    glare.inputs['Threshold'].default_value = 1.16
    glare.inputs['Strength'].default_value = .31
    glare.inputs['Size'].default_value = .26
    output = tree.nodes.new('NodeGroupOutput')
    tree.links.new(render.outputs['Image'], glare.inputs['Image'])
    tree.links.new(glare.outputs['Image'], output.inputs['Image'])


def render_night():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 44
    scene.cycles.seed = 15
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 7
    scene.cycles.transparent_max_bounces = 9
    scene.render.resolution_x, scene.render.resolution_y = 1680, 1300
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = .28
    world = bpy.data.worlds.new('Late blue hour')
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get('Background')
    background.inputs['Color'].default_value = (.097, .142, .230, 1)
    background.inputs['Strength'].default_value = .29

    target = Vector((0, .20, 2.21))
    data = bpy.data.cameras.new('Night Studio isometric')
    data.type, data.ortho_scale = 'ORTHO', 13.55
    camera = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(camera)
    camera.location = target + VIEW * 36
    camera.rotation_euler = (-VIEW).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera
    add_bloom(scene)
    scene.render.filepath = str(ASSETS / '_preview/studio-vignette.png')
    bpy.ops.render.render(write_still=True)


def vignette(models, library):
    reused = {
        'stairs_wood': 'env', 'railing_glass_1m': 'env', 'column_steel': 'env',
        'mezzanine_frame': 'env', 'chair_office': 'furniture',
        'server_rack': 'furniture', 'meeting_table_8': 'furniture', 'plant_small': 'furniture',
        'sofa_3': 'furniture', 'coffee_table': 'furniture', 'keyboard': 'furniture', 'mug': 'furniture',
    }
    sources = {**models, **{name: library_model(f'{group}/{name}', library)
                           for name, group in reused.items()}}

    def add(name, x, y, z=.30, yaw=0, scale=1):
        return place(sources[name], (x, y, z), yaw, scale)

    for col in range(8):
        for row in range(6):
            add('floor_wood_edge' if row == 0 else 'floor_wood_1x1', col - 3.5, row - 2.5, 0)
    for row in range(6):
        add('led_strip_1m', 4.002, row - 2.5, .184, math.pi / 2).rotation_euler.x = -math.pi / 2
    for x in (.5, 1.5, 2.5, 3.5):
        for y in (1.5, 2.5):
            add('floor_wood_edge' if y == 1.5 else 'floor_wood_1x1', x, y, 3.40)
            add('mezzanine_frame', x, y, 3.31)
    for x in (.5, 1.5, 2.5):
        add('railing_glass_1m', x, 1.029, 3.70)
    add('railing_glass_1m', .031, 1.53, 3.70, math.pi / 2)
    add('railing_glass_1m', .031, 2.53, 3.70, math.pi / 2)
    add('column_steel', .095, 1.13)
    add('column_steel', 3.91, 1.15)
    add('stairs_wood', 3.35, -.875, .30, scale=(.65, .75, 1))
    for n in range(1, 18):
        z = .30 + n * 3.4 / 18 - .082
        y = -2.75 + (n - 1) * 3.75 / 18 + .038
        add('led_strip_1m', 3.35, y, z, scale=.70)

    add('wall_logo_panel', -2.711, 2.899, scale=(.858, 1, 1))
    add('wall_charcoal_1m', -1.212, 2.925, scale=(.424, 1, 1))
    for x, key in ((-.5, 'wall_slat_1m'), (.5, 'wall_window_tall_1m'), (1.5, 'wall_charcoal_1m'),
                   (2.5, 'wall_window_tall_1m'), (3.5, 'wall_slat_1m')):
        add(key, x, 2.925)
    for x, key in ((.5, 'wall_slat_1m'), (1.5, 'wall_window_tall_1m'),
                   (2.5, 'wall_window_tall_1m'), (3.5, 'wall_slat_1m')):
        add(key, x, 2.925, 3.70)
    for y in (-2.5, -1.5, -.5, .5, 1.5, 2.5):
        key = 'wall_slat_1m' if y == 2.5 else 'wall_window_tall_1m'
        add(key, -3.925, y, yaw=math.pi / 2)
    add('city_night', -4.055, -.29, .35, math.pi / 2, .127)
    add('city_night', 1.97, 3.071, .42, scale=.091)
    add('city_night', 2.14, 3.071, 3.83, scale=.091)
    box('Matte preview stage', (65, 65, .025), (0, 0, -.026), 'M_rubber')

    add('bookshelf_low', -2.65, 2.563)
    add('bookshelf_tall', -3.54, 1.88, yaw=math.pi / 2)
    add('plant_small', -2.95, 2.52, 1.20, scale=1.30)
    add('plant_small', -2.04, 2.52, 1.20)
    add('glass_board', -.75, 1.01, yaw=.25)
    add('server_rack', -3.34, .93, yaw=math.pi / 2)
    add('rug_large', -2.39, -1.64)
    add('sofa_3', -3.31, -1.60, .32, math.pi / 2)
    add('armchair', -2.41, -.60, .32, -.17)
    add('coffee_table', -2.28, -1.72, .32, math.pi / 2)
    add('mug', -2.3, -1.70, .70)
    add('globe_lamp', -3.58, -2.64)
    add('plant_tall', -3.56, -.32)
    add('plant_tall', .42, 2.47, scale=.90)
    add('plant_hanging', -3.54, -.06, 2.04)
    add('plant_hanging', .37, 2.60, 5.53)
    add('plant_small', -3.51, 1.88, 2.70, scale=1.12)
    for x, y in ((-.60, .21), (1.34, -1.15)):
        add('desk_pod', x, y)
        add('chair_office', x - .05, y - .65, yaw=math.pi - .08)
        add('keyboard', x - .16, y - .229, 1.050)
        add('mug', x - .70, y - .247, 1.050)
        point_light('Task lamp pool', (x + .738, y + .043, 1.238), 10, (1.0, .57, .24), .12)
    for x in (-3.77, -.85):
        add('wall_sconce', x, 2.73, 2.66)
        point_light('Downward wall wash', (x, 2.492, 2.69), 17, (1.0, .53, .22), .13)
    add('wall_sconce', 3.65, 2.79, 6.05)
    point_light('Meeting wall wash', (3.65, 2.61, 6.08), 24, (1.0, .58, .27), .14)
    add('rug_round', 1.97, 1.98, 3.70, scale=.93)
    add('meeting_table_8', 1.96, 1.99, 3.72, scale=.83)
    for x, y, yaw in ((1.43, 2.63, 0), (2.38, 2.63, 0), (.43, 1.94, math.pi / 2),
                      (2.88, 2.45, -.58)):
        add('chair_office', x, y, 3.72, yaw, .72)
    add('plant_small', 1.94, 2.00, 4.35)
    add('plant_tall', 3.66, 2.59, 3.70, scale=.85)
    add('glass_board', .46, 2.68, 3.70, -.17, .73)
    add('pendant_ring', 1.98, 1.96, 6.19)
    box('Preview ceiling beam', (.065, 1.18, .070), (1.98, 2.49, 6.222), BLACK, .006)
    point_light('Pendant table light', (1.99, 1.98, 5.48), 73, (1.0, .62, .29), .50)
    point_light('Globe pool', (-3.58, -2.64, 1.58), 17, (1.0, .57, .24), .24)
    point_light('Review blue reflection', (-.71, .80, 1.56), 10, (.28, .66, 1.0), .36)
    point_light('Lower bookshelf bounce', (-2.48, 2.32, 1.10), 13, (1.0, .53, .19), .33)
    point_light('Tall bookshelf bounce', (-3.28, 1.84, 1.78), 13, (1.0, .59, .25), .29)
    pbr.area_light('Warm architectural fill', Vector((-.7, .35, .6)), (1, -3.7, 6.8),
                   415, (1.0, .78, .57), 6.1)
    pbr.area_light('Front soft fill', Vector((0, 0, 1.2)), (5.2, -6.2, 3.0),
                   205, (.76, .83, 1.0), 7.5)
    pbr.area_light('Moonlight on wall rims', Vector((.2, 1.8, 3.4)), (-5.5, 5.6, 4.4),
                   585, (.43, .57, 1.0), 7.0)
    pbr.area_light('Steplight and fascia bounce', Vector((3.35, -.7, 1.1)), (1, -2.3, 2.9),
                   66, (1.0, .51, .22), 3.3)
    preview_screens()
    for key, opacity in (('M_glass', .065), ('M_glass_smoked', .32)):
        glass = ao.mat(key).node_tree.nodes.get('Principled BSDF')
        glass.inputs['Alpha'].default_value = opacity
        glass.inputs['Specular IOR Level'].default_value = .21
    city = ao.mat(CITY).node_tree.nodes.get('Principled BSDF')
    city.inputs['Emission Strength'].default_value = .28
    status = ao.mat('M_status').node_tree.nodes.get('Principled BSDF')
    status.inputs['Emission Strength'].default_value = 1.25
    render_night()


def main():
    ao.reset_scene()
    library = write_materials()
    models = build_models()
    show_materials(library, (name for name in library if name in ao.PALETTE))
    for source in models.values():
        for obj in (source, *source.children_recursive):
            obj.hide_render = True
    gallery(models)
    vignette(models, library)


if __name__ == '__main__':
    ao.run(main)
