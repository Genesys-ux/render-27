"""
Senin 1% — Master 3-Environment Builder & Multi-Angle Evaluation Renderer
Membangun dan menyimpan 4 file .blend siap EEVEE Next:
  - blend/env_kost.blend
  - blend/env_kantor_day.blend
  - blend/env_kantor_night.blend
  - blend/env_warkop.blend
Serta merender 3 lembar grid evaluasi 2x2 (1440x1080) termasuk verifikasi integrasi
karakter 4-View-Layer (`setup_4layer_3d_compositor(..., composite_env_pass=True)`):
  - renders/env1_kost_eval.png
  - renders/env2_kantor_eval.png
  - renders/env3_warkop_eval.png

Jalankan:
    blender --background --python build_environments.py -- --env all --samples 20
"""

import argparse
import math
import os
import sys
import bpy

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from env_common import (
    ensure_col,
    move_to_col,
    point_camera_at,
    prepare_cycles_render,
    reset_env_scene,
    save_grid_2x2,
)
from env_kost import build_env_kost
from env_kantor import build_env_kantor
from env_warkop import build_env_warkop
from characters_bpy import build_character, setup_4layer_3d_compositor


def _add_cam(scene, name="Eval_Cam"):
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)
    move_to_col(cam, col_rig)
    scene.camera = cam
    return cam


def _render_single_panel(scene, cam, cam_loc, target_loc, lens, out_path):
    point_camera_at(cam, cam_loc, target_loc, lens=lens)
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    print("Rendered panel:", out_path)
    return out_path


def run_kost(blend_dir, render_dir, samples=20):
    scene = reset_env_scene(720, 540)
    info = build_env_kost(scene)
    cam = _add_cam(scene)
    point_camera_at(cam, (-1.18, -1.24, 1.46), (0.38, 0.38, 0.72), lens=22.0)

    bp = os.path.join(blend_dir, "env_kost.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp)
    print("Saved blend:", bp)

    # Panels 1-3: Environment & Hero Props only
    prepare_cycles_render(scene, samples=samples, keep_transparent=False, sun_obj=info["sun"], has_characters=False)
    p1 = _render_single_panel(scene, cam, (-0.98, -0.95, 1.48), (0.42, 0.42, 0.72), 21.0, os.path.join(render_dir, "_tmp_kost_1.png"))
    p2 = _render_single_panel(scene, cam, (-0.25, -0.35, 0.92), (0.78, -0.80, 0.44), 32.0, os.path.join(render_dir, "_tmp_kost_2.png"))
    p3 = _render_single_panel(scene, cam, (-2.68, -1.75, 1.38), (-1.95, 0.55, 1.18), 28.0, os.path.join(render_dir, "_tmp_kost_3.png"))

    # Panel 4: 4-View-Layer Character Integration (Bima + Bu Ratna in Lorong Kost)
    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    build_character("bima", location=(-2.02, -0.45, 0.0), rot_z=math.radians(-32.0), collections=cols, single_layer_3d=False)
    build_character("bu_ratna", location=(-2.62, 0.30, 0.0), rot_z=math.radians(24.0), collections=cols, single_layer_3d=False)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True, sun_obj=info["sun"], has_characters=True)
    p4 = _render_single_panel(scene, cam, (-2.55, -2.55, 1.24), (-2.28, -0.05, 1.02), 28.0, os.path.join(render_dir, "_tmp_kost_4.png"))

    out_grid = os.path.join(render_dir, "env1_kost_eval.png")
    save_grid_2x2(p1, p2, p3, p4, out_grid)
    for tmp in (p1, p2, p3, p4):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved grid:", out_grid)


