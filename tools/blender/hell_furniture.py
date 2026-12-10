"""Build Hell Mode furniture in metres. Front is Blender -Y (glTF +Z)."""

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao
import hell_palette


BATCH = 'hell/furniture'
STONE = 'H_basalt'
DARK = 'H_basalt_dark'
CRACKED = 'H_cracked_stone'
OBSIDIAN = 'H_obsidian'
IRON = 'H_iron_rust'
GOLD = 'H_gold_trim'
COPPER = 'H_copper'
BONE = 'H_bone'
PAPER = 'H_paper_old'
RED = 'H_cloth_red'
LAVA = 'LAVA_flow'
EMBER = 'EMBER_glow'


def material(name):
    if name in ao.PALETTE:
        return ao.mat(name)
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    color = (*ao.hex_rgb({LAVA: '#FF5A1F', EMBER: '#FF3B1F'}[name]), 1)
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    bsdf = result.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Emission Color'].default_value = color
    bsdf.inputs['Emission Strength'].default_value = 2
    return result


def mesh(name, vertices, faces, materials, indices=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    for key in materials:
        data.materials.append(material(key))
    if indices:
        for face, index in zip(data.polygons, indices):
            face.material_index = index
    return obj


def rings(name, sections, materials, bands=None, caps=(True, True)):
    """Bridge matching polygons. A final single point makes a closed, faceted spike."""
    count = len(sections[0])
    vertices = [point for section in sections for point in section]
    faces, indices = [], []
    bands = bands or [0] * (len(sections) - 1)
    for layer, upper in enumerate(sections[1:]):
        low = layer * count
        high = low + count
        for i in range(count):
            j = (i + 1) % count
            face = (low + i, low + j, high) if len(upper) == 1 else (low + i, low + j, high + j, high + i)
            faces.append(face)
            indices.append(bands[layer])
    if caps[0]:
        faces.append(tuple(reversed(range(count))))
        indices.append(0)
    if caps[1] and len(sections[-1]) > 1:
        faces.append(tuple(range(len(vertices) - count, len(vertices))))
        indices.append(0)
    obj = mesh(name, vertices, faces, materials, indices)
    if all(caps):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(obj.data)
        bm.free()
    return obj


def clipped(w, d, cut):
    x, y = w / 2, d / 2
    return [(-x + cut, -y), (x - cut, -y), (x, -y + cut), (x, y - cut),
            (x - cut, y), (-x + cut, y), (-x, y - cut), (-x, -y + cut)]


def rect(w, d):
    return [(-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2)]


def slab(name, outline, z0, z1, materials, inset=.96, band=0):
    sections = [[(x * scale, y * scale, z) for x, y in outline]
                for z, scale in ((z0, inset), (z0 + .01, 1), (z1 - .009, 1), (z1, inset))]
    return rings(name, sections, materials, [0, band, 0])


def plate(name, shape, front, back, mat):
    return rings(name, [[(x, y, z) for x, z in shape] for y in (front, back)], [mat])


def block(name, size, center, mat, bevel=.006):
    obj = ao.box(name, size, center, mat, bevel=bevel, segments=1)
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def taper(name, mat, base, top, lower, upper):
    sections = [[(x + center[0], y + center[1], center[2]) for x, y in rect(*size)]
                for center, size in ((base, lower), (top, upper))]
    return rings(name, sections, [mat])


def spike(name, mat, base, tip, width, depth=None):
    x, y, z = base
    dx, dy, dz = (tip[i] - base[i] for i in range(3))
    depth = width if depth is None else depth
    sections = [[(x + a, y + b, z) for a, b in rect(width, depth)],
                [(x + .26*dx + a, y + .26*dy + b, z + .45*dz)
                 for a, b in rect(.65*width, .65*depth)],
                [tip]]
    return rings(name, sections, [mat])


def scroll(name, center, length, radius, sides=6, tie=False, yaw=0):
    rod = ao.cylinder(name, radius, length, center, PAPER, verts=sides)
    rod.rotation_euler = (0, math.pi / 2, yaw)
    parts = [rod]
    if tie:
        band = ao.cylinder('waxed scroll tie', radius * 1.055, length * .12, center, RED, verts=sides)
        band.rotation_euler = rod.rotation_euler
        parts.append(band)
    return parts


def stone_legs(x, height, wide, deep):
    parts = []
    for side in (-1, 1):
        cx = side * x
        shapes = [clipped(wide * scale, deep * scale, .05 * scale) for scale in (.9, 1, .66, .73)]
        parts.append(rings('hewn basalt pedestal', [
            [(cx + dx + u, v + dy, z) for u, v in shape]
            for shape, (dx, dy, z) in zip(shapes, ((0, 0, 0), (0, 0, .065),
                                                   (-side*.047, .04, height-.07), (-side*.03, .04, height)))
        ], [CRACKED, DARK, STONE], [1, 0, 2]))
    return parts


def desk_obsidian():
    outline = [(-.80, -.24), (-.67, -.39), (-.22, -.38), (.42, -.40),
               (.76, -.32), (.80, .26), (.63, .40), (-.59, .37), (-.76, .28)]
    parts = stone_legs(.52, .625, .38, .56)
    parts.append(slab('asymmetric obsidian slab', outline, .62, .75, [OBSIDIAN, DARK], .955, 1))
    for x, y, tip in ((-.68, .26, (-.74, .29, .935)), (.66, .275, (.73, .28, 1.0))):
        parts.append(spike('rear corner fang', OBSIDIAN, (x, y, .744), tip, .11, .12))
    return parts, []


def chair_spiked():
    parts = [slab('hammered iron seat', clipped(.52, .51, .045), .402, .48, [IRON, DARK], .96, 1)]
    for x in (-1, 1):
        for y in (-1, 1):
            parts.append(taper('splayed foot', IRON, (.248*x, .235*y, 0),
                               (.195*x, .181*y, .419), (.052, .055), (.069, .069)))
    back = [(-.235, .42), (.235, .42), (.278, 1.18), (.218, 1.30), (.073, 1.26),
            (0, 1.353), (-.073, 1.26), (-.209, 1.31), (-.277, 1.18)]
    parts.append(plate('scalloped iron back', back, .187, .26, IRON))
    crest = [(0, .64), (.14, 1.055), (.078, 1.196), (0, 1.152),
             (-.078, 1.196), (-.14, 1.055)]
    parts.append(plate('raised back shield', crest, .167, .193, DARK))
    for side in (-1, 1):
        parts.append(spike('outer chair spike', IRON, (side*.202, .224, 1.255),
                           (side*.255, .255, 1.46 if side < 0 else 1.49), .095))
    parts.append(spike('central chair spike', IRON, (0, .224, 1.31), (.016, .24, 1.55), .107))
    return parts, []


def vertical_detail(name, points, y, mat):
    # Points are counterclockwise as seen from the front (+Z in glTF).
    obj = mesh(name, [(x, y, z) for x, z in points], [tuple(range(len(points)))], [mat])
    return obj


def skull_face(x, y, z, scale):
    parts = []
    eyes = [(-.120, .035), (-.096, .012), (-.037, .015), (-.025, .058),
            (-.059, .086), (-.102, .089), (-.129, .06)]
    for side in (-1, 1):
        points = [(dx, dz) for dx, dz in eyes] if side < 0 else [(-dx, dz) for dx, dz in reversed(eyes)]
        parts.append(vertical_detail('eye socket', [(x + dx*scale, z + dz*scale) for dx, dz in points], y, OBSIDIAN))
    features = [('nose notch', [(-.018, -.011), (.018, -.011), (0, .022)]),
                ('tooth gap', [(-.027, -.09), (-.015, -.09), (-.015, -.057), (-.027, -.055)]),
                ('tooth gap', [(.015, -.09), (.027, -.09), (.027, -.055), (.015, -.057)])]
    for name, points in features:
        parts.append(vertical_detail(name, [(x + dx*scale, z + dz*scale) for dx, dz in points], y, OBSIDIAN))
    return parts


def throne_yama():
    parts = [
        slab('stone footing', clipped(1.30, .91, .105), 0, .15, [DARK, STONE], .945, 1),
        slab('solid stone seat', clipped(1.27, .85, .085), .125, .48, [STONE, CRACKED], .965, 1),
    ]
    crown = [(-.59, .30), (.59, .30), (.63, 1.76), (.54, 1.98),
             (.29, 2.085), (0, 2.40), (-.29, 2.085), (-.54, 1.98), (-.63, 1.76)]
    # The crown is a ridge in side view too, so the point reads clearly from the room camera.
    front = [(x*.92, .170, .39 + (z-.39)*.94) for x, z in crown]
    ridge = [(x, .280, z) for x, z in crown]
    rear = [(x*.93, .485, .39 + (z-.39)*.93) for x, z in crown]
    parts.append(rings('faceted basalt crown', [front, ridge, rear], [DARK, OBSIDIAN], [0, 1]))
    inset = [(-.43, .52), (.43, .52), (.47, 1.70), (.38, 1.88),
             (0, 2.135), (-.38, 1.88), (-.47, 1.70)]
    parts.append(plate('carved gold recess border', inset, .149, .175, GOLD))
    cloth = [(x*.948, .54 + (z-.54)*.966) for x, z in inset]
    parts.append(plate('taut red heraldic panel', cloth, .137, .155, RED))
    for side in (-1, 1):
        x = side*.633
        arm = [(x + u, v-.035) for u, v in clipped(.255, .86, .082)]
        parts.append(slab('carved arm', arm, .47, .748, [STONE, DARK], .935, 1))
        parts.append(slab('arm cap', [(x+u, v-.035) for u, v in clipped(.265, .87, .08)],
                          .739, .804, [OBSIDIAN, GOLD], .96, 1))
        parts.append(taper('side obelisk', STONE, (x, .315, .425), (side*.644, .341, 1.82),
                           (.238, .34), (.205, .227)))
        parts.append(spike('obelisk spear', OBSIDIAN, (side*.644, .341, 1.79),
                           (side*.704, .378, 2.29), .205, .225))
        parts.append(taper('front gold inlay', GOLD, (x, .148, .745), (side*.644, .214, 1.79),
                           (.035, .021), (.038, .026)))
    skull = [(-.08, -.153), (.08, -.153), (.104, -.105), (.175, -.057), (.186, .04),
             (.143, .121), (.075, .157), (-.075, .157), (-.143, .121), (-.186, .04),
             (-.175, -.057), (-.104, -.105)]
    parts.append(rings('carved cartoon skull', [
        [(x*scale, y, 1.69+z*scale) for x, z in skull]
        for y, scale in ((.148, .84), (.073, 1.19), (.017, 1.03))
    ], [BONE]))
    parts.extend(skull_face(0, .016, 1.69, 1))
    parts.append(spike('diadem point', GOLD, (0, .167, 2.06), (0, .206, 2.214), .092, .06))
    return parts, []


def crt_parts(location=(0, 0, 0), yaw=0, scale=1):
    outlines = [clipped(w, h, cut) for w, h, cut in (
        (.369, .271, .048), (.50, .329, .041), (.478, .313, .035), (.388, .231, .022))]
    # Open at the front. The recessed array of pixels gets its own mesh and normalized UVs.
    case = rings('bevelled CRT shell', [
        [(x, y, z+.282) for x, z in outline]
        for outline, y in zip(outlines, (.166, -.116, -.168, -.157))
    ], [OBSIDIAN, IRON, DARK], [0, 1, 2], caps=(True, False))
    foot = rings('cast iron foot and neck', [
        [(x, y+.028, z) for x, y in rect(w, d)]
        for w, d, z in ((.279, .243, 0), (.284, .251, .025), (.103, .095, .135))
    ], [IRON])
    parts = [case, foot]
    for side in (-1, 1):
        parts.append(spike('CRT horn', OBSIDIAN, (side*.183, -.084, .424),
                           (side*.249, -.062, .552 if side > 0 else .537), .083, .077))
    for z in (.31, .343, .376):
        parts.append(mesh('CRT rear vent', [(x, .1663, z+dz) for x, dz in rect(.183, .010)],
                          [(3, 2, 1, 0)], [IRON]))
    outline = outlines[-1]
    # The clipped corners match the bezel, with UVs across the full active display.
    display = [(x, -.157, z+.282) for x, z in outline]
    uv = [(x/.388+.5, z/.231+.5) for x, z in outline]
    transform = Matrix.Translation(Vector(location)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(scale, 4)
    for obj in parts:
        obj.data.transform(transform)
    return parts, ([tuple(transform @ Vector(point)) for point in display], uv)


def screen_mesh(displays):
    vertices, faces, uvs = [], [], []
    for points, uv in displays:
        faces.append(tuple(range(len(vertices), len(vertices) + len(points))))
        vertices.extend(points)
        uvs.extend(uv)
    obj = mesh('screen', vertices, faces, ['M_screen'])
    layer = obj.data.uv_layers.new(name='UVMap')
    for loop, uv in zip(layer.data, uvs):
        loop.uv = uv
    return obj


def monitor_crt_hell():
    parts, display = crt_parts()
    return parts, [display]


def desk_yama():
    outline = [(-1.05, -.27), (-.91, -.40), (.89, -.40), (1.05, -.27),
               (1.05, .28), (.92, .40), (-.91, .40), (-1.05, .27)]
    parts = stone_legs(.72, .655, .48, .64)
    parts.append(slab('gold-banded obsidian worktop', outline, .647, .80, [OBSIDIAN, GOLD], .967, 1))
    displays = []
    for side in (-1, 1):
        crt, display = crt_parts((side*.406, .105, .80), -side*.17, .83)
        parts.extend(crt)
        displays.append(display)
    parts.extend(scroll('judgement scroll', (-.708, -.211, .844), .465, .044, tie=True, yaw=-.17))
    parts.append(rings('cast gold stamp', [
        [(x+.788, y-.22, z) for x, y in clipped(w, d, cut)[::2]]
        for w, d, cut, z in ((.17, .13, .026, .80), (.17, .13, .026, .83),
                             (.072, .068, .015, .891), (.101, .091, .016, .955))
    ], [GOLD, DARK], [1, 0, 0]))
    return parts, displays


def altar_meeting():
    parts = stone_legs(1.057, .62, .77, 1.10)
    parts.append(block('stone channel bed', (3.29, .89, .12), (0, 0, .628), CRACKED, bevel=.01))
    inside = [(-1.65, .132), (-1.17, .111), (-.79, .158), (-.25, .12),
              (.29, .157), (.79, .117), (1.21, .154), (1.66, .122)]
    outside = [(1.80, .458), (1.66, .636), (1.36, .700), (.45, .681), (-.38, .700),
               (-1.48, .637), (-1.80, .474)]
    for side in (-1, 1):
        outline = [(x, y*side) for x, y in inside + outside]
        if side < 0:
            outline.reverse()
        parts.append(slab('cleaved channel rim', outline, .649, .8, [OBSIDIAN, DARK], .985, 1))
    lava_points = [(x, -y-.018, .715) for x, y in inside] + [(x, y+.018, .715) for x, y in reversed(inside)]
    parts.append(mesh('molten meeting channel', lava_points, [tuple(range(len(lava_points)))], [LAVA]))
    for side in (-1, 1):
        for x in (-1.34, 0, 1.34):
            outline = [(x-.083, side*.44), (x, side*.38), (x+.083, side*.44), (x, side*.489)]
            if side < 0:
                outline.reverse()
            parts.append(mesh('pressed copper lozenge', [(px, py, .8007) for px, py in outline], [(0, 1, 2, 3)], [COPPER]))
    return parts, []


def pipe(name, path, radius, mat):
    points = [Vector(point) for point in path]
    sections = []
    for i, point in enumerate(points):
        tangent = (points[min(i+1, len(points)-1)] - points[max(i-1, 0)]).normalized()
        side = tangent.cross(Vector((0, 1, 0))).normalized()
        sections.append([tuple(point + radius*(side*math.cos(angle) + Vector((0, 1, 0))*math.sin(angle)))
                         for angle in (0, math.tau/6, math.tau/3, math.pi, 2*math.tau/3, 5*math.tau/6)])
    return rings(name, sections, [mat])


def furnace_server():
    parts = [
        slab('stone furnace foot', clipped(.8, 1.0, .083), 0, .176, [DARK, STONE], .962, 1),
        slab('basalt pressure vessel', clipped(.695, .786, .092), .163, 1.867, [CRACKED, STONE], .95, 1),
        slab('bevelled roof', clipped(.780, .931, .089), 1.798, 1.984, [DARK, IRON], .955, 1),
        block('inner furnace door', (.584, .060, 1.495), (0, -.373, .991), OBSIDIAN, bevel=.012),
    ]
    for side in (-1, 1):
        parts.append(taper('iron door jamb', IRON, (side*.297, -.415, .177),
                           (side*.265, -.398, 1.824), (.114, .15), (.086, .118)))
        parts.append(spike('roof talon', OBSIDIAN, (side*.26, -.28, 1.959),
                           (side*.34, -.306, 2.16 if side < 0 else 2.20), .148))
    parts.append(spike('exhaust fang', IRON, (0, .206, 1.970), (.023, .265, 2.134), .136))
    for row in range(5):
        z = .375 + row * .282
        parts.append(taper('forged vent brow', IRON, (0, -.440, z+.085), (0, -.440, z+.167),
                           (.492, .104), (.468, .072)))
        aperture = [(-.212, z-.022), (-.166, z-.061), (.165, z-.061), (.211, z-.017),
                    (.179, z+.040), (-.174, z+.040)]
        parts.append(vertical_detail('ember slit', aperture, -.407, EMBER))
        for side in (-1, 1):
            x = side*.174
            parts.append(vertical_detail('grill tooth', [(x-.025, z+.049), (x+.035, z-.026),
                                                         (x+.048, z+.049)], -.421, DARK))
    for y in (-.128, .20):
        parts.append(pipe('bent iron exhaust', [(.305, y, .26), (.362, y, .35), (.369, y, .47),
                                                (.369, y, 1.56), (.353, y, 1.68), (.281, y, 1.75)],
                          .031, IRON))
    return parts, []


def storage_cage_shelf():
    parts = []
    for x in (-.566, .566):
        for y in (-.175, .175):
            parts.append(taper('wrought corner upright', IRON, (x, y, 0), (x*.985, y, 1.874),
                               (.068, .05), (.05, .05)))
    for x in (-.56, .56):
        parts.append(spike('cage finial', IRON, (x, -.164, 1.86), (x*1.03, -.17, 2.0), .070, .065))
    for z in (.10, .677, 1.253, 1.825):
        parts.append(block('iron tray', (1.16, .386, .047), (0, 0, z), IRON, bevel=0))
    for i, z in enumerate((.174, .751, 1.328)):
        parts.extend(scroll('rolled case file', (-.252 if i != 1 else .231, -.037, z),
                            .56, .061, sides=4, yaw=(i-1)*.18))
    for side in (-1, 0, 1):
        parts.append(taper('slanted iron cage bar', IRON, (side*.437, -.171, .103),
                           (side*.364+.028, -.171, 1.826), (.027, .025), (.022, .022)))
    return parts, []


def scroll_niche():
    parts = []
    arch = [(-.5, 0), (.5, 0), (.5, 1.19), (.353, 1.415), (0, 1.60),
            (-.348, 1.413), (-.5, 1.19)]
    opening = [(-.349, .155), (.349, .155), (.349, 1.14), (.261, 1.284),
               (0, 1.426), (-.26, 1.281), (-.349, 1.14)]
    parts.append(rings('pointed stone archive recess', [
        [(x, y, z) for x, z in profile] for profile, y in (
            (arch, .20), (arch, -.2), (opening, -.2), (opening, .142))
    ], [CRACKED, STONE, DARK], [1, 0, 2]))
    parts.append(block('worn stone shelf', (.733, .342, .069), (0, -.01, .665), STONE, bevel=0))
    parts.extend(scroll('lower parchment', (.052, -.051, .237), .416, .074, sides=5, yaw=-.09))
    parts.extend(scroll('upper parchment', (-.091, -.053, .771), .401, .074, sides=5, yaw=.24))
    return parts, []


def keyboard_bone():
    parts = [rings('cast bone keyboard', [
        [(x, y, z + slope*y) for x, y in clipped(w, d, .027)]
        for w, d, z, slope in ((.44, .175, 0, 0), (.435, .170, .017, 0), (.416, .158, .035, .10))
    ], [BONE, IRON], [1, 0])]
    for y in (.019, .054):
        for column in range(10):
            x = (column - 4.5)*.035
            parts.append(mesh('keycap', [(x+a, y+b, .038 + .10*(y+b)) for a, b in rect(.025, .021)],
                              [(0, 1, 2, 3)], [IRON]))
    parts.append(block('space bar', (.198, .024, .009), (0, -.041, .032), IRON, bevel=0))
    for x in (-.138, .139):
        parts.append(block('modifier key', (.052, .022, .009), (x, -.041, .032), IRON, bevel=0))
    return parts, []


def paper_stack():
    parts = []
    for i, (x, y, yaw) in enumerate(((-.012, 0, -.11), (.021, -.013, .10), (-.012, .01, -.13),
                                    (.036, -.019, .14), (.029, .001, .21), (.048, .004, .28))):
        obj = block('uneven parchment folio', (.303, .231, .038), (x, y, .019+i*.046), PAPER, bevel=0)
        obj.rotation_euler = (0, i*.025, yaw)
        parts.append(obj)
    for i, (x, y, yaw) in enumerate(((-.005, 0, 0), (.015, .012, -.11),
                                    (.032, -.007, .06), (.03, .008, .16))):
        obj = block('shadow between leaves', (.253, .182, .023), (x, y, .040+i*.046), DARK, bevel=0)
        obj.rotation_euler.z = yaw
        parts.append(obj)
    return parts, []


def mug_skull():
    # Flat forward planes carry the eyes, leaving the lip open and the bowl hollow.
    profile = [(-.056, -.0645), (.056, -.0645), (.079, -.005),
               (.044, .0645), (-.044, .0645), (-.079, -.005)]
    parts = [rings('hollow bone cup', [
        [(x*w, y*d, z) for x, y in profile]
        for w, d, z in ((.73, .74, 0), (1, 1, .051), (1, 1, .126), (.84, .82, .126), (.73, .73, .027))
    ], [BONE, DARK], [0, 0, 0, 1])]
    parts.extend(skull_face(0, -.0647, .064, .35))
    handle = [(.071, .041), (.111, .037), (.133, .074), (.113, .102), (.070, .096)]
    parts.append(rings('open cast iron handle', [
        [(.097+(x-.097)*scale, y, .070+(z-.070)*scale) for x, z in outline]
        for outline, y, scale in ((handle, -.014, .56), (handle, -.014, 1),
                                  (handle, .017, 1), (handle, .017, .56), (handle, -.014, .56))
    ], [IRON], caps=(False, False)))
    return parts, []


ASSETS = {
    'desk_obsidian': (desk_obsidian, 350),
    'chair_spiked': (chair_spiked, 260),
    'throne_yama': (throne_yama, 900),
    'desk_yama': (desk_yama, 500),
    'altar_meeting': (altar_meeting, 700),
    'furnace_server': (furnace_server, 600),
    'storage_cage_shelf': (storage_cage_shelf, 300),
    'scroll_niche': (scroll_niche, 300),
    'monitor_crt_hell': (monitor_crt_hell, 120),
    'keyboard_bone': (keyboard_bone, 120),
    'paper_stack': (paper_stack, 120),
    'mug_skull': (mug_skull, 120),
}


def build(name, builder):
    parts, displays = builder()
    bpy.context.view_layer.update()
    for obj in parts:
        ao.world_uv(obj)
    points = [obj.matrix_world @ v.co for obj in parts for v in obj.data.vertices]
    pivot = Vector(((min(p.x for p in points)+max(p.x for p in points))/2,
                    (min(p.y for p in points)+max(p.y for p in points))/2, min(p.z for p in points)))
    root = ao.join(parts, name)
    if displays:
        screen = screen_mesh(displays)
        screen.parent = root
        screen.location = -pivot
        # Object names are unique in Blender. Export this asset before building the next screen.
        assert screen.name == 'screen'
    bpy.context.view_layer.update()
    return root


def preview_set(name, models, placements, target, scale, size):
    copies = []
    for asset, center, yaw in placements:
        src = models[asset]
        root = src.copy()
        bpy.context.scene.collection.objects.link(root)
        root.hide_render = False
        root.location = center
        root.rotation_euler.z = yaw
        copies.append(root)
        for child in src.children:
            detail = child.copy()
            bpy.context.scene.collection.objects.link(detail)
            detail.parent = root
            detail.hide_render = False
            copies.append(detail)
    ao.preview('hell-B', name, target=target, ortho_scale=scale, res=size)
    for obj in reversed(copies):
        bpy.data.objects.remove(obj, do_unlink=True)


def previews(models):
    for obj in bpy.context.scene.objects:
        obj.hide_render = True
    scene = bpy.context.scene
    scene.view_settings.view_transform = 'AgX'
    # Use the runtime finish for the contact sheets while keeping the exported GLBs texture-free.
    with open(os.path.join(ao.ASSETS, 'hell', 'materials.json'), encoding='utf-8') as file:
        finish = json.load(file)
    for mat in bpy.data.materials:
        if mat.name not in finish:
            continue
        spec = finish[mat.name]
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        uv = nodes.new('ShaderNodeTexCoord')
        tile = nodes.new('ShaderNodeVectorMath')
        tile.operation = 'SCALE'
        tile.inputs['Scale'].default_value = 1/spec['tile']
        links.new(uv.outputs['UV'], tile.inputs[0])
        bsdf = nodes.get('Principled BSDF')
        for key, socket in (('albedo', 'Base Color'), ('rough', 'Roughness'), ('emissive', 'Emission Color')):
            if key not in spec['maps']:
                continue
            tex = nodes.new('ShaderNodeTexImage')
            tex.image = bpy.data.images.load(os.path.join(ao.ASSETS, spec['maps'][key]), check_existing=True)
            if key == 'rough':
                tex.image.colorspace_settings.name = 'Non-Color'
            if key == 'emissive':
                bsdf.inputs['Emission Strength'].default_value = .8
            links.new(tile.outputs['Vector'], tex.inputs['Vector'])
            links.new(tex.outputs['Color'], bsdf.inputs[socket])
    # A soft side fill reveals stone facets, rusty pipes and the teeth against the dark palette.
    lamp = bpy.data.lights.new('warm rim fill', 'AREA')
    lamp.energy = 520
    lamp.shape = 'DISK'
    lamp.size = 7
    lamp.color = (1.0, .72, .55)
    fill = bpy.data.objects.new(lamp.name, lamp)
    scene.collection.objects.link(fill)
    fill.location = (4, 3, 5.6)
    fill.rotation_euler = (-fill.location).to_track_quat('-Z', 'Y').to_euler()

    layout = [
        ('throne_yama', -3.70, -2.16, 0), ('furnace_server', -1.31, -2.27, 0),
        ('storage_cage_shelf', 1.01, -2.31, 0), ('scroll_niche', 3.55, -2.21, 0),
        ('desk_obsidian', -3.62, 1.16, .04), ('chair_spiked', -1.70, .78, 0),
        ('desk_yama', .30, 1.18, .10), ('altar_meeting', 3.12, .88, .10),
        ('monitor_crt_hell', -2.52, 3.54, 0), ('keyboard_bone', -.94, 3.54, .21),
        ('paper_stack', .73, 3.54, .12), ('mug_skull', 2.16, 3.54, 0),
    ]
    all_items = [(name, ((h+v)/math.sqrt(2), (h-v)/math.sqrt(2), 0), yaw) for name, h, v, yaw in layout]
    preview_set('all', models, all_items, (.09, .09, .81), 10.55, (1800, 1300))

    workstation = [
        ('desk_obsidian', (0, 0, 0), 0), ('chair_spiked', (0, -.764, 0), math.pi),
        ('monitor_crt_hell', (.335, .135, .75), -.31), ('keyboard_bone', (0, -.20, .75), 0),
        ('paper_stack', (-.49, .02, .750), .14), ('mug_skull', (.62, -.177, .750), .19),
    ]
    placements = []
    for x, y, yaw in ((-1.13, .56, -.08), (1.08, .08, -.12)):
        for asset, center, angle in workstation:
            offset = Matrix.Rotation(yaw, 3, 'Z') @ Vector(center)
            placements.append((asset, offset + Vector((x, y, 0)), angle + yaw))
    preview_set('workset', models, placements, (.02, -.22, .67), 4.65, (1550, 1150))
    preview_set('throne', models, [('throne_yama', (.314, .673, 0), -.436),
                                   ('desk_yama', (-.314, -.673, 0), math.pi-.436)],
                (0, -.11, 1.11), 4.4, (1510, 1250))
    preview_set('server', models, [('furnace_server', (0, 0, 0), 0)], (0, 0, 1.1), 2.95, (1100, 1250))


def main():
    ao.reset_scene()
    hell_palette.register()
    entries, models = [], {}
    for name, (builder, budget) in ASSETS.items():
        root = build(name, builder)
        count = ao.tris(root) + sum(ao.tris(obj) for obj in root.children)
        assert count <= budget, f'{name}: {count} triangles exceeds {budget}'
        entries.append(ao.export_glb([root], f'{BATCH}/{name}.glb'))
        for detail in root.children:
            detail.name = f'{name}_preview_display'
            detail.data.name = detail.name
        models[name] = root
    b07 = {'storage_cage_shelf', 'scroll_niche'}
    assert sum(ao.tris(models[name]) for name in b07) <= 300
    ao.write_manifest(BATCH, entries)
    previews(models)


if __name__ == '__main__':
    ao.run(main)
