"""Build the shared voxel rig, its clips, and eight socket-mounted props."""

import json
import math
import os
import struct
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(__file__))
import ao_common as ao


BATCH = 'characters'
FPS = 24
HIP_HEIGHT = 0.60
HIP_JOINT = 0.65
KNEE = 0.32
SEAT_HEIGHT = 0.48
WALK_SPEED = 1.20
SHOULDER_X = 0.299
SIDES = (('L', 1), ('R', -1))
BONES = (
    'root', 'hips', 'spine', 'head', 'upper_arm.L', 'upper_arm.R',
    'lower_arm.L', 'lower_arm.R', 'hand.L', 'hand.R',
    'upper_leg.L', 'upper_leg.R', 'lower_leg.L', 'lower_leg.R',
)
SOCKETS = {
    'sock_head_top': ('head', (0, 0, 1.70)),
    'sock_face': ('head', (0, -0.285, 1.435)),
    'sock_hand.L': ('hand.L', (SHOULDER_X, -0.062, 0.677)),
    'sock_hand.R': ('hand.R', (-SHOULDER_X, -0.062, 0.677)),
    'sock_back': ('spine', (0, 0.195, 1.095)),
}
PROPS = {
    'lanyard': 'sock_back',
    'headset': 'sock_head_top',
    'visor': 'sock_head_top',
    'glasses': 'sock_face',
    'glasses_round': 'sock_face',
    'clipboard': 'sock_hand.L',
    'book': 'sock_hand.L',
    'laptop': 'sock_hand.L',
}
CLIPS = {
    'idle': 72, 'walk': 24, 'sit_idle': 72, 'sit_type': 48, 'think': 96,
    'read': 96, 'talk': 48, 'celebrate': 54, 'rest': 96, 'wait': 96,
}
SEATED = {'sit_idle', 'sit_type', 'rest'}
BASE_MATERIALS = {name for name in ao.PALETTE if name.startswith('C_')}
BOX_SHOE = ((0.15, 0.27, 0.105), (-0.05, 0.0525))


def block(parts, name, material, size, center, bevel=0.006, bone=None, tilt=0):
    obj = ao.box(name, size, center, material, bevel=bevel, segments=1)
    obj.rotation_euler.y = math.radians(tilt)
    if tilt:
        bpy.context.view_layer.update()
        ao.world_uv(obj)
    # Flat voxel planes keep the narrow bevels visible under soft lighting.
    for poly in obj.data.polygons:
        poly.use_smooth = False
    if bone:
        obj.vertex_groups.new(name=bone).add(list(range(len(obj.data.vertices))), 1, 'REPLACE')
    parts.append(obj)
    return obj