def run_kantor(blend_dir, render_dir, samples=20):
    # Part A: Kantor DAY (Siang 5500K) + Panel 4 Characters
    scene = reset_env_scene(720, 540)
    info_day = build_env_kantor(scene, mode="day")
    cam = _add_cam(scene)
    point_camera_at(cam, (2.65, -2.65, 2.05), (-1.15, 1.65, 1.05), lens=24.0)

    bp_day = os.path.join(blend_dir, "env_kantor_day.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp_day)
    print("Saved blend:", bp_day)

    prepare_cycles_render(scene, samples=samples, keep_transparent=False, sun_obj=info_day["sun"], has_characters=False)
    p1 = _render_single_panel(scene, cam, (2.65, -2.65, 2.05), (-1.15, 1.65, 1.05), 24.0, os.path.join(render_dir, "_tmp_kantor_1.png"))
    p2 = _render_single_panel(scene, cam, (-0.55, 0.15, 1.48), (-1.85, 1.60, 0.96), 28.0, os.path.join(render_dir, "_tmp_kantor_2.png"))

    cols = setup_4layer_3d_compositor(scene, env_collections=[info_day["root_col"]], composite_env_pass=True)
    build_character("bima", location=(-1.45, 0.55, 0.0), rot_z=math.radians(-22.0), collections=cols, single_layer_3d=False)
    build_character("dina", location=(-2.45, 0.35, 0.0), rot_z=math.radians(32.0), collections=cols, single_layer_3d=False)
    build_character("pak_hendra", location=(-0.20, 0.55, 0.0), rot_z=math.radians(-26.0), collections=cols, single_layer_3d=False)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True, sun_obj=info_day["sun"], has_characters=True)
    p4 = _render_single_panel(scene, cam, (0.45, -0.75, 1.34), (-1.45, 0.85, 0.98), 24.0, os.path.join(render_dir, "_tmp_kantor_4.png"))

    # Part B: Kantor NIGHT (Lembur — Blue Monitor Glow)
    scene_n = reset_env_scene(720, 540)
    info_night = build_env_kantor(scene_n, mode="night")
    cam_n = _add_cam(scene_n)
    point_camera_at(cam_n, (-0.45, 0.05, 1.45), (-1.65, 1.55, 0.98), lens=26.0)

    bp_night = os.path.join(blend_dir, "env_kantor_night.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp_night)
    print("Saved blend:", bp_night)

    prepare_cycles_render(scene_n, samples=samples, keep_transparent=False, sun_obj=info_night["sun"], has_characters=False)
    p3 = _render_single_panel(scene_n, cam_n, (-0.45, 0.05, 1.45), (-1.65, 1.55, 0.98), 26.0, os.path.join(render_dir, "_tmp_kantor_3.png"))

    out_grid = os.path.join(render_dir, "env2_kantor_eval.png")
    save_grid_2x2(p1, p2, p3, p4, out_grid)
    for tmp in (p1, p2, p3, p4):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved grid:", out_grid)


def run_warkop(blend_dir, render_dir, samples=20):
    scene = reset_env_scene(720, 540)
    info = build_env_warkop(scene)
    cam = _add_cam(scene)
    point_camera_at(cam, (-2.85, -4.45, 1.48), (0.15, 1.45, 1.05), lens=28.0)

    bp = os.path.join(blend_dir, "env_warkop.blend")
    bpy.ops.wm.save_as_mainfile(filepath=bp)
    print("Saved blend:", bp)

    prepare_cycles_render(scene, samples=samples, keep_transparent=False, sun_obj=info["sun"], has_characters=False)
    p1 = _render_single_panel(scene, cam, (-2.85, -4.45, 1.48), (0.15, 1.45, 1.05), 28.0, os.path.join(render_dir, "_tmp_warkop_1.png"))
    p2 = _render_single_panel(scene, cam, (-0.65, 0.25, 1.24), (0.12, 1.28, 0.94), 42.0, os.path.join(render_dir, "_tmp_warkop_2.png"))
    p3 = _render_single_panel(scene, cam, (0.35, 0.95, 1.38), (0.10, 2.52, 1.22), 24.0, os.path.join(render_dir, "_tmp_warkop_3.png"))

    cols = setup_4layer_3d_compositor(scene, env_collections=[info["root_col"]], composite_env_pass=True)
    build_character("bima", location=(-0.78, 0.30, 0.14), rot_z=math.radians(32.0), collections=cols, single_layer_3d=False)
    build_character("mas_agung", location=(0.62, 1.92, 0.14), rot_z=math.radians(-24.0), collections=cols, single_layer_3d=False)
    prepare_cycles_render(scene, samples=samples, keep_transparent=True, sun_obj=info["sun"], has_characters=True)
    p4 = _render_single_panel(scene, cam, (-1.45, -2.35, 1.28), (-0.05, 1.15, 1.05), 28.0, os.path.join(render_dir, "_tmp_warkop_4.png"))

    out_grid = os.path.join(render_dir, "env3_warkop_eval.png")
    save_grid_2x2(p1, p2, p3, p4, out_grid)
    for tmp in (p1, p2, p3, p4):
        if os.path.exists(tmp):
            os.remove(tmp)
    print("Saved grid:", out_grid)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Senin 1% Environment Builder & Evaluator")
    parser.add_argument("--env", choices=["all", "kost", "kantor", "warkop"], default="all")
    parser.add_argument("--samples", type=int, default=20)
    args = parser.parse_args(argv)

    blend_dir = os.path.join(BASE_DIR, "blend")
    render_dir = os.path.join(BASE_DIR, "renders")
    os.makedirs(blend_dir, exist_ok=True)
    os.makedirs(render_dir, exist_ok=True)

    if args.env in ("all", "kost"):
        run_kost(blend_dir, render_dir, samples=args.samples)
    if args.env in ("all", "kantor"):
        run_kantor(blend_dir, render_dir, samples=args.samples)
    if args.env in ("all", "warkop"):
        run_warkop(blend_dir, render_dir, samples=args.samples)


if __name__ == "__main__":
    main()
