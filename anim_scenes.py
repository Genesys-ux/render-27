"""
Senin 1% — Master 75-Second (1,800 Frames @ 24 fps, 9:16 Vertical) Animation Choreographer & Chunk Renderer

Mengintegrasikan 6 karakter 2.5D (4-View-Layer outline hierarchy + 2-Bone IK rig),
3 Environment 3D (Kost, Kantor Siang->Malam, Warkop Gerimis), 35+ gerakan kamera dinamis,
efek kemunculan properti selektif, ikon baterai holografis 1% -> 15%, serta sinkronisasi VO 24 fps.

Penggunaan:
  blender --background --python anim_scenes.py -- --mode preview_keyframes --samples 10
  blender --background --python anim_scenes.py -- --mode render_chunk --chunk 0 --total-chunks 15 --res 720x1280 --samples 10 --out-dir frames_out
"""

import argparse
import math
import os
import sys
import numpy as np
import bpy
import bmesh
from mathutils import Vector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from env_common import (
    ensure_col,
    move_to_col,
    prepare_cycles_render,
    reset_env_scene,
)
from env_kost import build_env_kost
from env_kantor import build_env_kantor
from env_warkop import build_env_warkop
from characters_bpy import build_character, setup_4layer_3d_compositor, update_cycles_sun_dir
from char_animator import (
    rig_character_25d,
    pose_limb_ik,
    pose_hand_to_world,
    set_pose_stand,
    set_pose_sit,
    apply_breathing_and_blinks,
    animate_walk_cycle,
    animate_mouth_chatter,
    finalize_rig_fcurves,
    build_holo_battery,
    add_head_steam_puffs,
    add_sweat_drop,
    key_loc,
    key_rot,
    key_scale,
    _set_bezier,
)

FPS = 24
TOTAL_FRAMES = 1800

ACT_RANGES = {
    1: (1, 432),       # 00:00 - 00:18: Kamar Kost + Lorong Kost
    2: (433, 1152),    # 00:18 - 00:48: Kantor Open-Space (Siang -> Malam Time-Lapse)
    3: (1153, 1800),   # 00:48 - 01:15: Warung Kopi Pinggir Jalan (Gerimis -> Penutup)
}


# ====================================================================
# CAMERA RIG & SMOOTH CONTINUOUS MOTION HELPERS
# ====================================================================
def setup_camera_rig(scene):
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)
    cam_data = bpy.data.cameras.new("Main_Cam_9x16")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 180.0
    cam_data.lens = 32.0

    cam_obj = bpy.data.objects.new("Main_Cam_9x16", cam_data)
    move_to_col(cam_obj, col_rig)
    scene.camera = cam_obj

    tgt = bpy.data.objects.new("Cam_Target", None)
    move_to_col(tgt, col_rig)

    con = cam_obj.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return cam_obj, tgt


def add_cam_key(cam_obj, tgt_obj, frame, cam_loc, tgt_loc, lens=32.0, roll_deg=0.0):
    cam_obj.location = Vector(cam_loc)
    tgt_obj.location = Vector(tgt_loc)
    cam_obj.data.lens = float(lens)
    cam_obj.keyframe_insert(data_path="location", frame=int(frame))
    tgt_obj.keyframe_insert(data_path="location", frame=int(frame))
    cam_obj.data.keyframe_insert(data_path="lens", frame=int(frame))
    # Subtle camera Dutch-tilt via rotation delta when needed
    cam_obj.delta_rotation_euler = (0.0, 0.0, math.radians(roll_deg))
    cam_obj.keyframe_insert(data_path="delta_rotation_euler", frame=int(frame))


def finalize_cam_fcurves(cam_obj, tgt_obj):
    _set_bezier(cam_obj)
    _set_bezier(tgt_obj)
    if cam_obj.data.animation_data and cam_obj.data.animation_data.action:
        for fc in cam_obj.data.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"


def add_compositor_fade_out(scene, f_start=1765, f_end=1800):
    """Tambahkan Fade-to-Black halus di ujung node compositor tanpa merusak 4-View-Layer."""
    nt = scene.node_tree
    comp = next((nd for nd in nt.nodes if nd.type == "COMPOSITE"), None)
    if not comp or not comp.inputs["Image"].is_linked:
        return
    src_sock = comp.inputs["Image"].links[0].from_socket
    mix_blk = nt.nodes.new("CompositorNodeMixRGB")
    mix_blk.blend_type = "MIX"
    mix_blk.inputs[2].default_value = (0.0, 0.0, 0.0, 1.0)
    mix_blk.inputs["Fac"].default_value = 0.0
    mix_blk.inputs["Fac"].keyframe_insert(data_path="default_value", frame=1)
    mix_blk.inputs["Fac"].keyframe_insert(data_path="default_value", frame=f_start)
    mix_blk.inputs["Fac"].default_value = 1.0
    mix_blk.inputs["Fac"].keyframe_insert(data_path="default_value", frame=f_end)
    nt.links.new(src_sock, mix_blk.inputs[1])
    nt.links.new(mix_blk.outputs["Image"], comp.inputs["Image"])


def animate_holo_battery_states(bat, f_ranges):
    """Kelola pop-up, blink, menyusut, & charge-up 1% -> 15%."""
    piv = bat["pivot"]
    bar_red = bat["bar_red"]
    bars_g = bat["bars_green"]
    txt_1 = bat["txt_1"]
    txt_15 = bat["txt_15"]

    def _set_mode(f, is_green, bars_count=1):
        # Hide/show using scale 0.001 vs 1.0 (works in both EEVEE & Cycles cleanly)
        s_red = (1.0, 1.0, 1.0) if not is_green else (0.001, 0.001, 0.001)
        s_g_txt = (1.0, 1.0, 1.0) if is_green else (0.001, 0.001, 0.001)
        key_scale(bar_red, f, s_red)
        key_scale(txt_1, f, s_red)
        key_scale(txt_15, f, s_g_txt)
        for i, bg in enumerate(bars_g):
            on = is_green and (i < bars_count)
            key_scale(bg, f, (1.0, 1.0, 1.0) if on else (0.001, 0.001, 0.001))

    if "act1" in f_ranges:
        # Hook: Pop-up reveal F14 -> overshoot F20 -> settle F25
        _set_mode(1, False)
        key_scale(piv, 1, (0.001, 0.001, 0.001))
        key_scale(piv, 13, (0.001, 0.001, 0.001))
        key_scale(piv, 20, (1.28, 1.28, 1.28))
        key_scale(piv, 26, (1.0, 1.0, 1.0))
        # Red low-batt blink
        for fb in range(28, 430, 14):
            key_scale(bar_red, fb, (1.0, 1.0, 1.0))
            key_scale(bar_red, fb + 6, (0.15, 0.15, 0.15))

    if "act2" in f_ranges:
        _set_mode(433, False)
        key_scale(piv, 433, (0.95, 0.95, 0.95))
        # Normal blink F433-F700
        for fb in range(440, 700, 12):
            key_scale(bar_red, fb, (1.0, 1.0, 1.0))
            key_scale(bar_red, fb + 5, (0.12, 0.12, 0.12))
        # Frantic fast blink & shrink F700-F840 ("baterai makin sekarat")
        for fb in range(700, 845, 6):
            key_scale(bar_red, fb, (1.0, 1.0, 1.0))
            key_scale(bar_red, fb + 3, (0.08, 0.08, 0.08))
        key_scale(piv, 700, (0.95, 0.95, 0.95))
        key_scale(piv, 840, (0.62, 0.62, 0.62))
        # Dim dying flicker during overtime F845-F1152
        for fb in range(850, 1148, 22):
            key_scale(bar_red, fb, (0.85, 0.85, 0.85))
            key_scale(bar_red, fb + 10, (0.05, 0.05, 0.05))

    if "act3" in f_ranges:
        # Tired 1% dim -> green charge-up 1% -> 15% at F1595!
        _set_mode(1153, False)
        key_scale(piv, 1153, (0.72, 0.72, 0.72))
        for fb in range(1160, 1585, 18):
            key_scale(bar_red, fb, (0.90, 0.90, 0.90))
            key_scale(bar_red, fb + 8, (0.12, 0.12, 0.12))

        # Transisi ajaib tepat saat "ding!" (F1595)
        _set_mode(1593, False)
        _set_mode(1595, True, bars_count=1)
        key_scale(piv, 1592, (0.72, 0.72, 0.72))
        key_scale(piv, 1598, (1.26, 1.26, 1.26))
        key_scale(piv, 1606, (1.08, 1.08, 1.08))

        _set_mode(1612, True, bars_count=2)
        _set_mode(1630, True, bars_count=3)
        _set_mode(1650, True, bars_count=4)
        key_scale(piv, 1652, (1.18, 1.18, 1.18))
        key_scale(piv, 1662, (1.05, 1.05, 1.05))

    _set_bezier(piv)


