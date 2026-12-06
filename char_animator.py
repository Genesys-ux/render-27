"""
Senin 1% — 2.5D Biomechanical Character Rig, Analytic 2-Bone IK, Facial Blinks/Talk & Holographic FX
Mempertahankan 100% hierarki 4-View-Layer (`Col_Head`, `Col_Body_And_Floor`,
`Col_Torso_Outline`, `Col_Torso_Holdout`, `Col_Torso_Outline_Holdout`,
`Col_Limbs_And_Props`, `Col_Back_Props`) saat karakter dianimasikan penuh.
"""

import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, Quaternion
from characters_bpy import CHARACTER_PRESETS, Z_HEAD


def _set_bezier(obj):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in obj.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"


def key_loc(obj, frame, loc=None):
    if loc is not None:
        obj.location = Vector(loc)
    obj.keyframe_insert(data_path="location", frame=int(frame))


def key_rot(obj, frame, rot=None):
    if rot is not None:
        obj.rotation_euler = rot
    obj.keyframe_insert(data_path="rotation_euler", frame=int(frame))


def key_scale(obj, frame, sc=None):
    if sc is not None:
        obj.scale = Vector(sc)
    obj.keyframe_insert(data_path="scale", frame=int(frame))


def _make_capsule_seg(name, r_top, r_bot, length, mat, col, parent):
    """Segmen lengan/kaki sepanjang -Z dari (0,0,0) ke (0,0,-length)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=14,
        radius1=float(r_bot),
        radius2=float(r_top),
        depth=float(length),
    )
    bmesh.ops.translate(bm, vec=(0.0, 0.0, -length * 0.5), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name + "_M")
    bm.to_mesh(m)
    bm.free()
    for p in m.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, m)
    obj.data.materials.append(mat)
    obj.parent = parent
    col.objects.link(obj)
    return obj


def _make_joint_sphere(name, scale, mat, col, parent, loc=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1.0)
    bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name + "_M")
    bm.to_mesh(m)
    bm.free()
    for p in m.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, m)
    obj.location = loc
    obj.data.materials.append(mat)
    obj.parent = parent
    col.objects.link(obj)
    return obj


def _col_obj_names(col):
    return {o.name for o in col.objects}


def rig_character_25d(root, key, cols, pfx=None):
    """
    Membungkus karakter hasil `characters_bpy.build_character(...)` dengan rig hierarkis
    dan sendi 2-segmen IK/FK tanpa mengubah keanggotaan collection 4-View-Layer.
    """
    cfg = CHARACTER_PRESETS[key]
    bw = float(cfg.get("bodyWidth", 1.0))
    pfx = pfx if pfx is not None else f"{key}_"

    col_body = cols["Col_Body_And_Floor"]
    col_t_out = cols["Col_Torso_Outline"]
    col_t_ho = cols["Col_Torso_Holdout"]
    col_to_ho = cols["Col_Torso_Outline_Holdout"]
    col_limbs = cols["Col_Limbs_And_Props"]
    col_back = cols["Col_Back_Props"]
    col_head = cols["Col_Head"]
    col_rig = cols["Col_Rig_And_Lights"]

    # Buat pivot tulang di Col_Rig_And_Lights (tidak ter-holdout & tidak tampil di render)
    pelvis = bpy.data.objects.new(pfx + "Pelvis_Pivot", None)
    pelvis.location = (0.0, 0.0, 0.590)
    pelvis.parent = root
    col_rig.objects.link(pelvis)

    torso = bpy.data.objects.new(pfx + "Torso_Pivot", None)
    torso.location = (0.0, 0.0, 0.0)
    torso.parent = pelvis
    col_rig.objects.link(torso)

    head = bpy.data.objects.new(pfx + "Head_Pivot", None)
    head.location = (0.0, 0.0, 0.560)  # lokal Z -> 0.590 + 0.560 = 1.150 (pangkal leher)
    head.parent = torso
    col_rig.objects.link(head)

    back = bpy.data.objects.new(pfx + "Back_Pivot", None)
    back.location = (0.0, 0.0, 0.0)
    back.parent = torso
    col_rig.objects.link(back)

    head_names = _col_obj_names(col_head)
    back_names = _col_obj_names(col_back)
    torso_names = _col_obj_names(col_body) | _col_obj_names(col_t_out) | _col_obj_names(col_t_ho) | _col_obj_names(col_to_ho)
    limb_names = _col_obj_names(col_limbs)

    # Cari material tinta dari NG_Arm_L sebelum menggantinya
    mat_ink = None
    for ch in list(root.children):
        if ch.name.endswith("NG_Arm_L") and ch.data and len(ch.data.materials) > 0:
            mat_ink = ch.data.materials[0]
            break
    if mat_ink is None:
        mat_ink = bpy.data.materials.get("Mat_Ink") or next((m for m in bpy.data.materials if "Mat_Ink" in m.name), None)

    eyes = []
    catches = []
    mouth_parts = []
    brows = []
    old_static_limbs = []
    hand_props_r = []
    watch_props_l = []
    sandal_l = []
    sandal_r = []

    def _reparent_preserve_origin(obj, new_parent, p_world_local_offset):
        """Ubah parent ke pivot lokal (offset relative terhadap root)."""
        old_loc = obj.location.copy()
        obj.parent = new_parent
        obj.location = old_loc - Vector(p_world_local_offset)

    # Proses seluruh anak langsung dari root
    for ch in list(root.children):
        if ch in (pelvis, torso, head, back):
            continue
        nm = ch.name
        if nm in head_names:
            _reparent_preserve_origin(ch, head, (0.0, 0.0, 1.150))
            short = nm[len(pfx):] if nm.startswith(pfx) else nm
            if short.startswith("Eye_"):
                eyes.append(ch)
            elif short.startswith("Catch"):
                catches.append(ch)
            elif short.startswith("Mouth_") or short.startswith("Smile_") or short.startswith("Teeth"):
                mouth_parts.append(ch)
            elif short.startswith("Brow_"):
                brows.append(ch)
        elif nm in back_names:
            _reparent_preserve_origin(ch, back, (0.0, 0.0, 0.590))
        elif nm in torso_names:
            _reparent_preserve_origin(ch, torso, (0.0, 0.0, 0.590))
        elif nm in limb_names:
            short = nm[len(pfx):] if nm.startswith(pfx) else nm
            if short in ("NG_Arm_L", "NG_Arm_R", "NG_Leg_L", "NG_Leg_R", "NG_Hand_L", "NG_Hand_R", "NG_Foot_L", "NG_Foot_R"):
                old_static_limbs.append(ch)
            elif any(k in short for k in ("NB_Pivot", "Folders_Pivot", "Tumbler_Pivot", "Kopi_Pivot", "PaperCup_Pivot")):
                hand_props_r.append(ch)
            elif "Exec_Watch" in short:
                watch_props_l.append(ch)
            elif short.endswith("_L") and "Sandal_" in short:
                sandal_l.append(ch)
            elif short.endswith("_R") and "Sandal_" in short:
                sandal_r.append(ch)
            else:
                _reparent_preserve_origin(ch, torso, (0.0, 0.0, 0.590))

    # Hapus anggota gerak statis lama
    for ob in old_static_limbs:
        bpy.data.objects.remove(ob, do_unlink=True)

    # Bangun lengan 2-segmen (L & R) di col_limbs, ter-parent ke torso
    arm_l1, arm_l2 = 0.215, 0.215
    arms = {}
    for s, sx in [("L", -1.0), ("R", 1.0)]:
        sh_loc = Vector((sx * 0.186 * bw, 0.0, 0.425))  # world Z = 1.015
        up = bpy.data.objects.new(pfx + f"ArmUp_{s}_Pivot", None)
        up.location = sh_loc
        up.parent = torso
        col_rig.objects.link(up)
        _make_joint_sphere(pfx + f"ShoulderJ_{s}", (0.024, 0.024, 0.024), mat_ink, col_limbs, up)
        _make_capsule_seg(pfx + f"ArmUp_{s}", 0.022, 0.021, arm_l1, mat_ink, col_limbs, up)

        lo = bpy.data.objects.new(pfx + f"ArmLo_{s}_Pivot", None)
        lo.location = (0.0, 0.0, -arm_l1)
        lo.parent = up
        col_rig.objects.link(lo)
        _make_joint_sphere(pfx + f"ElbowJ_{s}", (0.022, 0.022, 0.022), mat_ink, col_limbs, lo)
        _make_capsule_seg(pfx + f"ArmLo_{s}", 0.021, 0.019, arm_l2, mat_ink, col_limbs, lo)

        hd = bpy.data.objects.new(pfx + f"Hand_{s}_Pivot", None)
        hd.location = (0.0, 0.0, -arm_l2)
        hd.parent = lo
        col_rig.objects.link(hd)
        _make_joint_sphere(pfx + f"Hand_{s}", (0.035, 0.033, 0.031), mat_ink, col_limbs, hd)

        arms[s] = {"up": up, "lo": lo, "end": hd, "origin": sh_loc, "l1": arm_l1, "l2": arm_l2}

    # Bangun kaki 2-segmen (L & R) di col_limbs, ter-parent ke pelvis
    leg_l1, leg_l2 = 0.285, 0.282
    legs = {}
    for s, sx in [("L", -1.0), ("R", 1.0)]:
        hp_loc = Vector((sx * 0.082, 0.0, 0.0))  # world Z = 0.590
        up = bpy.data.objects.new(pfx + f"LegUp_{s}_Pivot", None)
        up.location = hp_loc
        up.parent = pelvis
        col_rig.objects.link(up)
        _make_joint_sphere(pfx + f"HipJ_{s}", (0.025, 0.025, 0.025), mat_ink, col_limbs, up)
        _make_capsule_seg(pfx + f"LegUp_{s}", 0.025, 0.022, leg_l1, mat_ink, col_limbs, up)

        lo = bpy.data.objects.new(pfx + f"LegLo_{s}_Pivot", None)
        lo.location = (0.0, 0.0, -leg_l1)
        lo.parent = up
        col_rig.objects.link(lo)
        _make_joint_sphere(pfx + f"KneeJ_{s}", (0.022, 0.022, 0.022), mat_ink, col_limbs, lo)
        _make_capsule_seg(pfx + f"LegLo_{s}", 0.021, 0.018, leg_l2, mat_ink, col_limbs, lo)

        ft = bpy.data.objects.new(pfx + f"Foot_{s}_Pivot", None)
        ft.location = (0.0, 0.0, -leg_l2)
        ft.parent = lo
        col_rig.objects.link(ft)
        _make_joint_sphere(pfx + f"Foot_{s}", (0.028, 0.060, 0.020), mat_ink, col_limbs, ft, loc=(0.0, -0.030, 0.0))

        legs[s] = {"up": up, "lo": lo, "end": ft, "origin": hp_loc, "l1": leg_l1, "l2": leg_l2}

    # Pindahkan hand props & sandal agar mengikuti sendi secara presisi
    for ob in hand_props_r:
        ob.parent = arms["R"]["end"]
        ob.location = (0.0, -0.028, 0.036)
        ob.rotation_euler = (0.12, 0.0, 0.0)
    for ob in watch_props_l:
        ob.parent = arms["L"]["end"]
        ob.location = (-0.016, -0.004, 0.018)
    for ob, ft, fx in [(sandal_l, legs["L"]["end"], -0.082), (sandal_r, legs["R"]["end"], 0.082)]:
        for s_obj in ob:
            old_loc = s_obj.location.copy()
            s_obj.parent = ft
            s_obj.location = (old_loc.x - fx, old_loc.y, old_loc.z - 0.023)

    # Buat mouth_pivot di Head_Pivot agar bicara / chatter berputar alami di area mulut
    mouth_pivot = None
    if mouth_parts:
        mouth_pivot = bpy.data.objects.new(pfx + "Mouth_Pivot", None)
        mouth_pivot.location = (0.0, -0.34, Z_HEAD - 0.112 - 1.150)
        mouth_pivot.parent = head
        col_rig.objects.link(mouth_pivot)
        for mp in mouth_parts:
            old_l = mp.location.copy()
            mp.parent = mouth_pivot
            mp.location = old_l - mouth_pivot.location

    rig = {
        "key": key,
        "pfx": pfx,
        "bw": bw,
        "root": root,
        "pelvis": pelvis,
        "torso": torso,
        "head": head,
        "back": back,
        "arms": arms,
        "legs": legs,
        "eyes": eyes,
        "catches": catches,
        "mouth_pivot": mouth_pivot,
        "brows": brows,
        "cols": cols,
        "hand_r_props": hand_props_r,
    }
    set_pose_stand(rig, frame=1)
    return rig


def pose_limb_ik(rig, side, is_arm, target_in_parent, pole_dir, frame, end_rot=(0.0, 0.0, 0.0)):
    """Analytic 2-Bone IK (Law of Cosines) bebas tekukan terbalik / silang X."""
    chain = rig["arms"][side] if is_arm else rig["legs"][side]
    orig = chain["origin"]
    l1, l2 = chain["l1"], chain["l2"]
    t_vec = Vector(target_in_parent) - orig
    dist = t_vec.length
    min_d = abs(l1 - l2) + 0.025
    max_d = (l1 + l2) - 0.004
    dist_c = max(min_d, min(max_d, dist))
    d_hat = t_vec.normalized() if dist > 1e-5 else Vector((0.0, 0.0, -1.0))

    cos_a = max(-1.0, min(1.0, (l1 * l1 + dist_c * dist_c - l2 * l2) / (2.0 * l1 * dist_c)))
    ang_a = math.acos(cos_a)

    # Ortogonalisasikan pole_dir terhadap d_hat
    p_vec = Vector(pole_dir)
    p_ortho = p_vec - d_hat * p_vec.dot(d_hat)
    if p_ortho.length < 1e-5:
        p_ortho = Vector((0.0, 1.0 if is_arm else -1.0, 0.0))
    p_ortho.normalize()

    elbow_pos = d_hat * (l1 * math.cos(ang_a)) + p_ortho * (l1 * math.sin(ang_a))
    u1 = elbow_pos.normalized()
    end_pos = d_hat * dist_c
    u2 = (end_pos - elbow_pos).normalized()

    # Orientasikan sumbu lokal -Z segmen atas menuju u1 dan pastikan kaki menghadap -Y (depan):
    # Untuk kaki (lutut menekuk ke depan -Y), -p_ortho ~ +Y lokal; untuk lengan (siku ke belakang +Y), p_ortho ~ +Y lokal.
    y_hint = p_ortho if is_arm else -p_ortho
    x_side = y_hint.cross(-u1)
    if x_side.length < 1e-5:
        x_side = Vector((1.0, 0.0, 0.0))
    x_side.normalize()
    y_fix1 = (-u1).cross(x_side).normalized()
    # Basis kolom: X = x_side, Y = y_fix1, Z = -u1
    mat_up = Matrix((
        (x_side.x, y_fix1.x, -u1.x),
        (x_side.y, y_fix1.y, -u1.y),
        (x_side.z, y_fix1.z, -u1.z),
    ))
    q_up = mat_up.to_quaternion()

    # Hitung rotasi lokal segmen bawah relatif terhadap segmen atas (sumbu engsel x_side sama -> bebas twist)
    y_fix2 = (-u2).cross(x_side).normalized()
    mat_lo_w = Matrix((
        (x_side.x, y_fix2.x, -u2.x),
        (x_side.y, y_fix2.y, -u2.y),
        (x_side.z, y_fix2.z, -u2.z),
    ))
    mat_lo_local = mat_up.transposed() @ mat_lo_w
    q_lo = mat_lo_local.to_quaternion()

    chain["up"].rotation_mode = "XYZ"
    chain["lo"].rotation_mode = "XYZ"
    chain["end"].rotation_mode = "XYZ"

    key_rot(chain["up"], frame, q_up.to_euler("XYZ"))
    key_rot(chain["lo"], frame, q_lo.to_euler("XYZ"))
    key_rot(chain["end"], frame, end_rot)


def _eval_vec(obj, attr_name, default_vec, frame):
    val = list(default_vec)
    ad = obj.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            if fc.data_path == attr_name and 0 <= fc.array_index < len(val):
                val[fc.array_index] = fc.evaluate(float(frame))
    return val


def _eval_local_mat(obj, frame):
    from mathutils import Euler
    loc = _eval_vec(obj, "location", obj.location, frame)
    rot = _eval_vec(obj, "rotation_euler", obj.rotation_euler, frame)
    sc = _eval_vec(obj, "scale", obj.scale, frame)
    mode = obj.rotation_mode if obj.rotation_mode in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX") else "XYZ"
    m_t = Matrix.Translation(Vector(loc))
    m_r = Euler(rot, mode).to_matrix().to_4x4()
    m_s = Matrix.Diagonal((sc[0], sc[1], sc[2], 1.0))
    return m_t @ m_r @ m_s


def _eval_world_mat(obj, frame):
    chain = []
    cur = obj
    while cur is not None:
        chain.append(cur)
        cur = cur.parent
    m = Matrix.Identity(4)
    for node in reversed(chain):
        m = m @ node.matrix_parent_inverse @ _eval_local_mat(node, frame)
    return m


def pose_hand_to_world(rig, side, world_pt, pole_dir, frame, end_rot=(0.0, 0.0, 0.0)):
    """Arahkan tangan langsung ke koordinat dunia 3D tepat pada prop (keyboard, gelas, HP, map)."""
    m_torso = _eval_world_mat(rig["torso"], frame)
    local_pt = m_torso.inverted() @ Vector(world_pt)
    pose_limb_ik(rig, side, True, local_pt, pole_dir, frame, end_rot=end_rot)


def set_pose_stand(rig, frame, slouch=0.0, arm_l=None, arm_r=None):
    """Postur berdiri natural dengan kaki menapak Z=0.023 dan lengan rileks."""
    bw = rig["bw"]
    key_loc(rig["pelvis"], frame, (0.0, 0.0, 0.590))
    key_rot(rig["pelvis"], frame, (0.0, 0.0, 0.0))
    key_rot(rig["torso"], frame, (math.radians(8.0 * slouch), 0.0, 0.0))
    key_rot(rig["head"], frame, (math.radians(10.0 * slouch), 0.0, 0.0))

    pose_limb_ik(rig, "L", False, (-0.084, -0.010, -0.564), (-0.15, -1.0, 0.0), frame)
    pose_limb_ik(rig, "R", False, (0.084, -0.010, -0.564), (0.15, -1.0, 0.0), frame)

    al = arm_l or (-0.235 * bw, -0.045, 0.035)
    ar = arm_r or (0.235 * bw, -0.045, 0.035)
    pose_limb_ik(rig, "L", True, al, (-0.55, 0.85, 0.0), frame)
    pose_limb_ik(rig, "R", True, ar, (0.55, 0.85, 0.0), frame)


def set_pose_sit(rig, frame, seat_h=0.48, lean_x_deg=8.0, arm_l=None, arm_r=None):
    """Postur duduk presisi di atas permukaan kursi/bangku (anti-tembus alas duduk)."""
    bw = rig["bw"]
    pelvis_z = max(0.36, seat_h + 0.04)
    key_loc(rig["pelvis"], frame, (0.0, 0.0, pelvis_z))
    key_rot(rig["pelvis"], frame, (0.0, 0.0, 0.0))
    key_rot(rig["torso"], frame, (math.radians(lean_x_deg), 0.0, 0.0))
    key_rot(rig["head"], frame, (math.radians(lean_x_deg * 0.5), 0.0, 0.0))

    foot_z = -(pelvis_z - 0.025)
    pose_limb_ik(rig, "L", False, (-0.095, -0.245, foot_z), (-0.12, -1.0, 0.25), frame)
    pose_limb_ik(rig, "R", False, (0.095, -0.245, foot_z), (0.12, -1.0, 0.25), frame)

    al = arm_l or (-0.205 * bw, -0.24, 0.16)
    ar = arm_r or (0.205 * bw, -0.24, 0.16)
    pose_limb_ik(rig, "L", True, al, (-0.5, 0.85, -0.2), frame)
    pose_limb_ik(rig, "R", True, ar, (0.5, 0.85, -0.2), frame)


def apply_breathing_and_blinks(rig, f_start, f_end, rate=1.0, seed=0):
    """Napas halus bahu/torso + kedipan mata alami asinkron antarkarakter."""
    rng = random.Random(100 + seed)
    # Kedip mata berkala setiap ~55-95 frame
    f = f_start + rng.randint(12, 34)
    eye_objs = rig["eyes"] + rig["catches"]
    while f < f_end - 8:
        for eo in eye_objs:
            key_scale(eo, f - 2, (1.0, 1.0, 1.0))
            key_scale(eo, f, (1.06, 1.0, 0.08))
            key_scale(eo, f + 3, (1.0, 1.0, 1.0))
        f += rng.randint(52, 92)

    # Ayunan napas halus kepala
    step = max(14, int(round(20 / max(0.5, rate))))
    for fi in range(f_start, f_end + 1, step):
        ph = ((fi - f_start) / step) * math.pi
        dz = 0.008 * math.sin(ph)
        key_loc(rig["head"], fi, (0.0, 0.0, 0.560 + dz))


def _shortest_angle_target(a0, a1):
    """Kembalikan target sudut terdekat dari a0 agar rotasi Z tidak memutar >180 derajat."""
    diff = (a1 - a0 + math.pi) % (2.0 * math.pi) - math.pi
    return a0 + diff


def animate_walk_cycle(rig, f_start, f_end, p_start, p_end, rot_z_start=None, rot_z_end=None, cycle_frames=16, stride=0.17, lift=0.075, backward=False, auto_face=True):
    """Siklus jalan 2-langkah alami: otomatis menghadap arah langkah (kecuali backward=True), ayunan tumit & lengan."""
    bw = rig["bw"]
    p0, p1 = Vector(p_start), Vector(p_end)
    delta = p1 - p0
    horiz_len = math.hypot(delta.x, delta.y)

    if auto_face and not backward and horiz_len > 1e-4:
        walk_rz = math.atan2(delta.x, -delta.y)
    elif rot_z_start is not None:
        walk_rz = rot_z_start
    else:
        walk_rz = rig["root"].rotation_euler.z

    rz0 = walk_rz if rot_z_start is None else rot_z_start
    walk_rz_near = _shortest_angle_target(rz0, walk_rz)
    rz1 = walk_rz_near if rot_z_end is None else _shortest_angle_target(walk_rz_near, rot_z_end)

    turn_f = min(6, max(2, (f_end - f_start) // 4))
    key_loc(rig["root"], f_start, p0)
    key_rot(rig["root"], f_start, (0.0, 0.0, rz0))
    if abs(walk_rz_near - rz0) > 1e-3 and f_start + turn_f < f_end:
        key_rot(rig["root"], f_start + turn_f, (0.0, 0.0, walk_rz_near))
    if abs(rz1 - walk_rz_near) > 1e-3 and f_end - turn_f > f_start + turn_f:
        key_rot(rig["root"], f_end - turn_f, (0.0, 0.0, walk_rz_near))
    key_loc(rig["root"], f_end, p1)
    key_rot(rig["root"], f_end, (0.0, 0.0, rz1))

    dir_sgn = -1.0 if backward else 1.0
    step_f = max(3, cycle_frames // 4)
    for f in range(f_start, f_end + 1, step_f):
        phase = ((f - f_start) / cycle_frames) * 2.0 * math.pi
        s_ph = math.sin(phase) * dir_sgn
        c_ph = math.cos(phase)

        bob = abs(math.sin(phase)) * 0.026
        sway_x = 0.014 * math.sin(phase)
        key_loc(rig["pelvis"], f, (sway_x, 0.0, 0.590 + bob))
        key_rot(rig["pelvis"], f, (0.0, 0.0, 0.05 * math.sin(phase)))
        key_rot(rig["torso"], f, (math.radians(8.0 if not backward else -6.0), 0.0, -0.06 * math.sin(phase)))
        key_rot(rig["head"], f, (math.radians(-4.0 if not backward else 4.0), 0.0, 0.04 * math.sin(phase)))

        if rig["back"].children:
            key_loc(rig["back"], f, (0.0, 0.0, -0.015 * abs(math.cos(phase))))

        lz_lift = max(0.0, math.cos(phase)) * lift
        rz_lift = max(0.0, -math.cos(phase)) * lift
        l_pitch = math.radians(14.0 * math.sin(phase) * dir_sgn)
        r_pitch = math.radians(-14.0 * math.sin(phase) * dir_sgn)
        pose_limb_ik(rig, "L", False, (-0.086, -stride * s_ph, -0.562 + lz_lift), (-0.12, -1.0, 0.0), f, end_rot=(l_pitch, 0.0, 0.0))
        pose_limb_ik(rig, "R", False, (0.086, stride * s_ph, -0.562 + rz_lift), (0.12, -1.0, 0.0), f, end_rot=(r_pitch, 0.0, 0.0))

        # Ayunan lengan berlawanan kaki
        arm_sw = 0.16 * s_ph
        pose_limb_ik(rig, "L", True, (-0.235 * bw, -0.04 + arm_sw, 0.04 + 0.02 * c_ph), (-0.5, 0.85, 0.0), f)
        if not rig["hand_r_props"]:
            pose_limb_ik(rig, "R", True, (0.235 * bw, -0.04 - arm_sw, 0.04 - 0.02 * c_ph), (0.5, 0.85, 0.0), f)


def animate_mouth_chatter(rig, f_start, f_end, step=3, amp=0.55):
    mp = rig.get("mouth_pivot")
    if not mp:
        return
    key_scale(mp, f_start - 1, (1.0, 1.0, 1.0))
    for i, f in enumerate(range(f_start, f_end + 1, step)):
        sz = 1.0 + amp if (i % 2 == 0) else 0.72
        sx = 0.92 if (i % 2 == 0) else 1.08
        key_scale(mp, f, (sx, 1.0, sz))
    key_scale(mp, f_end + 2, (1.0, 1.0, 1.0))


def finalize_rig_fcurves(rig):
    objs = [rig["root"], rig["pelvis"], rig["torso"], rig["head"], rig["back"], rig["mouth_pivot"]]
    objs.extend(rig["eyes"])
    objs.extend(rig["catches"])
    for ch in list(rig["arms"].values()) + list(rig["legs"].values()):
        objs.extend([ch["up"], ch["lo"], ch["end"]])
    for ob in objs:
        _set_bezier(ob)


def _make_emissive(name, hex_col, strength=3.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    h = hex_col.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in rgb)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*lin, 1.0)
    em.inputs["Strength"].default_value = float(strength)
    l.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def build_holo_battery(col_head, parent=None):
    """Ikon baterai holografis melayang (1% merah -> 15% hijau) selalu tegak terbaca."""
    col_rig = bpy.data.collections.get("Col_Rig_And_Lights") or col_head
    piv = bpy.data.objects.new("Holo_Battery_Pivot", None)
    piv.location = (0.0, 0.0, 1.85)
    piv.scale = (0.001, 0.001, 0.001)
    if parent is not None:
        piv.parent = parent
    col_rig.objects.link(piv)

    m_frame = _make_emissive("Mat_Holo_BatFrame", "#111827", strength=1.2)
    m_rim = _make_emissive("Mat_Holo_BatRim", "#F8FAFC", strength=2.6)
    m_red = _make_emissive("Mat_Holo_BatRed", "#FF2E2E", strength=4.2)
    m_green = _make_emissive("Mat_Holo_BatGreen", "#22C55E", strength=4.5)

    def _box(nm, mat, loc, sc, parent=piv):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=sc, verts=bm.verts)
        m = bpy.data.meshes.new(nm + "_M")
        bm.to_mesh(m); bm.free()
        ob = bpy.data.objects.new(nm, m)
        ob.location = loc
        ob.data.materials.append(mat)
        ob.visible_shadow = False
        ob.parent = parent
        col_head.objects.link(ob)
        return ob

    def _txt(nm, body, mat, loc, sz=0.078):
        cd = bpy.data.curves.new(nm + "_C", type="FONT")
        cd.body = body
        cd.size = sz
        cd.extrude = 0.004
        cd.align_x = "CENTER"
        cd.align_y = "CENTER"
        ob = bpy.data.objects.new(nm, cd)
        ob.location = loc
        ob.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
        ob.data.materials.append(mat)
        ob.visible_shadow = False
        ob.parent = piv
        col_head.objects.link(ob)
        return ob

    _box("Holo_BatBody", m_frame, (0.0, 0.0, 0.0), (0.24, 0.036, 0.12))
    _box("Holo_BatRimT", m_rim, (0.0, -0.019, 0.056), (0.248, 0.010, 0.012))
    _box("Holo_BatRimB", m_rim, (0.0, -0.019, -0.056), (0.248, 0.010, 0.012))
    _box("Holo_BatRimL", m_rim, (-0.118, -0.019, 0.0), (0.012, 0.010, 0.122))
    _box("Holo_BatRimR", m_rim, (0.118, -0.019, 0.0), (0.012, 0.010, 0.122))
    _box("Holo_BatTip", m_rim, (0.134, 0.0, 0.0), (0.026, 0.028, 0.056))

    bar_red = _box("Holo_BatBarRed", m_red, (-0.084, -0.021, 0.0), (0.038, 0.014, 0.084))
    bars_green = []
    for i, bx in enumerate([-0.084, -0.034, 0.016, 0.066]):
        bars_green.append(_box(f"Holo_BatBarGreen_{i}", m_green, (bx, -0.021, 0.0), (0.038, 0.014, 0.084)))

    txt_1 = _txt("Holo_Txt_1", "1%", m_red, (0.028, -0.026, 0.0), sz=0.072)
    txt_15 = _txt("Holo_Txt_15", "15%", m_green, (0.0, -0.026, 0.108), sz=0.076)

    return {
        "pivot": piv,
        "bar_red": bar_red,
        "bars_green": bars_green,
        "txt_1": txt_1,
        "txt_15": txt_15,
    }


def add_head_steam_puffs(head_pivot, col_head):
    """Kepulan uap komik di atas kepala saat 'Otak ngebul'."""
    m_steam = _make_emissive("Mat_Comic_Steam", "#E2E8F0", strength=1.4)
    puffs = []
    for i in range(6):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.048 + (i % 2) * 0.016)
        m = bpy.data.meshes.new(f"HeadSteam_{i}_M")
        bm.to_mesh(m); bm.free()
        ob = bpy.data.objects.new(f"HeadSteam_{i}", m)
        ob.data.materials.append(m_steam)
        ob.visible_shadow = False
        ob.parent = head_pivot
        ob.location = (math.sin(i * 1.4) * 0.14, 0.0, 0.48)
        ob.scale = (0.001, 0.001, 0.001)
        col_head.objects.link(ob)
        puffs.append(ob)
    return puffs


def add_sweat_drop(head_pivot, col_head):
    """Tetes keringat komik di pelipis Bima saat disemprot Bu Ratna."""
    m_sw = _make_emissive("Mat_Comic_Sweat", "#7DD3FC", strength=1.6)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.028, radius2=0.002, depth=0.075)
    m = bpy.data.meshes.new("Comic_Sweat_M")
    bm.to_mesh(m); bm.free()
    ob = bpy.data.objects.new("Comic_SweatDrop", m)
    ob.data.materials.append(m_sw)
    ob.visible_shadow = False
    ob.parent = head_pivot
    ob.location = (0.31, -0.14, 0.30)
    ob.scale = (0.001, 0.001, 0.001)
    col_head.objects.link(ob)
    return ob
