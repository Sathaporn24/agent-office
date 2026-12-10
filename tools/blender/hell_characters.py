"""Build Hell accessories in the exported base rig's socket space."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ao_common as ao
from characters import FPS, SEAT_HEIGHT, SOCKETS, block, join_at_origin, outline
import hell_palette


BATCH = 'hell/characters'
GOLD, IRON, RED, PAPER = 'H_gold_trim', 'H_iron_rust', 'H_cloth_red', 'H_paper_old'
HAIR, TOP, TIE = 'C_hair', 'C_top', 'C_accent'
YAMA = dict(C_skin='#4F6B4A', C_top='#7A1010', C_bottom='#1A0D0D', C_eye='#FFCF6A',
            C_hair='#120C0C', C_shoe='#1A0D0D', C_accent='#D4A437')
WORKERS = (
    dict(C_skin='#C9B8A6', C_top='#D9D4C5', C_bottom='#2B2D33', C_hair='#2A2420',
         C_accent='#8E1B1B', C_eye='#1A1418', C_shoe='#1B1B1E'),
    dict(C_skin='#BFAE9C', C_top='#C9C3B2', C_bottom='#2B2D33', C_hair='#3A2A20',
         C_accent='#7C2020', C_eye='#1A1418', C_shoe='#1B1B1E'),
    dict(C_skin='#B39A83', C_top='#C2BFB5', C_bottom='#303138', C_hair='#302927',
         C_accent='#85232A', C_eye='#1A1418', C_shoe='#1B1B1E'),
)


def tint(material, colour):
    rgba = (*ao.hex_rgb(colour), 1)
    material.diffuse_color = rgba
    material.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = rgba


def mesh(parts, name, material, vertices, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    data.materials.append(ao.mat(material) if isinstance(material, str) else material)
    ao.world_uv(obj)
    parts.append(obj)


def rings(parts, name, material, loops, caps=True):
    sides = len(loops[0])
    faces = [tuple(range(sides)), tuple(range((len(loops) - 1) * sides, len(loops) * sides))]
    if not caps:
        faces = []
    for level in range(len(loops) - 1):
        start = level * sides
        for i in range(sides):
            a, b = start + i, start + (i + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    mesh(parts, name, material, [point for loop in loops for point in loop], faces)


def turned(parts, name, material, profile, sides=8, center=(0, 0)):
    rings(parts, name, material, [
        [(center[0] + radius * math.cos(a), center[1] + radius * math.sin(a), z)
         for a in (math.tau * i / sides + math.pi / sides for i in range(sides))]
        for z, radius in profile
    ])


def crown(parts):
    # Rolled rims alternate with recessed slopes so the tiers read from a distance.
    turned(parts, 'Octagonal chada', GOLD, [
        (-.047, .216), (-.035, .256), (.014, .264), (.026, .251), (.049, .205),
        (.059, .213), (.072, .211), (.134, .157),
        (.145, .169), (.217, .112), (.227, .125), (.296, .078),
        (.307, .092), (.377, .052), (.390, .061), (.465, .039), (.692, .004),
    ])
    for s in (-1, 1):
        finial = ((.185, -.060), (.250, -.081), (.302, -.022), (.353, .127), (.274, .080), (.219, .024))
        rings(parts, 'Winged ear finial', GOLD, [
            [(s*(.25 + (x-.25)*scale), y, .015 + (z-.015)*scale) for x, z in finial]
            for y, scale in ((-.041, .95), (-.094, 1), (-.112, .79))
        ])
    outline(parts, 'Diamond setting', GOLD, [(0, .123), (.066, .051), (0, -.016), (-.066, .051)],
            -.235, .04, bevel=0)
    mesh(parts, 'Ruby', 'H_gem', [(0, -.269, .111), (.052, -.268, .051), (0, -.274, -.004),
         (-.052, -.268, .051), (0, -.311, .051), (0, -.241, .051)],
         [(i, (i + 1) % 4, tip) for i in range(4) for tip in (4, 5)])


def robe(parts):
    block(parts, 'Mantle yoke', GOLD, (.44, .15, .078), (0, .027, .052), bevel=.012)
    for s in (-1, 1):
        def plate_row(sign, x, y, z, width, depth, lean):
            return [(sign * (x + dx), y + dy, z + lean * dx)
                    for dx, dy in ((-width, -depth*.63), (-width*.62, -depth), (width*.56, -depth),
                                   (width, -depth*.42), (width*.88, depth*.7),
                                   (width*.36, depth), (-width*.75, depth), (-width, depth*.6))]

        rings(parts, 'Forged shoulder plate', GOLD, [
            plate_row(s, .250, -.180, .051, .130, .238, .10),
            plate_row(s, .250, -.180, .065, .144, .248, .10),
            plate_row(s, .251, -.182, .104, .118, .220, .12),
            plate_row(s, .250, -.176, .123, .084, .190, .12),
        ])
        outline(parts, 'Mantle front tip', GOLD,
                [(s*x, z) for x, z in ((.115, .071), (.177, .086), (.217, .046),
                                       (.190, .011), (.153, -.021), (.119, .015))],
                -.357, .035, bevel=.004)
    # The lower pleats flare behind the rear leg at the longest point of the stride.
    rows = [
        (.206, .034, .064, .008),
        (.186, .093, -.152, .012),
        (.211, .166, -.421, .019),
        (.245, .271, -.739, .031),
    ]
    columns = (-1, -.64, -.31, 0, .38, .68, 1)
    folds = (0, .56, -.62, .71, -.62, .61, 0)
    hem = (.043, -.005, .013, -.025, .007, -.007, .035)
    sheet = [(w*x, y + ridge*fold, z + (hem[i] if row == len(rows)-1 else 0))
             for row, (w, y, z, ridge) in enumerate(rows)
             for i, (x, fold) in enumerate(zip(columns, folds))]
    stride, n = len(columns), len(sheet)
    faces = []
    for j in range(len(rows)-1):
        for i in range(stride-1):
            a = j*stride + i
            face = (a, a+1, a+stride+1, a+stride)
            faces.extend((face, tuple(n+k for k in reversed(face))))
    perimeter = (list(range(stride))
                 + list(range(2*stride-1, n, stride))
                 + list(range(n-2, n-stride-1, -1))
                 + list(range(n-2*stride, 0, -stride)))
    for a, b in zip(perimeter, perimeter[1:] + perimeter[:1]):
        faces.append((a, b, n+b, n+a))
    mesh(parts, 'Pleated cape', RED, sheet + [(x, y+.015, z) for x, y, z in sheet], faces)


def trident(parts):
    turned(parts, 'Iron shaft', IRON, [(.029, .022), (1.399, .019)], 6)
    turned(parts, 'Gold heel', GOLD, [(0, .015), (.020, .028), (.076, .020)], 5)
    turned(parts, 'Guard ferrule', GOLD, [(1.332, .020), (1.352, .034), (1.397, .027)], 5)
    fork = [
        (-.041, 1.388), (-.147, 1.444), (-.197, 1.515), (-.217, 1.685),
        (-.158, 1.612), (-.151, 1.523), (-.102, 1.488), (-.028, 1.466),
        (-.024, 1.689), (-.047, 1.676), (0, 1.800), (.047, 1.676), (.024, 1.689),
        (.028, 1.466), (.102, 1.488), (.151, 1.523), (.158, 1.612), (.217, 1.685),
        (.197, 1.515), (.147, 1.444), (.041, 1.388),
    ]
    rings(parts, 'Forged fork', GOLD, [
        [(x, .021, z) for x, z in fork],
        [(x, -.014, z) for x, z in fork],
        [(x*.94, -.022, 1.55 + (z-1.55)*.964) for x, z in fork],
    ])


def yama_face(parts):
    for s in (-1, 1):
        upper = .012 if s > 0 else 0
        brow = ((.033, .037), (.170, .066), (.170, .102+upper), (.033, .076+upper))
        rings(parts, 'Furrowed brow', HAIR, [
            [(s*(.105 + (x-.105)*scale), y, .068 + (z-.068)*scale) for x, z in brow]
            for y, scale in ((.055, 1), (-.014, 1), (-.018, .93))
        ])
    outline(parts, 'Pointed moustache', HAIR,
            [(-.130, -.079), (-.079, -.066), (-.020, -.070), (0, -.078),
             (.021, -.070), (.080, -.066), (.130, -.079), (.101, -.102),
             (.039, -.116), (0, -.105), (-.039, -.116), (-.101, -.102)], .005, .049, bevel=0)
    outline(parts, 'Wedge beard', HAIR, [(-.089, -.104), (.089, -.104), (.077, -.170),
            (.048, -.209), (0, -.244), (-.047, -.205), (-.077, -.168)], .023, .073, bevel=0)


def tie(parts):
    outline(parts, 'Slipped tie knot', TIE,
            [(-.102, .036), (-.035, .029), (-.031, -.006), (-.060, -.029), (-.098, -.012)],
            -.389, .029)
    outline(parts, 'Skewed tie blade', TIE,
            [(-.088, -.014), (-.054, -.012), (-.016, -.236), (-.045, -.275), (-.083, -.244)],
            -.378, .024)


def badge(parts):
    # One folded metal ribbon traces a short collar loop and then drops to the card.
    path = [
        (-.050, -.180, .082), (.079, -.205, .095), (.129, -.325, .079),
        (.149, -.381, .032), (.134, -.388, -.105), (.131, -.384, -.159),
    ]
    loop = [[(x+dx, y+dy, z) for dx, dy in ((-.008, -.005), (.008, -.005), (.008, .005), (-.008, .005))]
            for x, y, z in path]
    rings(parts, 'Rusty badge tether', IRON, loop)
    outline(parts, 'Dog-eared paper badge', PAPER,
            [(.084, -.143), (.186, -.153), (.175, -.263), (.093, -.255), (.077, -.232)],
            -.386, .014, bevel=0)
    outline(parts, 'Badge rivet', IRON, [(.121, -.163), (.142, -.163), (.142, -.181), (.121, -.181)],
            -.395, .007, bevel=0)


def eyebags(parts):
    material = bpy.data.materials.new('C_eyebag')
    material.use_nodes = True
    tint(material, '#5B4660')
    material.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value = .9
    for s in (-1, 1):
        shape = [(s*x, z) for x, z in ((.071, -.025), (.107, -.030), (.154, -.020),
                                      (.152, -.041), (.127, -.059), (.079, -.052))]
        rings(parts, 'Sleepless lower lid', material,
              [[(x, y, z) for x, z in shape] for y in (.039, .027, .016)])


def hair(parts, tufts):
    parting = [
        (-.231, -.179, .012), (-.171, -.226, .034), (-.058, -.208, .021),
        (.038, -.234, .003), (.185, -.226, -.002), (.230, -.169, .006),
        (.225, .165, .010), (.174, .235, .017), (-.180, .233, .018), (-.231, .173, .012),
    ]
    rings(parts, 'Uneven crown of hair', HAIR, [
        [(x*scale, y*scale, level + z*shape) for x, y, z in parting]
        for scale, level, shape in ((1, -.046, .25), (1.033, -.005, 1), (.925, .009, 1))
    ])
    for x, y, width, height, lean_x, lean_y in tufts:
        rings(parts, 'Tousled tuft', HAIR, [
            [(x+dx*width, y+dy*width, -.025) for dx, dy in ((-.5,-.5), (.5,-.5), (.5,.5), (-.5,.5))],
            [(x+lean_x*.45+dx*width, y+lean_y*.45+dy*width, height*.58)
             for dx, dy in ((-.43,-.46), (.41,-.40), (.40,.38), (-.42,.48))],
            [(x+lean_x+dx*width, y+lean_y+dy*width, height+dz*width)
             for dx, dy, dz in ((-.24,-.17,.12), (.26,-.16,0), (.20,.22,-.13), (-.24,.24,-.04))],
        ])


HAIR_STYLES = (
    ((-.162,-.097,.105,.130,-.055,.023), (-.065,-.131,.117,.182,-.018,-.044),
     (.042,-.055,.116,.162,.027,-.033), (.134,.041,.100,.101,.061,-.011),
     (-.084,.089,.102,.101,-.027,.060)),
    ((-.144,-.069,.118,.089,-.035,-.077), (-.032,-.114,.115,.107,.049,-.053),
     (.078,-.057,.134,.143,.071,-.058), (.143,.037,.121,.126,.091,-.006),
     (.075,.136,.102,.086,.084,.021)),
    ((-.145,.039,.104,.082,-.071,.043), (-.073,-.101,.104,.067,-.040,-.062),
     (-.029,.116,.108,.173,-.051,.083), (.067,.059,.116,.207,.039,.093),
     (.147,-.094,.124,.088,.038,-.042)),
)


def shirt(parts):
    # Cover the coloured base insert so the loose tie has one clean silhouette.
    outline(parts, 'Rumpled shirt placket', TOP,
            [(-.084, .064), (.084, .064), (.049, -.190), (-.048, -.190)],
            -.368, .024, bevel=0)
    outline(parts, 'Untucked torn hem', TOP,
            [(-.204, -.330), (.211, -.330), (.206, -.394), (.155, -.379), (.137, -.435),
             (.071, -.420), (.047, -.380), (.010, -.406), (-.018, -.388), (-.068, -.427),
             (-.133, -.468), (-.151, -.414), (-.190, -.430)], -.343, .029, bevel=0)
    for s in (-1, 1):
        outline(parts, 'Ripped sleeve edge', TOP,
                [(s*x, z) for x, z in ((.191, -.045), (.240, -.039), (.263, -.082),
                                       (.246, -.129), (.227, -.094), (.215, -.120), (.193, -.108))],
                -.322, .063, bevel=.004 if s > 0 else 0)


def mug(parts):
    turned(parts, 'Chipped iron mug', IRON,
           [(-.044, .061), (-.033, .071), (.088, .071), (.097, .066), (.097, .055),
            (.083, .052), (-.026, .049)], 8, center=(.042, -.082))
    turned(parts, 'Coffee surface', 'C_hair', [(.064, .051), (.068, .052)], 8, center=(.042, -.082))
    outline(parts, 'Squared mug handle', IRON,
            [(-.015, -.018), (-.066, -.018), (-.074, .061), (-.010, .074)],
            -.077, .037, bevel=.004,
            inner=[(-.023, .002), (-.049, .002), (-.053, .045), (-.020, .051)])


def papers(parts):
    for i, (x, angle) in enumerate(((-.013, -12), (.006, 9), (.014, -4))):
        obj = block(parts, 'Dog-eared form', PAPER, (.199, .007, .279), (.039+x, -.016-i*.008, .001),
                    bevel=.002, tilt=angle)
        if i == 0:
            obj.rotation_euler.x = math.radians(-4)
    block(parts, 'Iron file clip', IRON, (.047, .026, .017), (.015, -.029, .132), bevel=.004)


ASSETS = [
    ('yama_crown', 'sock_head_top', 400, crown),
    ('yama_robe', 'sock_back', 500, robe),
    ('yama_trident', 'sock_hand.R', 200, trident),
    ('yama_trident_free', None, 200, trident),
    ('yama_face', 'sock_face', 150, yama_face),
    ('tie_loose', 'sock_back', 200, tie),
    ('badge_damned', 'sock_back', 80, badge),
    ('eyebags', 'sock_face', 80, eyebags),
    *((f'hair_messy_{letter}', 'sock_head_top', 200, tufts)
      for letter, tufts in zip('abc', HAIR_STYLES)),
    ('shirt_torn', 'sock_back', 200, shirt),
    ('mug_coffee', 'sock_hand.L', 400, mug),
    ('papers', 'sock_hand.L', 400, papers),
]


def export_assets():
    ao.reset_scene()
    hell_palette.register()
    tint(ao.mat(TIE), WORKERS[0][TIE])
    tint(ao.mat(TOP), WORKERS[0][TOP])
    assets = {}
    manifest = []
    for name, socket, budget, build in ASSETS:
        parts = []
        if callable(build):
            build(parts)
        else:
            hair(parts, build)
        obj = join_at_origin(parts, 'acc_' + name)
        if name == 'yama_trident':
            obj.data.transform(Matrix.Translation((-.012, -.029, 0))
                               @ Matrix.Rotation(math.radians(-7.5), 4, 'Y')
                               @ Matrix.Translation((0, 0, -.546)))
        assert 0 < ao.tris(obj) <= budget, f'{name}: {ao.tris(obj)} tris exceeds {budget}'
        assert obj.matrix_world == Matrix.Identity(4), f'{name}: origin drifted'
        entry = ao.export_glb([obj], f'{BATCH}/acc_{name}.glb')
        if name == 'yama_trident_free':
            entry['placement'] = 'ground'
        manifest.append(dict(entry, animations=[], socket=socket))
        assets[name] = obj
        obj.hide_render = True
    ao.write_manifest(BATCH, manifest)
    return assets


def import_rig():
    scene = bpy.context.scene
    scene.render.fps = FPS
    base = Path(ao.ASSETS) / 'characters' / 'base.glb'
    assert bpy.ops.import_scene.gltf(filepath=str(base), bone_heuristic='BLENDER',
                                     disable_bone_shape=True) == {'FINISHED'}
    rig = next(obj for obj in scene.objects if obj.type == 'ARMATURE')
    body = next(obj for obj in rig.children if obj.type == 'MESH')
    sockets = {obj.name: obj for obj in rig.children if obj.name in SOCKETS}
    assert set(sockets) == set(SOCKETS)
    clips = {track.strips[0].action.name: track.strips[0] for track in rig.animation_data.nla_tracks}
    for track in rig.animation_data.nla_tracks:
        track.mute = True
    rig.hide_render = body.hide_render = True
    return rig, body, sockets, clips


def set_clip(rig, clip, frame):
    rig.animation_data.action = clip.action
    rig.animation_data.action_slot = clip.action_slot
    bpy.context.scene.frame_set(frame)


def assert_cape_clear(rig, body, back, clips, robe_asset):
    cloth = [tuple(p.vertices) for p in robe_asset.data.polygons
             if robe_asset.data.materials[p.material_index].name == RED]
    for name in ('walk', 'sit_idle', 'talk'):
        span = clips[name].action.frame_range
        for frame in range(round(span[0]), round(span[1])+1):
            set_clip(rig, clips[name], frame)
            evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
            posed = BVHTree.FromPolygons([evaluated.matrix_world @ v.co for v in evaluated.data.vertices],
                                         [tuple(p.vertices) for p in evaluated.data.polygons])
            cape = BVHTree.FromPolygons([back.matrix_world @ v.co for v in robe_asset.data.vertices], cloth)
            assert not posed.overlap(cape), f'Cape intersects the base in {name} at frame {frame}'
        print(f'[verify] Cape clear of base throughout {name}', flush=True)


SCREEN_X = Vector((1, 1, 0)).normalized()
SCREEN_DEPTH = Vector((1, -1, 0)).normalized()


def pose_transform(place, yaw, scale=1):
    return (Matrix.Translation(place) @ Matrix.Rotation(math.radians(yaw), 4, 'Z')
            @ Matrix.Scale(scale, 4))


def showcase(assets, imported):
    rig, body, sockets, clips = imported
    scene = bpy.context.scene
    scene.view_settings.view_transform = 'AgX'
    scene.eevee.taa_render_samples = 24
    tint(ao.mat('M_concrete'), '#685452')
    assert_cape_clear(rig, body, sockets['sock_back'], clips, assets['yama_robe'])
    originals = set(scene.objects)
    socket_of = {name: socket for name, socket, _, _ in ASSETS}
    colour_materials = {}

    def exhibit(name, data, transform, colours=None):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.matrix_world = transform
        for slot in obj.material_slots:
            key = slot.material.name.split('.')[0]
            if colours and key in colours:
                pair = (key, colours[key])
                if pair not in colour_materials:
                    material = slot.material.copy()
                    tint(material, colours[key])
                    colour_materials[pair] = material
                slot.link = 'OBJECT'
                slot.material = colour_materials[pair]
        return obj

    def character(place, yaw, clip, frame, variant=None):
        is_yama = variant is None
        colours = YAMA if is_yama else WORKERS[variant]
        transform = pose_transform(place, yaw, 1.22 if is_yama else 1)
        set_clip(rig, clips[clip], frame)
        evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        data = bpy.data.meshes.new_from_object(evaluated)
        exhibit(clip, data, transform @ evaluated.matrix_world, colours)
        names = ('yama_crown', 'yama_robe', 'yama_face') if is_yama else (
            'tie_loose', 'badge_damned', 'eyebags', f'hair_messy_{"abc"[variant]}', 'shirt_torn')
        if is_yama and clip == 'idle':
            names += ('yama_trident',)
        for name in names:
            exhibit(name, assets[name].data, transform @ sockets[socket_of[name]].matrix_world, colours)
        if clip.startswith('sit'):
            scale = 1.22 if is_yama else 1
            seat = block([], 'Basalt pose support', 'H_basalt_dark', (.54, .50, SEAT_HEIGHT),
                         (0, 0, 0), bevel=.012)
            seat.matrix_world = transform @ Matrix.Translation((0, .106, SEAT_HEIGHT/2))
            if is_yama:
                free = transform @ Matrix.Translation((-.64, -.10, 0)) @ Matrix.Scale(1/scale, 4)
                exhibit('Grounded trident', assets['yama_trident_free'].data, free)

    def label(name, place, size=.13):
        data = bpy.data.curves.new(name, 'FONT')
        data.body, data.align_x, data.size = name, 'CENTER', size
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = Vector(place) + Vector((0, 0, .006))
        obj.rotation_euler.z = math.pi/4
        data.materials.append(ao.mat('H_bone'))

    def render(name, scale, target_z, res):
        key = bpy.data.lights.new('Preview fill', 'AREA')
        key.energy, key.size, key.color = 480, 6, (1, .90, .83)
        light = bpy.data.objects.new('Preview fill', key)
        scene.collection.objects.link(light)
        light.location = (4, -2.8, 4.5)
        light.rotation_euler = (Vector((0, 0, 1)) - light.location).to_track_quat('-Z', 'Y').to_euler()
        ao.preview('hell-D', name, target=(0, 0, target_z), ortho_scale=scale, res=res)
        for obj in set(scene.objects) - originals:
            bpy.data.objects.remove(obj, do_unlink=True)

    for x, clip, frame in ((-1.17, 'idle', 9), (1.17, 'sit_idle', 20)):
        place = SCREEN_X*x
        character(place, 26, clip, frame)
        label(clip.upper(), place + SCREEN_DEPTH*.62)
    render('yama', 4.85, 1.32, (1350, 940))

    for i, (clip, frame) in enumerate((('idle', 7), ('sit_type', 15), ('walk', 8))):
        place = SCREEN_X*(i-1)*1.42
        character(place, 28 if i != 2 else 8, clip, frame, i)
        label(f'{"ABC"[i]}  /  {clip.upper()}', place + SCREEN_DEPTH*.68)
    render('workers', 4.7, .89, (1450, 890))

    for i, clip in enumerate(('walk', 'talk', 'sit_idle')):
        place = SCREEN_X*(i-1)*1.54
        character(place, 153, clip, (7, 17, 24)[i])
        label(clip.upper(), place + SCREEN_DEPTH*.67)
    render('robe-motion', 5.65, 1.15, (1450, 905))

    for i, variant in enumerate((None, 0, 1, 2)):
        place = SCREEN_X*(i-1.5)*1.41
        character(place, 27, 'idle', 9 + i*13, variant)
    render('lineup', 6.35, 1.24, (1500, 880))

    def gallery_item(name, place, rotated):
        source = assets[name].data
        points = [rotated.to_3x3() @ v.co for v in source.vertices]
        x_mid = (min(p.dot(SCREEN_X) for p in points) + max(p.dot(SCREEN_X) for p in points)) / 2
        d_mid = (min(p.dot(SCREEN_DEPTH) for p in points) + max(p.dot(SCREEN_DEPTH) for p in points)) / 2
        lift = .10 - min(p.z for p in points)
        rotated.translation += Vector((0, 0, lift)) - SCREEN_X*x_mid - SCREEN_DEPTH*d_mid
        pedestal = block([], 'Display base', 'H_basalt_dark', (1.13, .90, .085), (0, 0, 0), bevel=.014)
        pedestal.matrix_world = pose_transform(place + Vector((0, 0, .0415)), 45)
        exhibit(name, source, rotated, YAMA if name.startswith('yama') else WORKERS[0])
        label(name.replace('_', ' ').upper(), place + SCREEN_DEPTH*.54, size=.086)

    rows = (
        ('eyebags', 'mug_coffee', 'yama_face', 'tie_loose', 'papers'),
        ('hair_messy_a', 'hair_messy_b', 'hair_messy_c', 'badge_damned', 'shirt_torn'),
        ('yama_trident', 'yama_crown', 'yama_robe', 'yama_trident_free'),
    )
    assert set(assets) == {name for row in rows for name in row}
    for row, names in enumerate(rows):
        for col, name in enumerate(names):
            place = SCREEN_X * (col - (len(names)-1)/2) * 1.27 - SCREEN_DEPTH * (row - 1) * 1.35
            stand = pose_transform(place, 21)
            if 'trident' in name:
                stand = (pose_transform(place, 42, .55)
                         @ Matrix.Rotation(math.radians(79), 4, 'Y'))
            gallery_item(name, place, stand)
    render('all', 6.84, .41, (1650, 940))

def main():
    assets = export_assets()
    showcase(assets, import_rig())


if __name__ == '__main__':
    ao.run(main)