def _isolate_translucent_fx(scene, cols):
    """Pindahkan mesh transparan (GodRay, SunBeam, kaca, hujan, riak) ke Col_Env_FX agar tidak melubangi Holdout karakter."""
    fx_col = bpy.data.collections.get("Col_Env_FX")
    if fx_col is None:
        fx_col = bpy.data.collections.new("Col_Env_FX")
        scene.collection.children.link(fx_col)

    fx_keywords = ("GodRay", "SunBeam", "WinGlass", "FrostTop", "RainStreak", "PuddleRipple", "WaterDrop", "BokehOrb")
    fx_mat_keys = ("Mat_GodRay", "Mat_Warkop_Rain", "Mat_Warkop_Ripple", "Mat_Bokeh")
    for ob in list(bpy.data.objects):
        mat_hit = False
        if ob.data and hasattr(ob.data, "materials"):
            mat_hit = any(m and any(mk in m.name for mk in fx_mat_keys) for m in ob.data.materials)
        if mat_hit or any(k in ob.name for k in fx_keywords):
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            fx_col.objects.link(ob)

    # Render Col_Env_FX di VL_Body saja; matikan (exclude=True, holdout=False) pada 3 layer karakter
    for vl_name in ("VL_Body", "VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"):
        vl = scene.view_layers.get(vl_name)
        if not vl:
            continue
        for lc in vl.layer_collection.children:
            if lc.name == "Col_Env_FX":
                if vl_name == "VL_Body":
                    lc.exclude = False
                    if hasattr(lc, "holdout"):
                        lc.holdout = False
                else:
                    lc.exclude = True
                    if hasattr(lc, "holdout"):
                        lc.holdout = False


def _group_objects_under_pivot(name, obj_names, col_target, pivot_loc, parent=None):
    """Kelompokkan objek existing environment ke pivot animasi tanpa memindah collection."""
    piv = bpy.data.objects.new(name, None)
    piv.location = Vector(pivot_loc)
    col_rig = bpy.data.collections.get("Col_Rig_And_Lights") or col_target
    col_rig.objects.link(piv)
    if parent is not None:
        piv.parent = parent
    bpy.context.view_layer.update()
    for onm in obj_names:
        ob = bpy.data.objects.get(onm)
        if ob is None:
            continue
        mw = ob.matrix_world.copy()
        ob.parent = piv
        ob.matrix_parent_inverse = piv.matrix_world.inverted()
        ob.matrix_world = mw
    return piv