def outline(parts, name, material, points, center_y, depth, bevel=0.005, inner=None, bone=None):
    """Extrude a front silhouette, optionally with an open loop for a frame."""
    bm = bmesh.new()
    front, back = center_y - depth / 2, center_y + depth / 2
    if inner:
        # Bevel the rim in cross section without adding extra facets at each polygon corner.
        profiles = []
        for outer_point, inner_point in zip(points, inner):
            point, recess = Vector(outer_point), Vector(inner_point)
            inset = (point - recess).normalized() * bevel
            points_at_depth = (
                (point - inset, front), (point, front + bevel), (point, back - bevel),
                (point - inset, back), (recess + inset, back), (recess, back - bevel),
                (recess, front + bevel), (recess + inset, front),
            )
            profiles.append([bm.verts.new((p.x, y, p.y)) for p, y in points_at_depth])
        for a, b in zip(profiles, profiles[1:] + profiles[:1]):
            for i in range(len(a)):
                j = (i + 1) % len(a)
                bm.faces.new((a[i], b[i], b[j], a[j]))
    else:
        outer = [[bm.verts.new((x, y, z)) for x, z in points] for y in (front, back)]
        bm.faces.new(outer[0])
        bm.faces.new(outer[1][::-1])
        for i in range(len(points)):
            j = (i + 1) % len(points)
            bm.faces.new((outer[0][i], outer[1][i], outer[1][j], outer[0][j]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if not inner:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect='EDGES', clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(ao.mat(material))
    ao.world_uv(obj)
    if bone:
        obj.vertex_groups.new(name=bone).add(list(range(len(mesh.vertices))), 1, 'REPLACE')
    parts.append(obj)
    return obj


def join_at_origin(parts, name):
    # The shared join centres the footprint. Restore its offset for rig and socket coordinates.
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ v.co for o in parts for v in o.data.vertices]
    shift = Vector(((min(v.x for v in corners) + max(v.x for v in corners)) / 2,
                    (min(v.y for v in corners) + max(v.y for v in corners)) / 2,
                    min(v.z for v in corners)))
    obj = ao.join(parts, name)
    obj.data.transform(Matrix.Translation(shift))
    return obj


def character_mesh():
    parts = []
    block(parts, 'Waist', 'C_bottom', (0.44, 0.30, 0.15), (0, 0, 0.675), bone='hips')
    block(parts, 'Jacket', 'C_top', (0.45, 0.31, 0.462), (0, 0, 0.957), bevel=0.010, bone='spine')
    block(parts, 'Collar roll', 'C_top', (0.33, 0.15, 0.13), (0, 0.119, 1.123),
          bevel=0.012, bone='spine')
    block(parts, 'Neck', 'C_skin', (0.19, 0.18, 0.055), (0, 0, 1.181), bone='spine')
    outline(parts, 'Inner shirt', 'C_accent',
            [(-0.075, 1.153), (0.075, 1.153), (0.036, 0.930), (-0.035, 0.930)],
            -0.158, 0.036, bone='spine')
    for side, sign in SIDES:
        block(parts, 'Folded lapel ' + side, 'C_top', (0.055, 0.035, 0.18),
              (sign * 0.074, -0.166, 1.067), tilt=sign * 15, bone='spine')
        block(parts, 'Upper sleeve ' + side, 'C_top', (0.172, 0.19, 0.222),
              (sign * SHOULDER_X, 0, 1.006), bevel=0.009, bone='upper_arm.' + side)
        block(parts, 'Lower sleeve ' + side, 'C_top', (0.14, 0.16, 0.191),
              (sign * SHOULDER_X, -0.002, 0.828), bevel=0.008, bone='lower_arm.' + side)
        block(parts, 'Hand ' + side, 'C_skin', (0.105, 0.132, 0.125),
              (sign * SHOULDER_X, -0.003, 0.697), bevel=0.008, bone='hand.' + side)
        block(parts, 'Thigh ' + side, 'C_bottom', (0.173, 0.197, 0.333),
              (sign * 0.119, 0, 0.487), bevel=0.009, bone='upper_leg.' + side)
        block(parts, 'Shin ' + side, 'C_bottom', (0.156, 0.164, 0.245),
              (sign * 0.119, 0, 0.2075), bevel=0.008, bone='lower_leg.' + side)
        shoe_size, (shoe_y, shoe_z) = BOX_SHOE
        block(parts, 'Shoe ' + side, 'C_shoe', shoe_size, (sign * 0.119, shoe_y, shoe_z),
              bevel=0.008, bone='lower_leg.' + side)

    block(parts, 'Head', 'C_skin', (0.491, 0.50, 0.44), (0, 0, 1.42), bevel=0.012, bone='head')
    outline(parts, 'Stepped part', 'C_hair',
            [(-0.25, 1.50), (-0.20, 1.50), (-0.20, 1.55), (-0.10, 1.55),
             (-0.10, 1.60), (0.05, 1.60), (0.05, 1.55), (0.20, 1.55),
             (0.20, 1.50), (0.25, 1.50), (0.25, 1.65), (0.10, 1.65),
             (0.10, 1.70), (-0.20, 1.70), (-0.20, 1.65), (-0.25, 1.65)],
            0, 0.506, bevel=0.008, bone='head')
    block(parts, 'Swept crown', 'C_hair', (0.20, 0.295, 0.073), (0.144, 0.076, 1.6535),
          bevel=0.008, bone='head')
    block(parts, 'Nape', 'C_hair', (0.402, 0.072, 0.19), (0, 0.218, 1.484),
          bevel=0.008, bone='head')
    for side, sign in SIDES:
        block(parts, 'Eye ' + side, 'C_eye', (0.05, 0.034, 0.052),
              (sign * 0.108, -0.255, 1.432), bevel=0.005, bone='head')
        block(parts, 'Brow ' + side, 'C_eye', (0.089, 0.030, 0.029),
              (sign * 0.108, -0.254, 1.504 + 0.008 * sign), tilt=-sign * 9, bone='head')
    block(parts, 'Nose', 'C_skin', (0.053, 0.055, 0.05), (0, -0.255, 1.383),
          bevel=0.007, bone='head')
    outline(parts, 'Corner smile', 'C_eye',
            [(-0.059, 1.315), (0.047, 1.315), (0.047, 1.334), (0.070, 1.334),
             (0.070, 1.355), (0.026, 1.355), (0.026, 1.338), (-0.059, 1.338)],
            -0.255, 0.028, bevel=0.004, bone='head')
    return join_at_origin(parts, 'Voxel body')


def make_rig(mesh):
    armature = bpy.data.armatures.new('Voxel skeleton')
    rig = bpy.data.objects.new('Agent Office', armature)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    joints = armature.edit_bones

    def joint(name, parent, head, tail):
        bone = joints.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = joints[parent]

    joint('root', None, (0, 0, 0), (0, 0, 0.15))
    joint('hips', 'root', (0, 0, HIP_HEIGHT), (0, 0, 0.75))
    joint('spine', 'hips', (0, 0, 0.75), (0, 0, 1.20))
    joint('head', 'spine', (0, 0, 1.20), (0, 0, 1.65))
    for side, sign in SIDES:
        x = sign * SHOULDER_X
        shoulder, elbow, wrist = (x, 0, 1.104), (x, 0, 0.918), (x, 0, 0.753)
        joint('upper_arm.' + side, 'spine', shoulder, elbow)
        joint('lower_arm.' + side, 'upper_arm.' + side, elbow, wrist)
        joint('hand.' + side, 'lower_arm.' + side, wrist, (x, 0, 0.638))
        x = sign * 0.119
        hip, knee, ankle = (x, 0, HIP_JOINT), (x, 0, KNEE), (x, 0, 0.07)
        joint('upper_leg.' + side, 'hips', hip, knee)
        joint('lower_leg.' + side, 'upper_leg.' + side, knee, ankle)
    bpy.ops.object.mode_set(mode='OBJECT')
    armature.bones['root'].use_deform = False
    mesh.parent = rig
    modifier = mesh.modifiers.new('Rigid skin', 'ARMATURE')
    modifier.object = rig
    for bone in rig.pose.bones:
        bone.rotation_mode = 'QUATERNION'
    for name, (joint_name, position) in SOCKETS.items():
        socket = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(socket)
        socket.parent = rig
        socket.parent_type = 'BONE'
        socket.parent_bone = joint_name
        socket.empty_display_size = 0.075
        bpy.context.view_layer.update()
        socket.matrix_world = Matrix.Translation(position)
    bpy.context.view_layer.update()
    return rig


def strap(parts, name, material, start, end, width, depth):
    a, b = Vector(start), Vector(end)
    segment = b - a
    obj = block(parts, name, material, (width, depth, segment.length + 0.012), (a + b) / 2, bevel=0.004)
    obj.rotation_euler = segment.to_track_quat('Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    ao.world_uv(obj)


def lanyard(parts):
    for sign in (-1, 1):
        nape = (sign * 0.063, -0.116, 0.057)
        collar = (sign * 0.096, -0.364, 0.022)
        clasp = (sign * 0.012, -0.381, -0.186)
        strap(parts, 'Neck strap', 'M_leather_tan', nape, collar, 0.021, 0.013)
        strap(parts, 'Front strap', 'M_leather_tan', collar, clasp, 0.021, 0.013)
    strap(parts, 'Nape strap', 'M_leather_tan', (-0.063, -0.116, 0.057),
          (0.063, -0.116, 0.057), 0.021, 0.013)
    block(parts, 'Badge clip', 'M_aluminum', (0.040, 0.020, 0.035), (0, -0.385, -0.194))
    block(parts, 'Badge', 'M_metal_black', (0.115, 0.025, 0.115), (0, -0.388, -0.258))
    block(parts, 'Badge card', 'M_paper', (0.088, 0.010, 0.080), (0, -0.404, -0.260), bevel=0.004)
    block(parts, 'Badge mark', 'C_accent', (0.046, 0.010, 0.013), (0, -0.410, -0.247), bevel=0.004)


def headset(parts):
    outline(parts, 'Headband', 'M_metal_black',
            [(-0.286, -0.181), (-0.286, -0.033), (-0.231, 0.039), (0.231, 0.039),
             (0.286, -0.033), (0.286, -0.181), (0.251, -0.181), (0.251, -0.045),
             (0.214, 0.004), (-0.214, 0.004), (-0.251, -0.045), (-0.251, -0.181)],
            -0.027, 0.066)
    for sign in (-1, 1):
        block(parts, 'Ear cushion', 'M_rubber', (0.083, 0.143, 0.152),
              (sign * 0.287, -0.025, -0.197), bevel=0.011)
    block(parts, 'Ear inset', 'C_accent', (0.013, 0.056, 0.051),
          (0.328, -0.025, -0.197), bevel=0.004)
    strap(parts, 'Microphone arm', 'M_metal_black', (0.301, -0.067, -0.228),
          (0.216, -0.289, -0.328), 0.024, 0.025)
    block(parts, 'Microphone tip', 'M_rubber', (0.068, 0.037, 0.034),
          (0.188, -0.297, -0.331), bevel=0.006)


def visor(parts):
    outline(parts, 'Tint strip', 'M_glass_smoked',
            [(-0.239, -0.224), (-0.194, -0.256), (0.194, -0.256), (0.239, -0.224),
             (0.239, -0.146), (-0.239, -0.146)], -0.299, 0.024, bevel=0.005)
    block(parts, 'Brim', 'M_metal_black', (0.506, 0.131, 0.038),
          (0, -0.278, -0.143), bevel=0.010)
    block(parts, 'Brim inlay', 'M_aluminum', (0.160, 0.038, 0.017),
          (0.094, -0.337, -0.139), bevel=0.004)
    for sign in (-1, 1):
        block(parts, 'Wrap wing', 'M_metal_black', (0.039, 0.170, 0.058),
              (sign * 0.255, -0.170, -0.167), bevel=0.008)


def glasses(parts, rounded):
    material = 'M_walnut' if rounded else 'M_metal_black'
    if rounded:
        rim = [(-0.084, 0.031), (-0.035, 0.074), (0.035, 0.074), (0.084, 0.031),
               (0.084, -0.031), (0.035, -0.074), (-0.035, -0.074), (-0.084, -0.031)]
    else:
        rim = [(-0.091, 0.041), (-0.073, 0.061), (0.073, 0.061), (0.091, 0.041),
               (0.091, -0.041), (0.073, -0.061), (-0.073, -0.061), (-0.091, -0.041)]
    for sign in (-1, 1):
        center = sign * 0.112
        outline(parts, 'Open frame', material, [(center + x, z) for x, z in rim], -0.013, 0.024,
                bevel=0.004, inner=[(center + x * 0.78, z * 0.74) for x, z in rim])
        block(parts, 'Temple arm', material, (0.026, 0.174, 0.022),
              (sign * 0.204, 0.070, 0.034), bevel=0.004)
    block(parts, 'Bridge', material, (0.075, 0.024, 0.023), (0, -0.013, 0.019), bevel=0.004)


def clipboard(parts):
    block(parts, 'Board', 'M_walnut', (0.226, 0.028, 0.306), (-0.071, -0.034, 0.074), bevel=0.010)
    block(parts, 'Sheets', 'M_paper', (0.192, 0.013, 0.258), (-0.071, -0.052, 0.069))
    block(parts, 'Clip', 'M_aluminum', (0.089, 0.028, 0.043), (-0.071, -0.058, 0.197))
    for z, width in ((0.127, 0.118), (0.082, 0.139), (0.037, 0.106)):
        block(parts, 'Printed rule', 'M_concrete_dark', (width, 0.012, 0.013),
              (-0.071, -0.060, z), bevel=0.004)


def book(parts):
    for y in (-0.067, -0.009):
        block(parts, 'Linen cover', 'M_fabric_sage', (0.233, 0.017, 0.282), (-0.071, y, 0.066))
    block(parts, 'Page block', 'M_paper', (0.211, 0.051, 0.260), (-0.064, -0.038, 0.066))
    block(parts, 'Cloth spine', 'M_fabric_sage', (0.025, 0.070, 0.282), (-0.177, -0.038, 0.066))
    block(parts, 'Title label', 'M_paper', (0.100, 0.016, 0.054), (-0.063, -0.077, 0.119))
    block(parts, 'Bookmark', 'M_leather_tan', (0.026, 0.015, 0.063), (-0.012, -0.047, -0.068), bevel=0.004)


def laptop(parts):
    block(parts, 'Closed lid', 'M_aluminum', (0.319, 0.023, 0.252), (-0.107, -0.051, 0.058), bevel=0.010)
    block(parts, 'Base shell', 'M_metal_black', (0.319, 0.024, 0.252), (-0.107, -0.027, 0.058), bevel=0.009)
    block(parts, 'Inset lid mark', 'M_metal_black', (0.061, 0.011, 0.027),
          (-0.107, -0.064, 0.064), bevel=0.004)
    hinge = ao.cylinder('Hinge', 0.014, 0.243, (-0.107, -0.039, 0.173), 'M_metal_black', verts=12)
    hinge.rotation_euler.y = math.pi / 2
    bpy.context.view_layer.update()
    ao.world_uv(hinge)
    parts.append(hinge)


def make_props():
    builders = {
        'lanyard': lanyard, 'headset': headset, 'visor': visor,
        'glasses': lambda parts: glasses(parts, False),
        'glasses_round': lambda parts: glasses(parts, True),
        'clipboard': clipboard, 'book': book, 'laptop': laptop,
    }
    props = {}
    for name, build in builders.items():
        parts = []
        build(parts)
        props[name] = join_at_origin(parts, 'acc_' + name)
    return props


def base_angles():
    return {
        'upper_arm.L': (3, -6, 0), 'upper_arm.R': (-4, 6, 0),
        'lower_arm.L': (-6, 0, 0), 'lower_arm.R': (-8, 0, 0),
    }


def sole_height(upper, lower):
    """With no ankle bone, use the bevelled sole's contact point as the foot tilts."""
    upper, shin = math.radians(upper), math.radians(upper + lower)
    knee_z = HIP_JOINT - (HIP_JOINT - KNEE) * math.cos(upper)
    (_, depth, height), (center_y, _) = BOX_SHOE
    edge = 0.008
    heel, toe = center_y + depth / 2, center_y - depth / 2
    profile = [(toe + edge, 0), (heel - edge, 0), (toe, edge), (heel, edge),
               (toe, height - edge), (heel, height - edge),
               (toe + edge, height), (heel - edge, height)]
    return min(knee_z + math.sin(shin) * y + math.cos(shin) * (z - KNEE) for y, z in profile)


def walk_pose(phase):
    angles = {}
    lowest = math.inf
    upper_len, lower_len = HIP_JOINT - KNEE, KNEE
    hip = 0.552 + 0.071 * math.sin(math.tau * phase) ** 2
    cycle_metres = WALK_SPEED * CLIPS['walk'] / FPS
    half_step = cycle_metres / 4
    for side, sign in SIDES:
        stride = (phase + (0.5 if side == 'R' else 0)) % 1.0
        if stride <= 0.5:
            progress = stride * 2
            y, lift = half_step * (2 * progress - 1), 0
        else:
            progress = 2 * stride - 1
            y = half_step * (1 - 2 * progress + 0.23 * math.sin(math.tau * progress))
            lift = 0.13 * math.sin(math.pi * progress) ** 2
        distance = math.hypot(hip - lift, y)
        line = math.atan2(y, hip - lift)
        upper = line - math.acos((upper_len ** 2 + distance ** 2 - lower_len ** 2) / (2 * upper_len * distance))
        shin = line + math.acos((lower_len ** 2 + distance ** 2 - upper_len ** 2) / (2 * lower_len * distance))
        thigh, knee = math.degrees(upper), math.degrees(shin - upper)
        angles['upper_leg.' + side] = (thigh, 0, 0)
        angles['lower_leg.' + side] = (knee, 0, 0)
        lowest = min(lowest, sole_height(thigh, knee))
        swing = math.cos(math.tau * stride)
        angles['upper_arm.' + side] = (27 * swing, -8 * sign, -2 * sign)
        angles['lower_arm.' + side] = (-13 + 6 * swing, 0, 0)
    angles['spine'] = (-5, 2 * math.sin(math.tau * phase), -6 * math.cos(math.tau * phase))
    angles['head'] = (4, 0, 3 * math.cos(math.tau * phase))
    return (0, 0, -lowest), angles


# Frame, lift, thigh, knee, reaching arm, elbow, spread, nod.
CELEBRATION = (
    (0, 0, 0, 0, 3, -8, 8, 0),
    (8, 0, -28, 51, 29, -17, 15, 13),
    (14, 0.05, -12, 24, -79, -25, 23, -7),
    (22, 0.24, -24, 43, -129, -20, 48, -11),
    (27, 0.19, -17, 32, -125, -23, 48, -8),
    (33, 0, -24, 44, -94, -38, 25, 9),
    (39, 0, -15, 29, -53, -42, 16, 1),
    (47, 0, 0, 0, -14, -28, 12, -5),
    (54, 0, 0, 0, -4, -13, 8, -2),
)


def celebrate_pose(frame):
    for start, end in zip(CELEBRATION, CELEBRATION[1:]):
        if frame <= end[0]:
            blend = (frame - start[0]) / (end[0] - start[0])
            blend = blend * blend * (3 - 2 * blend)
            lift, thigh, knee, reach, elbow, spread, nod = (
                a + (b - a) * blend for a, b in zip(start[1:], end[1:]))
            break
    angles = {'head': (nod, -2, 0), 'spine': (0.35 * nod, 0, 0)}
    for side, sign in SIDES:
        angles['upper_leg.' + side] = (thigh, 0, 0)
        angles['lower_leg.' + side] = (knee, 0, 0)
        fan = -spread * math.cos(math.radians(reach))
        angles['upper_arm.' + side] = (reach + 4 * sign, fan * sign, -8 * sign)
        angles['lower_arm.' + side] = (elbow, 12 * sign, 8 * sign)
        angles['hand.' + side] = (-6 * math.sin(math.pi * frame / CLIPS['celebrate']), 0, 0)
    return (0, 0, lift - sole_height(thigh, knee)), angles


def clip_pose(name, frame):
    phase = (frame % CLIPS[name]) / CLIPS[name]
    if name == 'walk':
        return walk_pose(phase)
    if name == 'celebrate':
        return celebrate_pose(frame)
    t = math.tau * phase
    wave, sway = math.sin(t), math.cos(t)
    angles = base_angles()
    angles['spine'] = (1.4 * wave, 0.8 * sway, 0)
    angles['head'] = (2 * wave, 2 * sway, 3 * wave)
    offset = (0, 0, 0)
    if name in SEATED:
        offset = (0, 0, SEAT_HEIGHT - HIP_HEIGHT)
        for side, sign in SIDES:
            # Keep shoes level and place the hips on the seat with the short voxel legs.
            angles['upper_leg.' + side] = (-51, 0, 0)
            angles['lower_leg.' + side] = (51, 0, 0)
            if name == 'sit_type':
                tap = math.sin(5 * t + sign * math.pi / 2)
                angles['upper_arm.' + side] = (-25 + 2 * tap, 27 * sign, 0)
                angles['lower_arm.' + side] = (-63 + 4 * tap, 0, -8 * sign)
                angles['hand.' + side] = (11 + 9 * tap, 0, 0)
            elif name == 'rest':
                angles['upper_arm.' + side] = (-13, -9 * sign, 0)
                angles['lower_arm.' + side] = (-30 + 3 * wave, 0, 0)
            else:
                angles['upper_arm.' + side] = (-13, 10 * sign, 0)
                angles['lower_arm.' + side] = (-20 + 2.5 * wave, 0, 0)
        if name == 'sit_type':
            angles['spine'] = (-7, 0, 0)
            angles['head'] = (12 + 3 * wave, 2 * sway, 0)
        if name == 'rest':
            angles['spine'] = (13 + 1.8 * wave, 0, 0)
            angles['head'] = (-10 + 2 * wave, 7, 0)
    elif name == 'think':
        angles['head'] = (6 + 4 * wave, 9 + 3 * sway, -8 + 5 * sway)
        angles['upper_arm.L'] = (-36, 19, 0)
        angles['lower_arm.L'] = (-96 + 4 * wave, 0, -29)
        angles['hand.L'] = (-24, -7, 0)
        angles['upper_arm.R'] = (-7, 7, 0)
        angles['lower_arm.R'] = (-25, 0, 0)
    elif name == 'read':
        angles['spine'] = (-4, 0, 0)
        angles['head'] = (19 + 4 * wave, 2 * sway, 8 * wave)
        for side, sign in SIDES:
            angles['upper_arm.' + side] = (-19 + 3 * wave, 20 * sign, 0)
            angles['lower_arm.' + side] = (-57, 0, -12 * sign)
            angles['hand.' + side] = (-8 + 5 * sway, 0, 0)
    elif name == 'talk':
        angles['head'] = (5 * math.sin(2 * t), 3 * sway, -8 * wave)
        angles['upper_arm.L'] = (-20 - 13 * wave, -7, -8)
        angles['lower_arm.L'] = (-48 - 17 * wave, 0, 9)
        angles['hand.L'] = (-5, 10 * sway, 0)
        angles['upper_arm.R'] = (-13 + 10 * wave, 5, 0)
        angles['lower_arm.R'] = (-36 + 18 * wave, 0, -5)
    elif name == 'wait':
        glance = (0.5 - 0.5 * sway) ** 2
        angles['head'] = (18 * glance, 5 * glance, -13 * wave)
        angles['upper_arm.L'] = (-5 - 22 * glance, 14 * glance, 0)
        angles['lower_arm.L'] = (-8 - 68 * glance, 0, -17 * glance)
        angles['hand.L'] = (5 * glance, 0, 0)
    return offset, angles


def apply_pose(rig, offset, angles):
    for pose_bone in rig.pose.bones:
        basis = pose_bone.bone.matrix_local.to_quaternion()
        rotation = Euler(tuple(math.radians(v) for v in angles.get(pose_bone.name, (0, 0, 0))), 'XYZ')
        pose_bone.rotation_quaternion = basis.inverted() @ rotation.to_quaternion() @ basis
    hip = rig.pose.bones['hips']
    hip.location = hip.bone.matrix_local.to_quaternion().inverted() @ Vector(offset)


def make_actions(rig):
    animation = rig.animation_data_create()
    for name, length in CLIPS.items():
        action = bpy.data.actions.new(name)
        action.use_cyclic = name != 'celebrate'
        action.use_fake_user = True
        animation.action = action
        slot = action.slots.new('OBJECT', rig.name)
        animation.action_slot = slot
        for frame in range(length + 1):
            apply_pose(rig, *clip_pose(name, frame))
            for bone in rig.pose.bones:
                if bone.name != 'root':
                    bone.keyframe_insert(data_path='rotation_quaternion', frame=frame, group=bone.name)
            rig.pose.bones['hips'].keyframe_insert(data_path='location', frame=frame, group='hips')
        curves = action.layers[0].strips[0].channelbag(slot).fcurves
        for curve in curves:
            for keyframe in curve.keyframe_points:
                keyframe.interpolation = 'LINEAR'
        animation.action = None
        track = animation.nla_tracks.new()
        track.name = name
        track.mute = True
        track.strips.new(name, 0, action).action_slot = slot
    apply_pose(rig, (0, 0, 0), {})
    bpy.context.view_layer.update()


def export_base(rig, mesh):
    relative = 'characters/base.glb'
    path = os.path.join(ao.ASSETS, relative)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in (rig, *rig.children_recursive):
        obj.select_set(True)
    # The shared exporter cannot set an explicit animation mode or prevent track merging.
    result = bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True, export_apply=True,
        export_yup=True, export_cameras=False, export_lights=False, export_image_format='NONE',
        export_animations=True, export_animation_mode='ACTIONS', export_merge_animation='NONE',
        export_frame_step=1, export_anim_slide_to_zero=True,
    )
    if result != {'FINISHED'}:
        raise RuntimeError(f'Base export failed: {result}')
    details = {
        name: {'loop': name != 'celebrate', 'duration_seconds': length / FPS}
        for name, length in CLIPS.items()
    }
    details['walk'].update({
        'reference_speed_mps': WALK_SPEED,
        'cycle_length_m': WALK_SPEED * CLIPS['walk'] / FPS,
        'cycle_length_frames': CLIPS['walk'],
    })
    return {
        'file': relative, **ao.stats([mesh]), 'animations': list(CLIPS), 'animation_fps': FPS,
        'animation_details': details, 'bones': list(BONES), 'sockets': list(SOCKETS),
    }


SCREEN_X = Vector((1, 1, 0)).normalized()
FOREGROUND = Vector((1, -1, 0)).normalized()
VIEW = Vector((1, -1, 1))
ROLES = (
    ('Claude Code', '#C96F4E', '#3A3A3C', '#F2EDE4', '#D6A47E', '#382A25', ('lanyard',)),
    ('Codex', '#2F4A6D', '#2E3238', '#627184', '#BD8D6C', '#262A2C', ('headset',)),
    ('Antigravity', '#6E8B74', '#3B3F3A', '#D9D5BC', '#E2AE83', '#4E3425', ('visor',)),
    ('Reviewer', '#8A8F98', '#34373C', '#E5DECE', '#CA9B7D', '#3D342E', ('glasses', 'clipboard')),
    ('Research', '#B49A6A', '#44403A', '#F2EDE4', '#B77D58', '#302723', ('glasses_round', 'book')),
    ('Developer', '#5E7C8A', '#33363B', '#C7D2CD', '#E6BA97', '#56372F', ('laptop',)),
)


def add_preview_rig(source, mesh, props, position, yaw, pose, colours=(), accessories=()):
    rig = source.copy()
    rig.animation_data_clear()
    rig.hide_render = False
    bpy.context.scene.collection.objects.link(rig)
    rig.location = position
    rig.rotation_euler.z = math.radians(yaw)
    body = mesh.copy()
    body.hide_render = False
    body.parent = rig
    body.modifiers[0].object = rig
    bpy.context.scene.collection.objects.link(body)
    for name, color in zip(('C_top', 'C_bottom', 'C_accent', 'C_skin', 'C_hair'), colours):
        index = body.data.materials.find(name)
        slot = body.material_slots[index]
        slot.link = 'OBJECT'
        slot.material = ao.mat(name).copy()
        bsdf = slot.material.node_tree.nodes['Principled BSDF']
        bsdf.inputs['Base Color'].default_value = (*ao.hex_rgb(color), 1)

    apply_pose(rig, *pose)
    originals = {obj.name: obj for obj in source.children if obj.type == 'EMPTY'}
    for name in accessories:
        original = originals[PROPS[name]]
        socket = original.copy()
        bpy.context.scene.collection.objects.link(socket)
        socket.parent = rig
        prop = props[name].copy()
        bpy.context.scene.collection.objects.link(prop)
        prop.hide_render = False
        prop.parent = socket
        prop.matrix_basis = Matrix.Identity(4)
    return rig


def podium(position, width=0.92, depth=0.76, height=0.038):
    obj = ao.box('Display tile', (width, depth, height),
                 position + Vector((0, 0, height / 2)), 'M_plaster', bevel=0.010)
    obj.rotation_euler.z = math.pi / 4
    for poly in obj.data.polygons:
        poly.use_smooth = False
    return position + Vector((0, 0, height))


def caption(label, position, size=0.095):
    text = bpy.data.curves.new(label, 'FONT')
    text.body = label
    text.align_x = 'CENTER'
    text.align_y = 'CENTER'
    text.size = size
    text.materials.append(ao.mat('M_marble_black'))
    obj = bpy.data.objects.new(label, text)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = VIEW.to_track_quat('Z', 'Y').to_euler()


def set_preview_box(parts, name, material, size, local, origin, yaw, bevel=0.007):
    rotation = Matrix.Rotation(math.radians(yaw), 3, 'Z')
    obj = block(parts, name, material, size, origin + rotation @ Vector(local), bevel=bevel)
    obj.rotation_euler.z = math.radians(yaw)


def typing_station(origin, yaw):
    parts = []
    set_preview_box(parts, 'Seat block', 'M_leather_tan', (0.49, 0.45, SEAT_HEIGHT),
                    (0, 0.229, SEAT_HEIGHT / 2), origin, yaw, bevel=0.012)
    set_preview_box(parts, 'Typing shelf', 'M_oak', (0.51, 0.168, 0.038),
                    (0, -0.331, 0.715), origin, yaw)
    set_preview_box(parts, 'Shelf support', 'M_metal_black', (0.048, 0.048, 0.721),
                    (-0.226, -0.369, 0.3605), origin, yaw)
    set_preview_box(parts, 'Keyboard', 'M_metal_black', (0.461, 0.114, 0.016),
                    (0, -0.330, 0.742), origin, yaw)
    for i in range(8):
        for row in (-1, 1):
            set_preview_box(parts, 'Key tile', 'M_rubber', (0.042, 0.033, 0.012),
                            ((i - 3.5) * 0.051, -0.330 + row * 0.023, 0.752), origin, yaw, bevel=0.004)


def studio_fill():
    data = bpy.data.lights.new('Soft fill', 'AREA')
    data.energy = 460
    data.size = 7
    data.color = (0.89, 0.94, 1)
    obj = bpy.data.objects.new('Soft fill', data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (4.2, -2.4, 6)
    obj.rotation_euler = (Vector((0, 0, 0.8)) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def render_previews(rig, mesh, props):
    originals = set(bpy.context.scene.objects)
    for obj in originals:
        obj.hide_render = True
    scene = bpy.context.scene
    scene.view_settings.view_transform = 'AgX'
    scene.eevee.taa_render_samples = 48
    scene.render.use_stamp_date = False
    scene.render.use_stamp_render_time = False

    def render(name, target, scale, resolution):
        studio_fill()
        ao.preview(BATCH, name, target=target, ortho_scale=scale, res=resolution)
        for obj in list(scene.objects):
            if obj not in originals:
                bpy.data.objects.remove(obj, do_unlink=True)

    for i, (role, *data) in enumerate(ROLES):
        *colours, accessories = data
        position = SCREEN_X * ((i - 2.5) * 1.105)
        top = podium(position, width=0.94)
        offset, angles = clip_pose('idle', 8 * i)
        if any(PROPS[name] == 'sock_hand.L' for name in accessories):
            angles['upper_arm.L'] = (-14, -4, 0)
            angles['lower_arm.L'] = (-26, 0, 8 if role == 'Developer' else 0)
            angles['hand.L'] = (18, 0, -5)
        add_preview_rig(rig, mesh, props, top, 27 + (i % 3 - 1) * 4,
                        (offset, angles), colours, accessories)
        caption(role, position + FOREGROUND * 0.57 + Vector((0, 0, 0.09)))
    render('roles', (0, 0, 0.69), 7.02, (2100, 680))

    poses = (
        ('Idle', 'idle', 18, 21),
        ('Sit type', 'sit_type', 14, -5),
        ('Walk', 'walk', 12, -4),
        ('Celebrate', 'celebrate', 27, 26),
    )
    for i, (label, name, frame, yaw) in enumerate(poses):
        position = SCREEN_X * ((i - 1.5) * 1.44)
        top = podium(position, width=1.23, depth=1.20)
        add_preview_rig(rig, mesh, props, top, yaw, clip_pose(name, frame), ROLES[0][1:-1])
        if name == 'sit_type':
            typing_station(top, yaw)
        caption(label, position + FOREGROUND * 0.735 + Vector((0, 0, 0.09)), 0.11)
    render('poses', (0, 0, 0.75), 6.18, (1760, 800))

    offset, angles = clip_pose('idle', 5)
    angles['head'] = (-4, -1, 0)
    add_preview_rig(rig, mesh, props, Vector((0, 0, 0)), 30, (offset, angles), ROLES[0][1:-1])
    render('face', (0.015, -0.035, 1.485), 1.045, (1120, 910))

    gallery = (
        ('Lanyard', 'lanyard'), ('Base rig', None), ('Headset', 'headset'),
        ('Visor', 'visor'), ('Glasses', 'glasses'), ('Round glasses', 'glasses_round'),
        ('Clipboard', 'clipboard'), ('Book', 'book'), ('Laptop', 'laptop'),
    )
    for i, (label, name) in enumerate(gallery):
        row, col = divmod(i, 3)
        position = SCREEN_X * ((col - 1) * 1.65) + FOREGROUND * ((row - 1) * 2.30)
        top = podium(position, width=1.36, depth=0.94)
        caption(label, position + FOREGROUND * 0.62 + Vector((0, 0, 0.09)), 0.11)
        if name is None:
            add_preview_rig(rig, mesh, props, top, 27, clip_pose('idle', 10))
            continue
        source = props[name]
        prop = source.copy()
        prop.hide_render = False
        scene.collection.objects.link(prop)
        yaw = math.radians(21 if name in {'lanyard', 'headset', 'visor'} else 32)
        rotation = Matrix.Rotation(yaw, 3, 'Z')
        size = 1.65 if name in {'lanyard', 'headset', 'visor'} else 2.2
        vertices = [vertex.co for vertex in source.data.vertices]
        center = Vector(((min(v.x for v in vertices) + max(v.x for v in vertices)) / 2,
                         (min(v.y for v in vertices) + max(v.y for v in vertices)) / 2,
                         min(v.z for v in vertices)))
        prop.rotation_euler.z = yaw
        prop.scale = (size,) * 3
        prop.location = top - rotation @ (center * size)
    render('all', (0, 0, 0.71), 5.38, (1550, 1510))


def require(condition, issue):
    if not condition:
        raise RuntimeError(issue)


def read_glb(relative):
    with open(os.path.join(ao.ASSETS, relative), 'rb') as stream:
        magic, version, length, json_size, kind = struct.unpack('<4sIII4s', stream.read(20))
        require((magic, version, kind) == (b'glTF', 2, b'JSON'), f'Invalid GLB header: {relative}')
        model = json.loads(stream.read(json_size))
        require(length == os.fstat(stream.fileno()).st_size, f'Invalid GLB length: {relative}')
    return model


def node_world_matrices(model):
    nodes = model['nodes']
    matrices = {}

    def visit(index, parent):
        node = nodes[index]
        x, y, z, w = node.get('rotation', (0, 0, 0, 1))
        local = Matrix.LocRotScale(node.get('translation', (0, 0, 0)), Quaternion((w, x, y, z)),
                                   node.get('scale', (1, 1, 1)))
        world = matrices[node['name']] = parent @ local
        for child in node.get('children', []):
            visit(child, world)

    for root in model['scenes'][model['scene']]['nodes']:
        visit(root, Matrix.Identity(4))
    return matrices


def verify_glbs(manifest):
    base = manifest[0]
    for entry in manifest:
        model = read_glb(entry['file'])
        names = {item['name'] for item in model['materials']}
        allowed = BASE_MATERIALS if entry is base else {
            name for name in ao.PALETTE if name.startswith('M_') or name == 'C_accent'
        }
        require(names == set(entry['materials']) and names <= allowed, f'Materials: {entry["file"]}')
        require(not any(key in model for key in ('textures', 'images', 'cameras')),
                f'Unexpected asset data: {entry["file"]}')
        require('KHR_lights_punctual' not in model.get('extensionsUsed', []), f'Lights: {entry["file"]}')
        triangles = sum(model['accessors'][primitive['indices']]['count'] // 3
                        for mesh in model['meshes'] for primitive in mesh['primitives'])
        require(triangles == entry['tris'], f'Triangle count mismatch: {entry["file"]}')
        positions = [model['accessors'][primitive['attributes']['POSITION']]
                     for mesh in model['meshes'] for primitive in mesh['primitives']]
        minimum = [min(item['min'][axis] for item in positions) for axis in range(3)]
        maximum = [max(item['max'][axis] for item in positions) for axis in range(3)]
        require(all(abs(end - start - size) < 0.00051
                    for start, end, size in zip(minimum, maximum, entry['bbox'])),
                f'Bounding box mismatch: {entry["file"]}')
        clips = model.get('animations', [])
        require(sorted(clip['name'] for clip in clips) == sorted(entry['animations']),
                f'Animation names: {entry["file"]}')
        matrices = node_world_matrices(model)
        if entry is base:
            require(triangles <= 1500 and abs(entry['bbox'][1] - 1.70) < 0.001, 'Base size or triangle budget')
            require(abs(minimum[1]) < 1e-5, 'Base soles must touch the floor')
            require((matrices['root'].translation).length < 1e-5, 'Root must be at floor origin')
            for name, (_, position) in SOCKETS.items():
                x, y, z = position
                socket = matrices[name]
                require((socket.translation - Vector((x, z, -y))).length < 1e-5, f'Socket position: {name}')
                require(socket.to_quaternion().angle < 1e-5, f'Socket axes: {name}')
            for clip in clips:
                inputs = [model['accessors'][s['input']] for s in clip['samplers']]
                length = CLIPS[clip['name']]
                require(any(item['count'] == length + 1 for item in inputs), f'Frame count: {clip["name"]}')
                require(min(item['min'][0] for item in inputs) == 0
                        and abs(max(item['max'][0] for item in inputs) - length / FPS) < 1e-5,
                        f'Clip duration: {clip["name"]}')
        else:
            obj = next(node for node in model['nodes'] if 'mesh' in node)
            require(matrices[obj['name']].translation.length < 1e-5, f'Accessory origin: {entry["file"]}')
            require(triangles <= 400, f'Accessory triangle budget: {entry["file"]}')
        print(f'[verify] {entry["file"]}: {triangles} tris, bbox XYZ {entry["bbox"]}, {len(clips)} clips', flush=True)


def verify_import():
    ao.reset_scene()
    scene = bpy.context.scene
    scene.render.fps = FPS
    path = os.path.join(ao.ASSETS, BATCH, 'base.glb')
    require(bpy.ops.import_scene.gltf(filepath=path, bone_heuristic='BLENDER',
                                     disable_bone_shape=True) == {'FINISHED'},
            'Blender could not reimport base.glb')
    rig = next(obj for obj in scene.objects if obj.type == 'ARMATURE')
    animation = rig.animation_data
    require(set(rig.data.bones.keys()) == set(BONES), 'Blender reimported the wrong bones')
    require(set(bpy.data.actions.keys()) == set(CLIPS), 'Blender reimported the wrong actions')
    require(all(bpy.data.objects[name].parent == rig and bpy.data.objects[name].parent_bone == parent
                for name, (parent, _) in SOCKETS.items()), 'Blender socket parenting changed')
    for obj in scene.objects:
        if obj.type != 'MESH':
            continue
        for vertex in obj.data.vertices:
            weights = [group for group in vertex.groups if group.weight > 1e-6]
            require(len(weights) == 1 and abs(weights[0].weight - 1) < 1e-6
                    and obj.vertex_groups[weights[0].group].name in BONES, 'Non-rigid imported vertex')
    for track in animation.nla_tracks:
        track.mute = True
    for action in bpy.data.actions:
        animation.action = action
        slot = next(track.strips[0].action_slot for track in animation.nla_tracks
                    if track.strips[0].action == action)
        animation.action_slot = slot
        first, last = map(round, action.frame_range)
        ends = []
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            world = rig.matrix_world
            root = world @ rig.pose.bones['root'].head
            require(root.length < 1e-5, f'Root moved in {action.name} at {frame}')
            if action.name in SEATED:
                hips = world @ rig.pose.bones['hips'].head
                require(abs(hips.z - SEAT_HEIGHT) < 1e-5, f'Hips height in {action.name} at {frame}')
            if frame in (first, last):
                ends.append([bone.matrix.copy() for bone in rig.pose.bones])
        match = all(abs(a[i][j] - b[i][j]) < 1e-5
                    for a, b in zip(*ends) for i in range(4) for j in range(4))
        require(match == (action.name != 'celebrate'), f'Loop endpoints: {action.name}')
    print('[verify] Blender actions:', ', '.join(bpy.data.actions.keys()), flush=True)
    print('[verify] Blender bones:', ', '.join(rig.data.bones.keys()), flush=True)
    print('[verify] Blender sockets:', ', '.join(SOCKETS), flush=True)
    print('[verify] Rigid weights, loop endings, floor root, and 0.48 m seated hips verified', flush=True)


def main():
    ao.reset_scene()
    bpy.context.scene.render.fps = FPS
    mesh = character_mesh()
    rig = make_rig(mesh)
    make_actions(rig)
    entries = [export_base(rig, mesh)]
    props = make_props()
    for name, obj in props.items():
        entry = ao.export_glb([obj], f'characters/acc_{name}.glb')
        entry.update(animations=[], socket=PROPS[name])
        entries.append(entry)
    ao.write_manifest(BATCH, entries)
    verify_glbs(entries)
    render_previews(rig, mesh, props)
    verify_import()


if __name__ == '__main__':
    ao.run(main)