# ====================================================================
# ACT 1: KAMAR KOST & LORONG KOST (F1 - F432)
# ====================================================================
def build_act1_kost(scene, samples=10):
    info = build_env_kost(scene)
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    cam, tgt = setup_camera_rig(scene)

    # 1. Karakter: Bima & Bu Ratna
    bima_root = build_character("bima", location=(1.04, 0.94, 0.54), rot_z=0.0, collections=cols, single_layer_3d=False)
    bima = rig_character_25d(bima_root, "bima", cols)

    ratna_root = build_character("bu_ratna", location=(-1.92, 1.65, 0.0), rot_z=0.0, collections=cols, single_layer_3d=False)
    ratna = rig_character_25d(ratna_root, "bu_ratna", cols)

    bat = build_holo_battery(cols["Col_Head"])
    animate_holo_battery_states(bat, {"act1": True})
    sweat = add_sweat_drop(bima["head"], cols["Col_Head"])

    # --- SCENE 1 (F1-F192): Kamar Kost Hook ---
    # Bima berbaring telentang tepat di atas kasur (bebas guling Y=0.86, Z=0.78) hingga selesai tepuk HP (F122)
    key_scale(bima["back"], 1, (0.001, 0.001, 0.001))
    key_scale(bima["back"], 124, (0.001, 0.001, 0.001))
    key_scale(bima["back"], 136, (1.0, 1.0, 1.0))

    bima_root.rotation_mode = "XYZ"
    key_loc(bima_root, 1, (-0.58, 0.86, 0.83))
    key_rot(bima_root, 1, (math.radians(-87.0), 0.0, math.radians(-90.0)))
    key_loc(bima_root, 122, (-0.58, 0.86, 0.83))
    key_rot(bima_root, 122, (math.radians(-87.0), 0.0, math.radians(-90.0)))

    # Geser Kost_SunBeam ke atas-belakang agar tidak menyelimuti Bima dengan kabut putih
    for sb_name in ("Kost_SunBeam_1", "Kost_SunBeam_2"):
        sb = bpy.data.objects.get(sb_name)
        if sb:
            sb.location.z += 0.72
            sb.location.x += 0.25

    # Mata Bima terpejam di F1-F5 lalu terbuka lebar kaget di F8-F22!
    for eo in bima["eyes"] + bima["catches"]:
        key_scale(eo, 1, (1.0, 1.0, 0.08))
        key_scale(eo, 5, (1.0, 1.0, 0.08))
        key_scale(eo, 8, (1.12, 1.0, 1.24))
        key_scale(eo, 20, (1.0, 1.0, 1.0))

    # Posisi Holo Battery di atas Bima saat berbaring lalu mengikuti ke lorong
    key_loc(bat["pivot"], 1, (0.74, 0.88, 1.46))
    key_rot(bat["pivot"], 1, (0.0, 0.0, math.radians(-32.0)))
    key_loc(bat["pivot"], 122, (0.74, 0.88, 1.46))
    key_loc(bat["pivot"], 138, (0.12, 0.34, 1.98))
    key_rot(bat["pivot"], 138, (0.0, 0.0, math.radians(-32.0)))
    key_loc(bat["pivot"], 166, (-1.15, -0.95, 1.98))
    key_loc(bat["pivot"], 192, (-1.86, -0.78, 1.96))
    key_rot(bat["pivot"], 192, (0.0, 0.0, math.radians(-62.0)))
    key_loc(bat["pivot"], 356, (-1.86, -0.78, 2.00))
    key_loc(bat["pivot"], 425, (-1.94, -2.05, 2.00))

    # Tangan kanan Bima fisik menepuk HP di tepi kasur (world (0.48, 0.56, 0.520)) di F118 tepat saat layar padam
    phone_scr = bpy.data.objects.get("Bed_PhoneScreen")
    phone_body = bpy.data.objects.get("Bed_PhoneBody")
    if phone_body:
        for fr, dx, dy in [(1, 0, 0), (6, 0.008, 0), (12, -0.008, 0.006), (20, 0.008, -0.006), (52, 0.006, 0), (110, 0, 0)]:
            key_loc(phone_body, fr, (0.08 + dx, -0.42 + dy, 0.520))
    if phone_scr:
        key_loc(phone_scr, 1, (0.08, -0.42, 0.526))
        key_scale(phone_scr, 1, (1.0, 1.0, 1.0))
        key_scale(phone_scr, 117, (1.0, 1.0, 1.0))
        key_scale(phone_scr, 119, (0.01, 0.01, 0.01))

    set_pose_stand(bima, 1, slouch=0.2)
    set_pose_stand(bima, 110, slouch=0.2)
    pose_limb_ik(bima, "L", False, (-0.09, -0.06, -0.545), (-0.15, -1.0, 0.0), 1)
    pose_limb_ik(bima, "R", False, (0.09, -0.06, -0.545), (0.15, -1.0, 0.0), 1)
    pose_limb_ik(bima, "L", False, (-0.09, -0.06, -0.545), (-0.15, -1.0, 0.0), 122)
    pose_limb_ik(bima, "R", False, (0.09, -0.06, -0.545), (0.15, -1.0, 0.0), 122)
    pose_hand_to_world(bima, "R", (0.48, 0.56, 0.68), (0.6, 0.8, 0.0), 112)
    pose_hand_to_world(bima, "R", (0.48, 0.56, 0.545), (0.6, 0.8, 0.0), 118)
    pose_hand_to_world(bima, "R", (0.35, 0.65, 0.75), (0.55, 0.85, 0.0), 122)

    # Duduk di tepi selatan kasur lalu berdiri turun ke lantai (bebas guling & bebas tembus)
    key_loc(bima_root, 128, (0.05, 0.42, 0.0))
    key_rot(bima_root, 128, (0.0, 0.0, 0.0))
    set_pose_sit(bima, 128, seat_h=0.51, lean_x_deg=12.0)

    key_loc(bima_root, 136, (0.05, 0.12, 0.0))
    key_rot(bima_root, 136, (0.0, 0.0, math.radians(45.0)))
    set_pose_stand(bima, 136, slouch=0.7)

    # Berjalan maju alami menuju tengah pintu 03 yang terbuka (Y=-0.85 bebas kusen pintu!)
    door_piv = info.get("door_pivot")
    if door_piv:
        key_rot(door_piv, 1, (0.0, 0.0, math.radians(-18.0)))
        key_rot(door_piv, 155, (0.0, 0.0, math.radians(-18.0)))
        key_rot(door_piv, 182, (0.0, 0.0, math.radians(-92.0)))

    animate_walk_cycle(bima, 138, 164, (0.05, 0.12, 0.0), (-0.75, -0.85, 0.0), rot_z_start=math.radians(45.0), cycle_frames=16, stride=0.16, auto_face=True)
    animate_walk_cycle(bima, 165, 194, (-0.75, -0.85, 0.0), (-1.95, -0.85, 0.0), rot_z_end=math.radians(-160.0), cycle_frames=14, stride=0.15, auto_face=True)

    # Kipas angin berputar kontinu sepanjang Act 1
    fan_piv = info.get("fan_blade_pivot")
    if fan_piv:
        fan_piv.rotation_euler = (0.0, 0.0, 0.0)
        fan_piv.keyframe_insert(data_path="rotation_euler", frame=1)
        fan_piv.rotation_euler = (0.0, 54.0 * math.pi, 0.0)
        fan_piv.keyframe_insert(data_path="rotation_euler", frame=432)

    # --- SCENE 2 (F193-F432): Lorong Kost & Bu Ratna ---
    # Bima jingkat-jingkat pasang sepatu (F196-F232)
    set_pose_stand(bima, 198, slouch=0.5)
    key_loc(bima["pelvis"], 206, (0.0, 0.0, 0.62))
    pose_limb_ik(bima, "R", False, (0.10, -0.18, -0.34), (0.15, -1.0, 0.0), 208)
    pose_limb_ik(bima, "R", True, (0.14, -0.22, -0.04), (0.5, 0.85, 0.0), 208)
    key_loc(bima["pelvis"], 220, (0.0, 0.0, 0.59))
    pose_limb_ik(bima, "R", False, (0.09, -0.15, -0.38), (0.15, -1.0, 0.0), 220)
    set_pose_stand(bima, 232, slouch=0.6)

    # Bu Ratna keluar cepat dari balik dinding/pintu 02 sambil melambaikan buku catatan (F226-F252)
    set_pose_stand(ratna, 224)
    animate_walk_cycle(ratna, 226, 250, (-1.85, 1.55, 0.0), (-2.42, 0.35, 0.0), rot_z_end=math.radians(-26.0), cycle_frames=12, stride=0.16, auto_face=True)
    set_pose_stand(ratna, 252, arm_l=(-0.27, -0.06, 0.16), arm_r=(0.24, -0.26, 0.24))
    animate_mouth_chatter(ratna, 245, 378, step=3, amp=0.65)
    for fi in range(254, 378, 8):
        dz = 0.07 if (fi // 8) % 2 == 0 else -0.02
        pose_limb_ik(ratna, "R", True, (0.22, -0.28, 0.24 + dz), (0.5, 0.85, 0.0), fi)
        key_rot(ratna["torso"], fi, (math.radians(4.0 if (fi // 8) % 2 == 0 else -2.0), 0.0, 0.06 if (fi // 8) % 2 == 0 else -0.06))

    # Papan pengumuman pulse reveal saat disebut "Tagihan kost" (F279-F295)
    brd = bpy.data.objects.get("Hero_NoticeBoard_Pivot")
    if brd:
        key_scale(brd, 275, (1.0, 1.0, 1.0))
        key_scale(brd, 282, (1.14, 1.14, 1.14))
        key_scale(brd, 292, (1.0, 1.0, 1.0))

    # Keringat komik muncul di pelipis Bima saat "pertanyaan kapan nikah" (F336-F360)
    key_scale(sweat, 1, (0.001, 0.001, 0.001))
    key_scale(sweat, 336, (0.001, 0.001, 0.001))
    key_scale(sweat, 342, (1.2, 1.2, 1.2))
    key_loc(sweat, 342, (0.31, -0.14, 0.30))
    key_loc(sweat, 368, (0.32, -0.14, 0.14))
    key_scale(sweat, 370, (0.001, 0.001, 0.001))

    # Bima mengangguk kaku 3x lalu berbalik & berlari MAJU ke selatan lorong (bebas jalan mundur!)
    for ni, nf in enumerate([315, 325, 335]):
        key_rot(bima["head"], nf, (math.radians(16.0 if ni % 2 == 0 else 2.0), 0.0, 0.0))
    animate_walk_cycle(bima, 358, 425, (-1.95, -0.85, 0.0), (-2.05, -2.65, 0.0), rot_z_start=math.radians(-160.0), cycle_frames=11, stride=0.17, lift=0.085, backward=False, auto_face=True)

    # Kedipan & napas alami sepanjang Act 1
    apply_breathing_and_blinks(bima, 24, 432, rate=1.0, seed=1)
    apply_breathing_and_blinks(ratna, 224, 432, rate=1.3, seed=2)

    # Jemuran bergoyang lembut tertiup angin pagi
    for hi in range(6):
        hc = bpy.data.objects.get(f"Kost_HangCloth_{hi}")
        if hc:
            key_rot(hc, 1, hc.rotation_euler)
            key_rot(hc, 210, (0.06 * ((hi % 2) * 2 - 1), 0.0, hc.rotation_euler.z))
            key_rot(hc, 432, hc.rotation_euler)

    # --- KAMERA DINAMIS ACT 1 (Moves 1 - 15: Jarak lega, bebas close-up sesak) ---
    add_cam_key(cam, tgt, 1,   (-0.05, -0.45, 1.54), (0.58, 0.86, 1.00), lens=26.0)   # M1: Establish kamar & wajah Bima
    add_cam_key(cam, tgt, 28,  (-0.22, -0.78, 1.58), (0.48, 0.88, 1.08), lens=22.0)   # M2: Reveal wajah & baterai 1% + jendela
    add_cam_key(cam, tgt, 60,  (-0.48, -1.02, 1.54), (0.35, 0.88, 1.02), lens=21.0)   # M3: Pull out kamar sempit + tetangga luar
    add_cam_key(cam, tgt, 92,  (-0.18, -0.72, 1.54), (0.62, 0.86, 1.16), lens=24.0)   # M4: Baterai 1% & HP di kasur
    add_cam_key(cam, tgt, 118, (-0.45, -0.92, 1.54), (0.40, 0.76, 0.94), lens=22.0)   # M5: Tangan menepuk HP fisik
    add_cam_key(cam, tgt, 148, (-0.95, -1.08, 1.38), (0.00, 0.15, 0.96), lens=22.0)   # M6: Bangun keluar kasur ambil ransel
    add_cam_key(cam, tgt, 188, (-3.05, -2.55, 1.44), (-1.65, -0.82, 1.04), lens=22.0) # M7: Track keluar pintu 03 (jarak lega!)
    add_cam_key(cam, tgt, 218, (-3.15, -2.45, 1.34), (-1.95, -0.80, 0.96), lens=22.0) # M8: Jingkat pasang sepatu
    add_cam_key(cam, tgt, 255, (-3.12, -2.15, 1.40), (-2.12, -0.18, 1.10), lens=20.0, roll_deg=-2.0) # M9: Bu Ratna & Bima + latar kost
    add_cam_key(cam, tgt, 282, (-2.78, -1.35, 1.48), (-1.58, 0.35, 1.44), lens=26.0)  # M10: Emphasis papan BAYAR KOST
    add_cam_key(cam, tgt, 304, (-3.12, -2.28, 1.36), (-2.28, -0.45, 0.92), lens=22.0) # M11: Lorong & keran/genangan tanpa close-up lantai
    add_cam_key(cam, tgt, 358, (-3.12, -2.35, 1.38), (-2.12, -0.40, 1.08), lens=20.0, roll_deg=2.0) # M12: Sweat drop & berbalik maju!
    add_cam_key(cam, tgt, 392, (-3.15, -3.55, 1.36), (-2.05, -1.55, 1.06), lens=21.0) # M13: Track maju lari lorong
    add_cam_key(cam, tgt, 420, (-3.05, -4.15, 1.36), (-2.05, -2.45, 1.06), lens=21.0) # M14: Acceleration lorong + rumah tetangga
    add_cam_key(cam, tgt, 432, (-1.85, -4.15, 1.36), (-3.15, -2.45, 1.08), lens=21.0, roll_deg=6.0) # M15: Whip-pan kanan!

    finalize_rig_fcurves(bima)
    finalize_rig_fcurves(ratna)
    finalize_cam_fcurves(cam, tgt)

    return scene, info, cam, tgt


# ====================================================================
# ACT 2: KANTOR OPEN-SPACE SIANG -> MALAM TIME-LAPSE (F433 - F1152)
# ====================================================================
def build_act2_kantor(scene, samples=10):
    info = build_env_kantor(scene, mode="day")
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    cam, tgt = setup_camera_rig(scene)

    # 1. Karakter: Bima duduk lurus di depan keyboard, Dina meluncur di kursi, Pak Hendra + 2 NPC aktif
    bima_root = build_character("bima", location=(-1.66, 1.04, 0.0), rot_z=math.radians(176.0), collections=cols, single_layer_3d=False)
    bima = rig_character_25d(bima_root, "bima", cols)
    key_scale(bima["back"], 433, (0.001, 0.001, 0.001))
    key_scale(bima["back"], 1152, (0.001, 0.001, 0.001))
    bima_chair = info.get("bima_chair")
    if bima_chair:
        bima_chair.location = Vector((-1.66, 0.98, 0.0))
        bima_chair.rotation_euler = (0.0, 0.0, math.radians(-4.0))

    dina_root = build_character("dina", location=(-3.10, 0.70, 0.0), rot_z=math.radians(-135.0), collections=cols, single_layer_3d=False)
    dina = rig_character_25d(dina_root, "dina", cols)

    hendra_root = build_character("pak_hendra", location=(1.10, 0.25, 0.0), rot_z=math.radians(65.0), collections=cols, single_layer_3d=False)
    hendra = rig_character_25d(hendra_root, "pak_hendra", cols)

    npc1_root = build_character("raka_npc", location=(2.20, 0.75, 0.0), rot_z=math.radians(180.0), name_prefix="npc1_", collections=cols, single_layer_3d=False)
    npc1 = rig_character_25d(npc1_root, "raka_npc", cols, pfx="npc1_")
    npc2_root = build_character("raka_npc", location=(3.20, -1.65, 0.0), rot_z=math.radians(90.0), name_prefix="npc2_", collections=cols, single_layer_3d=False)
    npc2 = rig_character_25d(npc2_root, "raka_npc", cols, pfx="npc2_")

    bat = build_holo_battery(cols["Col_Head"])
    animate_holo_battery_states(bat, {"act2": True})
    key_loc(bat["pivot"], 433, (-1.60, 1.04, 1.84))
    key_rot(bat["pivot"], 433, (0.0, 0.0, math.radians(144.0)))
    key_loc(bat["pivot"], 900, (-1.60, 1.04, 1.84))
    key_rot(bat["pivot"], 900, (0.0, 0.0, math.radians(144.0)))
    key_loc(bat["pivot"], 925, (-1.60, 1.04, 1.82))
    key_rot(bat["pivot"], 925, (0.0, 0.0, math.radians(-50.0)))
    key_loc(bat["pivot"], 1152, (-1.60, 1.04, 1.78))
    key_rot(bat["pivot"], 1152, (0.0, 0.0, math.radians(-50.0)))

    steam_puffs = add_head_steam_puffs(bima["head"], cols["Col_Head"])
    for idx, sp in enumerate(steam_puffs):
        key_scale(sp, 433, (0.001, 0.001, 0.001))
        key_scale(sp, 694, (0.001, 0.001, 0.001))
        for k in range(3):
            f_up = 700 + idx * 5 + k * 24
            key_loc(sp, f_up, (math.sin(idx * 1.4) * 0.16, 0.0, 0.56))
            key_scale(sp, f_up, (0.001, 0.001, 0.001))
            key_scale(sp, f_up + 6, (1.45, 1.45, 1.45))
            key_loc(sp, f_up + 20, (math.sin(idx * 1.4) * 0.26, 0.0, 0.92))
            key_scale(sp, f_up + 22, (0.001, 0.001, 0.001))

    # --- SCENE 3 (F433-F840): Bima mengetik tersinkron di atas keyboard, Dina slide, Pak Hendra revisi ---
    set_pose_sit(bima, 433, seat_h=0.48, lean_x_deg=12.0)
    pose_hand_to_world(bima, "L", (-1.78, 1.42, 0.805), (-0.5, 0.85, -0.2), 433)
    pose_hand_to_world(bima, "R", (-1.56, 1.42, 0.805), (0.5, 0.85, -0.2), 433)
    for f in range(440, 520, 6):
        dz = 0.022 if (f // 6) % 2 == 0 else 0.0
        pose_hand_to_world(bima, "L", (-1.78, 1.42, 0.805 + dz), (-0.5, 0.85, -0.2), f)
        pose_hand_to_world(bima, "R", (-1.56, 1.42, 0.827 - dz), (0.5, 0.85, -0.2), f)

    # Tumpukan map Bima muncul tepat saat Pak Hendra menaruhnya (F612)
    desk_folders = [o for o in bpy.data.objects if o.name.startswith("BimaDesk_Folder")]
    for fo in desk_folders:
        key_scale(fo, 433, (0.001, 0.001, 0.001))
        key_scale(fo, 608, (0.001, 0.001, 0.001))
        key_scale(fo, 613, (1.08, 1.08, 1.08))
        key_scale(fo, 618, (1.0, 1.0, 1.0))

    # Staggered procedural pop-up sticky notes di monitor Bima (F452-F492)
    stickies = [o for o in bpy.data.objects if o.name.startswith("Bima_Sticky_")]
    for si, st_obj in enumerate(sorted(stickies, key=lambda o: o.name)):
        f0 = 452 + (si % 8) * 3
        key_scale(st_obj, 433, (0.001, 0.001, 0.001))
        key_scale(st_obj, f0, (0.001, 0.001, 0.001))
        key_scale(st_obj, f0 + 4, (1.22, 1.22, 1.22))
        key_scale(st_obj, f0 + 8, (1.0, 1.0, 1.0))

    # Dina duduk di dina_chair lalu meluncur ke samping kiri Bima (bebas clearance outline kepala)
    dina_chair = info.get("dina_chair")
    set_pose_sit(dina, 433, seat_h=0.48, lean_x_deg=18.0, arm_l=(-0.18, -0.26, 0.24), arm_r=(0.20, -0.34, 0.28))
    key_loc(dina_root, 505, (-3.10, 0.70, 0.0))
    key_rot(dina_root, 505, (0.0, 0.0, math.radians(-140.0)))
    key_loc(dina_root, 528, (-2.54, 0.96, 0.0))
    key_rot(dina_root, 528, (0.0, 0.0, math.radians(-142.0)))
    key_loc(dina_root, 535, (-2.56, 0.94, 0.0))  # Overshoot kursi beroda!
    if dina_chair:
        key_loc(dina_chair, 505, (-3.10, 0.70, 0.0))
        key_rot(dina_chair, 505, (0.0, 0.0, math.radians(-22.0)))
        key_loc(dina_chair, 528, (-2.54, 0.96, 0.0))
        key_rot(dina_chair, 528, (0.0, 0.0, math.radians(38.0)))
        key_loc(dina_chair, 535, (-2.56, 0.94, 0.0))
        key_loc(dina_chair, 845, (-2.56, 0.94, 0.0))
        key_loc(dina_chair, 865, (-3.05, 1.15, 0.0))
        key_rot(dina_chair, 865, (0.0, 0.0, math.radians(-12.0)))
    animate_mouth_chatter(dina, 515, 575, step=3, amp=0.55)
    for fi in range(525, 575, 8):
        pose_limb_ik(dina, "R", True, (0.18, -0.36, 0.28 + (0.06 if (fi // 8) % 2 == 0 else -0.02)), (0.5, 0.85, 0.0), fi)

    # Pak Hendra melangkah maju sepanjang lorong terbuka (Y=0.62 < 1.06 bebas partisi & 0.80m dari Bima)
    set_pose_stand(hendra, 433)
    animate_walk_cycle(hendra, 565, 592, (1.05, 0.15, 0.0), (-0.98, 0.15, 0.0), rot_z_start=math.radians(90.0), cycle_frames=16, stride=0.17, auto_face=True)
    animate_walk_cycle(hendra, 593, 608, (-0.98, 0.15, 0.0), (-0.98, 0.62, 0.0), rot_z_end=math.radians(132.0), cycle_frames=14, stride=0.15, auto_face=True)
    set_pose_stand(hendra, 610, arm_l=(-0.22, -0.10, 0.05))
    pose_hand_to_world(hendra, "R", (-1.12, 1.45, 0.96), (0.5, 0.85, 0.0), 612)
    pose_hand_to_world(hendra, "R", (-1.05, 0.92, 0.78), (0.5, 0.85, 0.0), 635)
    # Map di meja ikut bergetar ringan saat Pak Hendra menaruh map (F612)
    bima_desk = bpy.data.objects.get("Hero_BimaDesk_Pivot")
    if bima_desk:
        key_loc(bima_desk, 610, (-1.60, 1.54, 0.0))
        key_loc(bima_desk, 613, (-1.60, 1.54, -0.012))
        key_loc(bima_desk, 617, (-1.60, 1.54, 0.0))
    # Tepuk bahu kanan Bima 2x presisi di koordinat dunia (F655, F668) + Bima merosot (squash!)
    pose_hand_to_world(hendra, "L", (-1.36, 1.06, 1.16), (-0.4, 0.85, 0.0), 648)
    pose_hand_to_world(hendra, "L", (-1.46, 1.06, 1.04), (-0.4, 0.85, 0.0), 655)
    pose_hand_to_world(hendra, "L", (-1.36, 1.06, 1.14), (-0.4, 0.85, 0.0), 662)
    pose_hand_to_world(hendra, "L", (-1.46, 1.06, 1.04), (-0.4, 0.85, 0.0), 668)
    pose_limb_ik(hendra, "L", True, (-0.22, -0.08, 0.04), (-0.5, 0.85, 0.0), 680)
    animate_mouth_chatter(hendra, 615, 675, step=4, amp=0.45)

    set_pose_sit(bima, 648, seat_h=0.48, lean_x_deg=14.0)
    key_loc(bima["pelvis"], 656, (0.0, 0.0, 0.48))
    key_loc(bima["pelvis"], 663, (0.0, 0.0, 0.50))
    key_loc(bima["pelvis"], 669, (0.0, 0.0, 0.47))
    set_pose_sit(bima, 700, seat_h=0.48, lean_x_deg=18.0)
    for f in range(710, 1076, 12):
        dz = 0.022 if (f // 12) % 2 == 0 else 0.0
        pose_hand_to_world(bima, "L", (-1.78, 1.42, 0.805 + dz), (-0.5, 0.85, -0.2), f)
        pose_hand_to_world(bima, "R", (-1.56, 1.42, 0.827 - dz), (0.5, 0.85, -0.2), f)

    # NPC & rekan kerja berjalan maju keluar lewat lorong terbuka saat sore (F841-F930)
    set_pose_sit(npc1, 433, seat_h=0.48)
    animate_walk_cycle(npc2, 433, 560, (3.20, -1.65, 0.0), (1.80, -0.30, 0.0), cycle_frames=18, stride=0.17, auto_face=True)
    animate_walk_cycle(npc2, 855, 920, (1.80, -0.30, 0.0), (4.20, -2.50, 0.0), cycle_frames=14, stride=0.18, auto_face=True)
    animate_walk_cycle(dina, 845, 872, (-2.56, 0.94, 0.0), (-2.56, -0.45, 0.0), rot_z_start=math.radians(-142.0), cycle_frames=12, stride=0.15, auto_face=True)
    animate_walk_cycle(dina, 873, 905, (-2.56, -0.45, 0.0), (-0.25, -2.50, 0.0), cycle_frames=12, stride=0.16, auto_face=True)
    animate_walk_cycle(hendra, 780, 804, (-0.98, 0.62, 0.0), (-0.98, -0.25, 0.0), rot_z_start=math.radians(132.0), cycle_frames=14, stride=0.16, auto_face=True)
    animate_walk_cycle(hendra, 805, 860, (-0.98, -0.25, 0.0), (3.60, -2.20, 0.0), cycle_frames=16, stride=0.18, auto_face=True)
    animate_walk_cycle(npc1, 860, 888, (2.20, 0.75, 0.0), (2.20, -0.45, 0.0), rot_z_start=math.radians(180.0), cycle_frames=14, stride=0.16, auto_face=True)
    animate_walk_cycle(npc1, 889, 930, (2.20, -0.45, 0.0), (4.40, -2.30, 0.0), cycle_frames=14, stride=0.18, auto_face=True)

    # --- SCENE 4 (F841-F1152): Dynamic Story Lighting (Siang -> Senja -> Malam Gelap) ---
    sun = info.get("sun")
    if sun:
        key_rot(sun, 433, sun.rotation_euler)
        sun.data.color = (0.94, 0.96, 1.0)
        sun.data.energy = 3.2
        sun.data.keyframe_insert(data_path="color", frame=433)
        sun.data.keyframe_insert(data_path="energy", frame=433)

        # Jingga senja F880
        key_rot(sun, 880, (math.radians(74.0), math.radians(-12.0), math.radians(-65.0)))
        sun.data.color = (1.0, 0.56, 0.24)
        sun.data.energy = 2.6
        sun.data.keyframe_insert(data_path="color", frame=880)
        sun.data.keyframe_insert(data_path="energy", frame=880)

        # Malam dingin biru F940
        key_rot(sun, 940, (math.radians(82.0), math.radians(-18.0), math.radians(-85.0)))
        sun.data.color = (0.28, 0.44, 0.86)
        sun.data.energy = 0.65
        sun.data.keyframe_insert(data_path="color", frame=940)
        sun.data.keyframe_insert(data_path="energy", frame=940)

    # Lampu plafon neon berkedip lalu padam (F922-F944), menyisakan cahaya biru monitor!
    for lt in info.get("ceiling_lights", []):
        lt.data.energy = 240.0
        lt.data.keyframe_insert(data_path="energy", frame=918)
        lt.data.energy = 45.0
        lt.data.keyframe_insert(data_path="energy", frame=924)
        lt.data.energy = 210.0
        lt.data.keyframe_insert(data_path="energy", frame=930)
        lt.data.energy = 0.0
        lt.data.keyframe_insert(data_path="energy", frame=938)

    # Emisive panel lampu neon juga dimatikan
    mat_fl = bpy.data.materials.get("Mat_Kantor_Fluoro")
    if mat_fl and mat_fl.use_nodes:
        em = next((nd for nd in mat_fl.node_tree.nodes if nd.type == "EMISSION"), None)
        if em:
            em.inputs["Strength"].default_value = 3.8
            em.inputs["Strength"].keyframe_insert(data_path="default_value", frame=918)
            em.inputs["Strength"].default_value = 0.02
            em.inputs["Strength"].keyframe_insert(data_path="default_value", frame=938)

    # Cahaya biru monitor menyorot wajah Bima lalu mati klik di F1085!
    mon_l = info.get("monitor_light")
    if mon_l:
        mon_l.data.energy = 45.0
        mon_l.data.keyframe_insert(data_path="energy", frame=915)
        mon_l.data.energy = 165.0
        mon_l.data.keyframe_insert(data_path="energy", frame=950)
        mon_l.data.energy = 165.0
        mon_l.data.keyframe_insert(data_path="energy", frame=1083)
        mon_l.data.energy = 2.0
        mon_l.data.keyframe_insert(data_path="energy", frame=1087)

    # Jam dinding berputar cepat Time-Lapse (F842-F910)
    clk_m = info.get("clock_min")
    clk_h = info.get("clock_hour")
    if clk_m and clk_h:
        key_rot(clk_m, 840, clk_m.rotation_euler)
        key_rot(clk_m, 910, (0.0, clk_m.rotation_euler.y + math.radians(1800.0), 0.0))
        key_rot(clk_h, 840, clk_h.rotation_euler)
        key_rot(clk_h, 910, (0.0, clk_h.rotation_euler.y + math.radians(150.0), 0.0))

    # Nyalakan jendela gedung pencakar langit luar dari siang -> malam lembur (F840 -> F940)
    for cw_name, s_day, s_night in [("Mat_Kantor_CityWinGlow", 0.18, 2.4), ("Mat_Kantor_CityWinCool", 0.15, 2.0)]:
        m_cw = bpy.data.materials.get(cw_name)
        if m_cw and m_cw.use_nodes:
            em = next((nd for nd in m_cw.node_tree.nodes if nd.type == "EMISSION"), None)
            if em:
                em.inputs["Strength"].default_value = s_day
                em.inputs["Strength"].keyframe_insert(data_path="default_value", frame=840)
                em.inputs["Strength"].default_value = s_night
                em.inputs["Strength"].keyframe_insert(data_path="default_value", frame=940)

    # Bima menghela napas berat & bahu merosot (F1020-F1060), lalu menekan tombol monitor (F1084)
    key_loc(bima["head"], 1020, (0.0, 0.0, 0.560))
    key_loc(bima["head"], 1032, (0.0, 0.0, 0.578))
    key_loc(bima["head"], 1056, (0.0, 0.0, 0.525))
    key_rot(bima["torso"], 1020, (math.radians(16.0), 0.0, 0.0))
    key_rot(bima["torso"], 1056, (math.radians(24.0), 0.0, 0.0))
    pose_hand_to_world(bima, "R", (-1.35, 1.66, 0.88), (0.5, 0.85, 0.0), 1084)
    pose_hand_to_world(bima, "R", (-1.46, 1.28, 0.78), (0.5, 0.85, 0.0), 1098)

    apply_breathing_and_blinks(bima, 433, 1152, rate=0.9, seed=3)
    apply_breathing_and_blinks(dina, 433, 905, rate=1.5, seed=4)
    apply_breathing_and_blinks(hendra, 433, 860, rate=1.0, seed=5)

    # --- KAMERA DINAMIS ACT 2 (Moves 16 - 30: M16-M24 berada di DALAM sudut timur-utara kubikel bebas halangan partisi!) ---
    add_cam_key(cam, tgt, 433, (-0.92, 1.84, 1.78), (-1.68, 0.98, 1.02), lens=17.0, roll_deg=-3.0)  # M16: Establish meja & Bima mengetik
    add_cam_key(cam, tgt, 456, (-0.94, 1.85, 1.78), (-1.68, 1.02, 1.02), lens=17.0, roll_deg=0.0)   # M17: Sticky notes pop-up
    add_cam_key(cam, tgt, 505, (-0.92, 1.86, 1.80), (-2.05, 0.94, 1.02), lens=16.5)                 # M18: Kedatangan Dina
    add_cam_key(cam, tgt, 535, (-0.92, 1.86, 1.80), (-1.96, 0.90, 1.02), lens=16.5, roll_deg=2.0)   # M19: Dina & Bima + keyboard terlihat utuh!
    add_cam_key(cam, tgt, 578, (-0.92, 1.86, 1.82), (-1.45, 0.86, 1.04), lens=16.5)                 # M20: Pull back lihat Pak Hendra masuk
    add_cam_key(cam, tgt, 618, (-0.15, -0.15, 1.54),(-1.35, 1.38, 0.98), lens=23.0)                 # M21: Pak Hendra menaruh map di meja
    add_cam_key(cam, tgt, 665, (-0.92, 1.86, 1.84), (-1.34, 0.80, 1.04), lens=16.0)                 # M22: Pak Hendra & Bima tanpa halangan partisi!
    add_cam_key(cam, tgt, 725, (-0.94, 1.85, 1.80), (-1.56, 0.94, 1.16), lens=17.0)                 # M23: Emphasis "Otak ngebul" & baterai panik
    add_cam_key(cam, tgt, 755, (-0.96, 1.84, 1.78), (-1.64, 0.98, 1.24), lens=17.5)                 # M24: Baterai sekarat berkedip cepat
    add_cam_key(cam, tgt, 840, (-0.10, -0.10, 1.74),(-1.75, 1.35, 1.12), lens=21.0)                 # M25: Wide untuk time-lapse kantor
    add_cam_key(cam, tgt, 878, (1.55, 2.15, 1.85),  (3.45, 4.82, 2.65),  lens=28.0)                 # M26: Jam dinding berputar + skyline kota
    add_cam_key(cam, tgt, 938, (-2.85, -0.65, 1.62),(-1.50, 1.35, 1.14), lens=22.0)                 # M27: Lampu kantor padam!
    add_cam_key(cam, tgt, 980, (-2.95, -0.85, 1.58),(-1.55, 1.32, 1.14), lens=22.0)                 # M28: Lembur malam biru monitor + skyline menyala
    add_cam_key(cam, tgt, 1088,(-2.72, -0.58, 1.56),(-1.60, 1.25, 1.08), lens=23.0)                 # M29: Matikan komputer
    add_cam_key(cam, tgt, 1152,(-2.82, -0.72, 1.60),(-1.60, 1.18, 1.04), lens=22.0)                 # M30: Dissolve ke malam gerimis

    finalize_rig_fcurves(bima)
    finalize_rig_fcurves(dina)
    finalize_rig_fcurves(hendra)
    finalize_rig_fcurves(npc1)
    finalize_rig_fcurves(npc2)
    finalize_cam_fcurves(cam, tgt)

    return scene, info, cam, tgt


# ====================================================================
# ACT 3: WARUNG KOPI PINGGIR JALAN — MALAM GERIMIS (F1153 - F1800)
# ====================================================================
def build_act3_warkop(scene, samples=10):
    info = build_env_warkop(scene)
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    cam, tgt = setup_camera_rig(scene)

    # 1. Karakter: Bima duduk melamun di atas bangku kayu (Z=0.14 trotoar, tinggi papan bangku 0.40 di atas trotoar)
    bima_root = build_character("bima", location=(-0.38, 0.72, 0.14), rot_z=math.radians(-174.0), collections=cols, single_layer_3d=False)
    bima = rig_character_25d(bima_root, "bima", cols)

    # Mas Agung di balik meja (tanpa prop gelas permanen ganda agar tidak menembus meja saat meletakkan kopi)
    agung_root = build_character("mas_agung", location=(0.35, 1.98, 0.14), rot_z=math.radians(8.0), override={"handprop": "none"}, collections=cols, single_layer_3d=False)
    agung = rig_character_25d(agung_root, "mas_agung", cols)

    bat = build_holo_battery(cols["Col_Head"])
    animate_holo_battery_states(bat, {"act3": True})
    key_loc(bat["pivot"], 1153, (-0.38, 0.62, 1.78))
    key_rot(bat["pivot"], 1153, (0.0, 0.0, math.radians(15.0)))
    key_loc(bat["pivot"], 1350, (-0.38, 0.62, 1.78))
    key_rot(bat["pivot"], 1350, (0.0, 0.0, math.radians(-125.0)))
    key_loc(bat["pivot"], 1580, (-0.38, 0.62, 1.78))
    key_rot(bat["pivot"], 1580, (0.0, 0.0, math.radians(-135.0)))
    key_loc(bat["pivot"], 1660, (-0.38, 0.62, 1.84))
    key_rot(bat["pivot"], 1660, (0.0, 0.0, math.radians(-135.0)))
    key_loc(bat["pivot"], 1720, (-0.38, 0.62, 1.84))
    key_rot(bat["pivot"], 1720, (0.0, 0.0, math.radians(-30.0)))

    # Kelompokkan Kopi & Piring Pisang Goreng agar bisa diantar Mas Agung & diseruput Bima
    col_l1 = info["subcols"]["L1_Hero"]
    saucer_names = ["Hero_KopiSaucer", "Hero_SaucerTrim", "Hero_SpoonBowl", "Hero_TeaSpoon"]
    glass_names = ["Hero_GelasBelimbing", "Hero_KopiLiquid", "Hero_KopiCrema"]
    pisang_names = ["Hero_TinPlate", "Hero_PlateRim", "Hero_OilPaper"] + [f"Hero_PisangGoreng_{i}" for i in range(4)] + [f"Hero_Crumb_{i}" for i in range(4)]

    kopi_piv = _group_objects_under_pivot("Serving_Kopi_Pivot", saucer_names, col_l1, (-0.38, 1.24, 0.860))
    glass_piv = _group_objects_under_pivot("Sip_Glass_Pivot", glass_names, col_l1, (0.0, 0.0, 0.008), parent=kopi_piv)
    pisang_piv = _group_objects_under_pivot("Serving_Pisang_Pivot", pisang_names, col_l1, (0.04, 1.26, 0.860))

    # --- SCENE 5 (F1153-F1512): Gerimis, Lalu Lintas Malam, Mas Agung Menyajikan Kopi ---
    set_pose_sit(bima, 1153, seat_h=0.40, lean_x_deg=14.0, arm_l=(-0.18, -0.24, 0.16), arm_r=(0.18, -0.24, 0.16))

    # Kopi & pisang awalnya di sisi Mas Agung, lalu diletakkan mulus ke meja dalam jangkauan lengan Bima (klak! F1310 & F1335)
    key_loc(kopi_piv, 1153, (0.20, 1.85, 0.96))
    key_loc(kopi_piv, 1275, (0.05, 1.58, 1.02))
    key_loc(kopi_piv, 1306, (-0.32, 1.10, 0.92))
    key_loc(kopi_piv, 1310, (-0.32, 1.10, 0.860))

    key_loc(pisang_piv, 1153, (0.45, 1.90, 0.96))
    key_loc(pisang_piv, 1312, (0.22, 1.60, 1.02))
    key_loc(pisang_piv, 1332, (0.06, 1.24, 0.92))
    key_loc(pisang_piv, 1335, (0.06, 1.24, 0.860))

    # Mas Agung melangkah maju di balik meja (Y>=1.84 bebas apron meja Y=1.51), meletakkan sajian & menepuk meja tepat di Z=0.90
    set_pose_stand(agung, 1153)
    animate_walk_cycle(agung, 1265, 1300, (0.38, 1.88, 0.14), (-0.14, 1.84, 0.14), rot_z_start=math.radians(8.0), rot_z_end=math.radians(-18.0), cycle_frames=20, stride=0.14, auto_face=True)
    pose_hand_to_world(agung, "L", (-0.18, 1.48, 1.02), (-0.4, 0.85, 0.0), 1300)
    pose_hand_to_world(agung, "L", (-0.32, 1.20, 0.96), (-0.4, 0.85, 0.0), 1310)
    pose_hand_to_world(agung, "R", (0.06, 1.32, 0.96), (0.4, 0.85, 0.0), 1335)
    # Tepuk meja lembut 2x (tangan menyentuh permukaan meja)
    pose_hand_to_world(agung, "L", (-0.18, 1.38, 1.02), (-0.4, 0.85, 0.0), 1378)
    pose_hand_to_world(agung, "L", (-0.18, 1.38, 0.90), (-0.4, 0.85, 0.0), 1385)
    pose_hand_to_world(agung, "L", (-0.18, 1.38, 1.01), (-0.4, 0.85, 0.0), 1394)
    pose_hand_to_world(agung, "L", (-0.18, 1.38, 0.90), (-0.4, 0.85, 0.0), 1402)
    pose_hand_to_world(agung, "L", (-0.36, 1.76, 0.84), (-0.5, 0.85, 0.0), 1420)
    animate_walk_cycle(agung, 1430, 1480, (-0.14, 1.84, 0.14), (0.42, 1.92, 0.14), rot_z_start=math.radians(-18.0), rot_z_end=math.radians(-22.0), cycle_frames=22, stride=0.14, auto_face=True)
    set_pose_stand(agung, 1485, arm_l=(-0.24, -0.06, 0.12), arm_r=(0.24, -0.18, 0.24))

    # --- SCENE 6 (F1513-F1800): Menyeruput Kopi Tersinkron Penuh -> Recharge 15% -> Senyum Tulus ---
    # Angkat sedikit tubuh Bima saat menyeruput agar gelas & tangan tampak jelas di depan bibirnya!
    key_rot(bima["torso"], 1525, (math.radians(14.0), 0.0, 0.0))
    key_rot(bima["torso"], 1546, (math.radians(5.0), 0.0, 0.0))
    key_rot(bima["torso"], 1564, (math.radians(5.0), 0.0, 0.0))
    key_rot(bima["head"], 1525, (math.radians(7.0), 0.0, 0.0))
    key_rot(bima["head"], 1546, (math.radians(-4.0), 0.0, 0.0))
    key_rot(bima["head"], 1564, (math.radians(-4.0), 0.0, 0.0))

    pose_hand_to_world(bima, "R", (-0.20, 0.96, 0.78), (0.5, 0.85, 0.0), 1515)
    pose_hand_to_world(bima, "R", (-0.32, 1.10, 0.90), (0.45, 0.85, 0.0), 1528)
    pose_hand_to_world(bima, "R", (-0.34, 1.05, 1.08), (0.45, 0.85, 0.0), 1536)
    pose_hand_to_world(bima, "R", (-0.48, 1.16, 1.22), (0.55, 0.75, -0.2), 1546)
    pose_hand_to_world(bima, "R", (-0.48, 1.16, 1.22), (0.55, 0.75, -0.2), 1564)
    pose_hand_to_world(bima, "R", (-0.38, 1.12, 1.04), (0.45, 0.85, 0.0), 1578)
    pose_hand_to_world(bima, "R", (-0.32, 1.10, 0.90), (0.45, 0.85, 0.0), 1588)
    pose_hand_to_world(bima, "R", (-0.20, 0.96, 0.78), (0.5, 0.85, 0.0), 1598)

    key_loc(glass_piv, 1528, (0.0, 0.0, 0.008))
    key_rot(glass_piv, 1528, (0.0, 0.0, 0.0))
    key_loc(glass_piv, 1536, (-0.06, 0.04, 0.18))
    key_rot(glass_piv, 1536, (math.radians(-10.0), 0.0, 0.0))
    key_loc(glass_piv, 1546, (-0.12, 0.08, 0.35))
    key_rot(glass_piv, 1546, (math.radians(-22.0), 0.0, 0.0))
    key_loc(glass_piv, 1564, (-0.12, 0.08, 0.35))
    key_rot(glass_piv, 1564, (math.radians(-22.0), 0.0, 0.0))
    key_loc(glass_piv, 1578, (-0.06, 0.04, 0.18))
    key_rot(glass_piv, 1578, (math.radians(-10.0), 0.0, 0.0))
    key_loc(glass_piv, 1588, (0.0, 0.0, 0.008))
    key_rot(glass_piv, 1588, (0.0, 0.0, 0.0))

    # Bahu & kepala Bima rileks dan menengadah tersenyum tipis ke arah Mas Agung (F1595-F1740)
    key_rot(bima["torso"], 1585, (math.radians(16.0), 0.0, 0.0))
    key_rot(bima["torso"], 1625, (math.radians(3.0), 0.0, math.radians(8.0)))
    key_rot(bima["head"], 1585, (math.radians(8.0), 0.0, 0.0))
    key_rot(bima["head"], 1625, (math.radians(-6.0), 0.0, math.radians(12.0)))
    # Mata sedikit berbinar & senyum mengembang
    for eo in bima["eyes"] + bima["catches"]:
        key_scale(eo, 1588, (1.0, 1.0, 1.0))
        key_scale(eo, 1605, (1.10, 1.0, 1.18))
    for br in bima.get("brows", []):
        key_loc(br, 1588, br.location)
        key_loc(br, 1615, (br.location.x, br.location.y, br.location.z + 0.022))
    if bima["mouth_pivot"]:
        mp = bima["mouth_pivot"]
        key_loc(mp, 1595, mp.location)
        key_scale(mp, 1595, (1.0, 1.0, 1.0))
        key_loc(mp, 1620, (mp.location.x, mp.location.y, mp.location.z + 0.018))
        key_scale(mp, 1620, (1.18, 1.0, -1.35))  # Senyum tipis terangkat!

    # Mas Agung mengangguk hangat balik (F1660-F1710)
    key_rot(agung["head"], 1655, (0.0, 0.0, 0.0))
    key_rot(agung["head"], 1672, (math.radians(14.0), 0.0, 0.0))
    key_rot(agung["head"], 1692, (0.0, 0.0, 0.0))

    apply_breathing_and_blinks(bima, 1153, 1780, rate=0.75, seed=6)
    apply_breathing_and_blinks(agung, 1153, 1780, rate=0.85, seed=7)

    # Set Dressing Dinamis Penuh: Lalu lintas kendaraan lewat, hujan turun, uap naik, riak genangan
    car = bpy.data.objects.get("Traffic_Sedan_Pivot")
    if car:
        key_loc(car, 1153, (-7.5, -2.65, 0.0))
        key_loc(car, 1380, (8.5, -2.65, 0.0))
        key_loc(car, 1381, (-8.0, -2.65, 0.0))
        key_loc(car, 1750, (7.5, -2.65, 0.0))

    moto = bpy.data.objects.get("Traffic_Motorbike_Pivot")
    if moto:
        key_loc(moto, 1153, (7.2, -1.75, 0.0))
        key_loc(moto, 1520, (-8.0, -1.75, 0.0))

    # Animasi gerimis jatuh berulang & uap kopi/gorengan naik lembut
    for ri in range(44):
        ro = bpy.data.objects.get(f"Warkop_RainStreak_{ri}")
        if ro:
            z0 = ro.location.z
            for k in range(0, 650, 24):
                fr = 1153 + k
                key_loc(ro, fr, (ro.location.x, ro.location.y, 0.35 + ((z0 - k * 0.09) % 2.3)))

    for ob in bpy.data.objects:
        if "Steam" in ob.name or "Wisp" in ob.name:
            base_z = ob.location.z
            for fi in range(1153, 1800, 36):
                dz = 0.055 if ((fi - 1153) // 36) % 2 == 0 else -0.02
                key_loc(ob, fi, (ob.location.x, ob.location.y, base_z + dz))

    # --- KAMERA DINAMIS ACT 3 (Moves 31 - 40: Framing lega & mulus memamerkan ruko/kota malam) ---
    add_cam_key(cam, tgt, 1153, (-2.55, -3.75, 1.22), (-0.15, 0.95, 0.95), lens=23.0)  # M31: Eksterior aspal basah gerimis
    add_cam_key(cam, tgt, 1235, (-2.15, -2.05, 1.28), (-0.25, 0.88, 1.02), lens=23.0)  # M32: Dolly masuk tenda hangat
    add_cam_key(cam, tgt, 1300, (-2.12, 1.15, 1.38),  (-0.18, 1.18, 1.02), lens=21.0)  # M33: Medium Shot dua wajah Bima + Mas Agung!
    add_cam_key(cam, tgt, 1345, (-2.05, 1.48, 1.36),  (-0.18, 1.24, 0.98), lens=21.0)  # M34: Fokus kopi & pisang diletakkan
    add_cam_key(cam, tgt, 1385, (-2.12, 1.72, 1.40),  (-0.18, 1.20, 1.08), lens=20.0)  # M35: Mas Agung tepuk meja & senyum (dalam tenda!)
    add_cam_key(cam, tgt, 1490, (-2.08, 1.88, 1.36),  (-0.35, 0.92, 1.08), lens=21.0)  # M36: Bima menatap uap kopi
    add_cam_key(cam, tgt, 1555, (-2.08, 2.04, 1.36),  (-0.36, 0.92, 1.16), lens=22.0)  # M37: Bima menyeruput kopi + ruko latar!
    add_cam_key(cam, tgt, 1650, (-1.92, 2.10, 1.44),  (-0.36, 0.72, 1.32), lens=23.0)  # M38: Baterai hijau charge 15% + senyum
    add_cam_key(cam, tgt, 1715, (-2.15, 0.05, 1.36),  (-0.05, 1.35, 1.16), lens=23.0)  # M39: Bima & Mas Agung saling mengangguk hangat
    add_cam_key(cam, tgt, 1785, (-2.10, -2.05, 1.36), (-0.05, 1.05, 1.12), lens=23.0)  # M40: Pull-back hangat + Fade to Black

    finalize_rig_fcurves(bima)
    finalize_rig_fcurves(agung)
    finalize_cam_fcurves(cam, tgt)
    add_compositor_fade_out(scene, 1765, 1800)

    return scene, info, cam, tgt


# ====================================================================
# RENDERER & KEYFRAME PREVIEW CONTACT SHEETS
# ====================================================================
def _prepare_and_configure_act(act_id, res_w, res_h, samples):
    scene = reset_env_scene(res_w, res_h)
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = TOTAL_FRAMES

    if act_id == 1:
        scene, info, _, _ = build_act1_kost(scene, samples=samples)
    elif act_id == 2:
        scene, info, _, _ = build_act2_kantor(scene, samples=samples)
    else:
        scene, info, _, _ = build_act3_warkop(scene, samples=samples)

    _isolate_translucent_fx(scene, None)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True, sun_obj=info.get("sun"), has_characters=True)

    # Pastikan arah matahari pada Cycles Cel selalu ter-update saat time-lapse atau frame loncat
    sun_obj = info.get("sun")
    if sun_obj:
        def _sun_sync_handler(sc):
            nodes_s = []
            for m in bpy.data.materials:
                if m.use_nodes and m.node_tree:
                    for nd in m.node_tree.nodes:
                        if nd.name == "Cycles_SunDir":
                            nodes_s.append(nd)
            if nodes_s:
                update_cycles_sun_dir(sun_obj, nodes_s)

        bpy.app.handlers.frame_change_post.clear()
        bpy.app.handlers.frame_change_post.append(_sun_sync_handler)

    return scene


def _save_grid_3x2(paths, out_path):
    """Gabungkan 6 PNG menjadi grid 3 kolom x 2 baris."""
    def _load(p):
        im = bpy.data.images.load(p)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((h, w, 4))

    imgs = [_load(p) for p in paths]
    top = np.concatenate(imgs[0:3], axis=1)
    bot = np.concatenate(imgs[3:6], axis=1)
    grid = np.concatenate([bot, top], axis=0)  # bottom-to-top buffer
    gh, gw, _ = grid.shape
    out_im = bpy.data.images.new("Anim_Preview_Grid", width=gw, height=gh, alpha=True)
    out_im.colorspace_settings.name = "Non-Color"
    out_im.pixels.foreach_set(grid.ravel())
    out_im.filepath_raw = out_path
    out_im.file_format = "PNG"
    out_im.save()
    bpy.data.images.remove(out_im)


def run_preview_keyframes(samples=10):
    render_dir = os.path.join(BASE_DIR, "renders")
    os.makedirs(render_dir, exist_ok=True)
    # 12 keyframe hero melintasi 6 adegan (6 di sheet 1, 6 di sheet 2)
    key_specs = [
        # Sheet 1 (Act 1 & Act 2 Siang)
        (1, 28),    # Hook: Bima bangun & 1% pop-up
        (1, 118),   # Slap alarm HP
        (1, 255),   # Bu Ratna mencegat di lorong
        (1, 358),   # Sweat drop & mundur di lorong
        (2, 535),   # Dina meluncur bawa tumbler
        (2, 665),   # Pak Hendra taruh map & tepuk bahu
        # Sheet 2 (Act 2 Malam & Act 3 Warkop)
        (2, 725),   # Otak ngebul & 1% panik
        (2, 980),   # Lembur malam biru monitor
        (3, 1210),  # Eksterior warkop gerimis basah
        (3, 1385),  # Mas Agung tepuk meja & sajian kopi
        (3, 1555),  # Close-up menyeruput kopi
        (3, 1665),  # Baterai hijau 15% & senyum Bima
    ]

    rendered = []
    cached_act = None
    scene = None
    for act_id, frame in key_specs:
        if cached_act != act_id:
            scene = _prepare_and_configure_act(act_id, 360, 640, samples)
            cached_act = act_id
        scene.frame_set(frame)
        fp = os.path.join(render_dir, f"_tmp_kf_{frame:04d}.png")
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        rendered.append(fp)
        print(f"Preview rendered Act {act_id} Frame {frame}")

    out1 = os.path.join(render_dir, "anim_preview_act1_2.png")
    out2 = os.path.join(render_dir, "anim_preview_act3.png")
    _save_grid_3x2(rendered[0:6], out1)
    _save_grid_3x2(rendered[6:12], out2)
    for tmp in rendered:
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved preview sheets:", out1, out2)


def render_frame_range(f_start, f_end, res_w, res_h, samples, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for act_id, (a0, a1) in ACT_RANGES.items():
        lo = max(f_start, a0)
        hi = min(f_end, a1)
        if lo > hi:
            continue
        scene = _prepare_and_configure_act(act_id, res_w, res_h, samples)
        for frame in range(lo, hi + 1):
            fp = os.path.join(out_dir, f"frame_{frame:04d}.png")
            if os.path.exists(fp) and os.path.getsize(fp) > 1000:
                continue
            scene.frame_set(frame)
            scene.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            print(f"[Act {act_id}] Frame {frame}/{TOTAL_FRAMES}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Senin 1% Animation Renderer")
    parser.add_argument("--mode", choices=["preview_keyframes", "render_chunk", "render_range"], default="preview_keyframes")
    parser.add_argument("--chunk", type=int, default=0)
    parser.add_argument("--total-chunks", type=int, default=15)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=TOTAL_FRAMES)
    parser.add_argument("--res", default="720x1280")
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--out-dir", default=os.path.join(BASE_DIR, "frames_out"))
    args = parser.parse_args(argv)

    rw, rh = [int(x) for x in args.res.lower().split("x")]

    if args.mode == "preview_keyframes":
        run_preview_keyframes(samples=args.samples)
    elif args.mode == "render_range":
        render_frame_range(args.start, args.end, rw, rh, args.samples, args.out_dir)
    else:
        chunk_sz = (TOTAL_FRAMES + args.total_chunks - 1) // args.total_chunks
        lo = args.chunk * chunk_sz + 1
        hi = min(TOTAL_FRAMES, (args.chunk + 1) * chunk_sz)
        print(f"Rendering Chunk {args.chunk + 1}/{args.total_chunks}: frames {lo}..{hi} @ {rw}x{rh}, samples={args.samples}")
        render_frame_range(lo, hi, rw, rh, args.samples, args.out_dir)


if __name__ == "__main__":
    main()
