"""
Lokasi 2: Kantor Open-Space (Siang ke Malam) — "Senin 1%" (Revised High-Detail & Anti-Clipping)
Atmosfer:
  - mode="day": Lampu neon putih dingin (5500K) terasa steril & melelahkan mata,
                cahaya siang cerah dari jendela kaca besar menghadap skyline kota.
  - mode="night": Lampu neon utama mati, tersisa cahaya biru dari monitor ganda Bima
                menyorot wajah/meja + lampu kota berpendar di luar jendela.
Kompatibel penuh dengan env_common.py, hierarchy Col_Env_Kantor, pivot animasi, dan anchors.
"""

import math
import random
import bpy
import bmesh
from env_common import (
    OUTLINE_HERO,
    OUTLINE_CTX,
    ensure_col,
    ensure_env_hierarchy,
    move_to_col,
    make_outline_mat,
    make_stylized_mat,
    make_emissive_mat,
    make_glass_mat,
    make_painterly_sky_world,
    add_box,
    add_cyl,
    add_sphere,
    add_torus,
    add_curve_tube,
    add_cable_catenary,
    add_text_3d,
)


# ====================================================================
# PROPORTIONAL OUTLINE SCALES (Garis rapi, tidak menelan detail kecil)
# ====================================================================
OL_ARCH = min(OUTLINE_CTX, 0.0034)           # Partisi kubikel, mullion, pipa AC, lampu gantung
OL_FURN = min(OUTLINE_HERO * 0.38, 0.0034)   # Meja, kursi, monitor, whiteboard, fotokopi, pantry
OL_PROP = min(OUTLINE_CTX * 0.44, 0.0021)    # Laci dorong, PC tower, microwave, galon, pot, map
OL_SMALL = min(OUTLINE_CTX * 0.26, 0.0013)   # Gelas kopi, mug, keyboard, mouse, kalender, buku


# ====================================================================
# LOCAL PROCEDURAL BMESH & PROP BUILDERS (Anti-Clipping & Blender 4.2)
# ====================================================================

def _make_mesh_obj(
    name,
    bm,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    smooth=True,
    outline=0.0,
    mat_outline=None,
    parent=None,
    outer_vert_indices=None,
):
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = smooth

    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = rot
    if mat is not None:
        obj.data.materials.append(mat)
    move_to_col(obj, col)
    if parent is not None:
        obj.parent = parent

    if outline > 0.0 and mat_outline is not None:
        obj.data.materials.append(mat_outline)
        mod = obj.modifiers.new("Outline_Solidify", type="SOLIDIFY")
        mod.thickness = outline
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.material_offset = 1
        mod.use_even_offset = False
        mod.thickness_clamp = 0.0

        if outer_vert_indices:
            vg = obj.vertex_groups.new(name="OuterShell")
            vg.add(list(outer_vert_indices), 1.0, "REPLACE")
            mod.vertex_group = "OuterShell"
            mod.thickness_vertex_group = 0.0
    return obj


def _add_hollow_vessel(
    name,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    r_bot=0.032,
    r_top=0.042,
    height=0.105,
    wall=0.005,
    rim_flare=0.003,
    seg=22,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Wadah berongga bebas tembus outline di sisi dalam (cup kopi, mug, pot, tempat sampah)."""
    bm = bmesh.new()
    safe_wall = max(wall, outline * 2.5 + 0.0018)
    rim_h = min(0.016, height * 0.12)
    r_in_top = max(0.005, r_top - safe_wall)
    r_in_bot = max(0.005, r_bot - safe_wall)

    profile = [
        (r_bot, 0.0),
        (r_top, height - rim_h),
        (r_top + rim_flare, height - rim_h * 0.35),
        (r_top + rim_flare * 0.35, height),
        (r_in_top, height - rim_h * 0.25),
        (r_in_bot, safe_wall),
    ]

    rings = []
    for r, z in profile:
        ring = []
        for i in range(seg):
            ang = 2.0 * math.pi * i / seg
            ring.append(bm.verts.new((math.cos(ang) * r, math.sin(ang) * r, z)))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r_a = rings[ri]
        r_b = rings[ri + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((r_a[i], r_a[ni], r_b[ni], r_b[i]))

    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])

    bm.verts.index_update()
    outer_ids = [v.index for ri in range(4) for v in rings[ri]]
    return _make_mesh_obj(
        name,
        bm,
        mat,
        col,
        loc,
        rot,
        True,
        outline,
        mat_outline,
        parent,
        outer_vert_indices=outer_ids,
    )


def _add_contoured_cushion(name, mat, col, loc, rot, sx, sy, sz, curve_y=0.0, waterfall=False, outline=0.0, mat_outline=None, parent=None):
    """Bantalan dudukan/sandaran kursi ergonomis dengan tepi membulat dan lekukan halus."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=4, use_grid_fill=True)

    for v in bm.verts:
        u = v.co.x * 2.0  # -1..1
        w = v.co.y * 2.0  # -1..1
        t = v.co.z * 2.0  # -1..1
        edge_round = 1.0 - 0.08 * (u * u * w * w)
        puff = 1.0 - 0.20 * (u * u) - 0.16 * (w * w)
        x = u * (sx * 0.5) * edge_round
        y = w * (sy * 0.5) * edge_round
        z = t * (sz * 0.5) * (0.45 + 0.55 * math.sqrt(max(0.1, puff)))
        if waterfall and w > 0.45:
            # Tepi depan dudukan sedikit melengkung turun agar nyaman diduduki
            z -= 0.022 * ((w - 0.45) / 0.55) ** 2
        if curve_y != 0.0:
            # Lengkungan lumbar pada sandaran kursi
            y += curve_y * (1.0 - u * u) - 0.022 * (u * u)
        v.co = (x, y, z)

    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_outline, parent)


def _build_swivel_chair(name_pfx, loc, rot_z, col, m_fabric, m_dark, m_chrome, mat_out, outline):
    """Kursi kerja ergonomis: kaki bintang 5, roda ganda, gas lift, tuas tinggi, dudukan & sandaran kontur."""
    piv = bpy.data.objects.new(name_pfx + "_Pivot", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)

    # Hub tengah & 5 kaki bintang miring + roda ganda menyentuh Z=0.0
    add_cyl(name_pfx + "_BaseHub", m_dark, col, (0.0, 0.0, 0.105), r=0.044, d=0.070, seg=14, parent=piv)
    for k in range(5):
        ang = k * (2.0 * math.pi / 5.0)
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(f"{name_pfx}_BaseArm_{k}", m_dark, col, (ca * 0.145, sa * 0.145, 0.086), (0.0, 0.14, ang), size=(0.27, 0.036, 0.028), bevel=0.006, parent=piv)
        # Rumah roda + 2 roda kembar menyentuh lantai tepat di Z=0.0
        wx, wy = ca * 0.255, sa * 0.255
        add_cyl(f"{name_pfx}_CasterStem_{k}", m_chrome, col, (wx, wy, 0.056), r=0.008, d=0.034, seg=8, parent=piv)
        add_box(f"{name_pfx}_CasterHood_{k}", m_dark, col, (wx, wy, 0.040), (0.0, 0.0, ang), size=(0.048, 0.044, 0.022), bevel=0.004, parent=piv)
        for off in [-0.014, 0.014]:
            add_cyl(f"{name_pfx}_Wheel_{k}_{off:+.3f}", m_dark, col, (wx - sa * off, wy + ca * off, 0.025), (math.pi * 0.5, 0.0, ang), r=0.025, d=0.011, seg=12, parent=piv)

    # Gas lift + shroud teleskopik + mekanisme bawah + tuas pengatur
    add_cyl(name_pfx + "_GasShroud", m_dark, col, (0.0, 0.0, 0.195), r=0.032, r2=0.028, d=0.14, seg=14, parent=piv)
    add_cyl(name_pfx + "_GasLift", m_chrome, col, (0.0, 0.0, 0.315), r=0.020, d=0.17, seg=12, parent=piv)
    add_box(name_pfx + "_TiltMech", m_dark, col, (0.0, -0.02, 0.398), size=(0.18, 0.22, 0.048), bevel=0.006, parent=piv)
    add_cyl(name_pfx + "_HeightLever", m_chrome, col, (0.135, -0.01, 0.395), (0.0, math.pi * 0.5, 0.0), r=0.0055, d=0.12, seg=8, parent=piv)
    add_box(name_pfx + "_LeverPad", m_dark, col, (0.20, -0.01, 0.395), size=(0.042, 0.024, 0.012), bevel=0.003, parent=piv)

    # Cangkang bawah dudukan + bantalan ergonomis
    add_box(name_pfx + "_SeatPan", m_dark, col, (0.0, 0.0, 0.426), size=(0.44, 0.42, 0.024), bevel=0.008, parent=piv)
    _add_contoured_cushion(name_pfx + "_Seat", m_fabric, col, (0.0, 0.005, 0.458), (0.0, 0.0, 0.0), 0.46, 0.44, 0.072, waterfall=True, outline=outline, mat_outline=mat_out, parent=piv)

    # Tulang penyangga sandaran + bingkai luar + bantalan sandaran berkontur lumbar
    add_box(name_pfx + "_BackBarLow", m_dark, col, (0.0, -0.15, 0.415), (0.0, 0.0, 0.0), size=(0.068, 0.19, 0.026), bevel=0.005, parent=piv)
    add_box(name_pfx + "_BackSpine", m_dark, col, (0.0, -0.242, 0.625), (0.10, 0.0, 0.0), size=(0.068, 0.032, 0.43), bevel=0.006, parent=piv)
    add_box(name_pfx + "_BackShell", m_dark, col, (0.0, -0.228, 0.785), (0.10, 0.0, 0.0), size=(0.44, 0.028, 0.48), bevel=0.014, outline=outline * 0.8, mat_outline=mat_out, parent=piv)
    _add_contoured_cushion(name_pfx + "_Backrest", m_fabric, col, (0.0, -0.204, 0.785), (0.10, 0.0, 0.0), 0.41, 0.048, 0.45, curve_y=0.024, outline=outline, mat_outline=mat_out, parent=piv)

    # Sandaran tangan T-arm dengan bantalan lembut
    for sx in [-0.245, 0.245]:
        add_box(f"{name_pfx}_ArmLow_{sx:+.3f}", m_dark, col, (sx * 0.78, -0.02, 0.418), size=(0.11, 0.034, 0.022), bevel=0.004, parent=piv)
        add_box(f"{name_pfx}_ArmV_{sx:+.3f}", m_dark, col, (sx, -0.02, 0.525), size=(0.028, 0.036, 0.205), bevel=0.005, parent=piv)
        add_box(f"{name_pfx}_ArmPad_{sx:+.3f}", m_dark, col, (sx, 0.025, 0.635), size=(0.056, 0.235, 0.026), bevel=0.009, outline=outline * 0.7, mat_outline=mat_out, parent=piv)
    return piv


def _add_detailed_keyboard(pfx, col, parent, loc, rot_z, mat_body, mat_key, mat_accent, mat_out, outline):
    """Keyboard modern dengan bodi miring & klaster tombol nyata."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent

    add_box(pfx + "_Base", mat_body, col, (0.0, 0.0, 0.009), (-0.05, 0.0, 0.0), size=(0.41, 0.138, 0.015), bevel=0.003, outline=outline, mat_outline=mat_out, parent=piv)
    # 5 baris blok tombol (Function, 3 baris alpha, baris spasi) + Numpad kanan
    row_specs = [
        (0.044, -0.048, 0.265, 0.014),
        (0.024, -0.048, 0.268, 0.016),
        (0.003, -0.048, 0.268, 0.016),
        (-0.018, -0.048, 0.268, 0.016),
        (-0.040, -0.058, 0.132, 0.016),  # Spacebar
    ]
    for ri, (ry, rx, rw, rd) in enumerate(row_specs):
        add_box(pfx + f"_Row_{ri}", mat_key, col, (rx, ry, 0.0185 + ry * 0.05), (-0.05, 0.0, 0.0), size=(rw, rd, 0.007), bevel=0.0015, parent=piv)
    # Esc merah kecil & blok numpad + tombol panah
    add_box(pfx + "_Esc", mat_accent, col, (-0.175, 0.044, 0.021), (-0.05, 0.0, 0.0), size=(0.016, 0.014, 0.007), parent=piv)
    add_box(pfx + "_Arrows", mat_key, col, (0.072, -0.036, 0.017), (-0.05, 0.0, 0.0), size=(0.046, 0.026, 0.007), bevel=0.0015, parent=piv)
    add_box(pfx + "_Numpad", mat_key, col, (0.148, 0.004, 0.019), (-0.05, 0.0, 0.0), size=(0.068, 0.095, 0.007), bevel=0.0015, parent=piv)
    return piv


def _add_detailed_mouse(pfx, col, parent, loc, rot_z, mat_body, mat_wheel, mat_out, outline):
    """Mouse ergonomis + scroll wheel."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent
    add_sphere(pfx + "_Body", mat_body, col, (0.0, 0.0, 0.014), scale=(0.032, 0.054, 0.019), seg=14, rings=8, outline=outline, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_Wheel", mat_wheel, col, (0.0, 0.022, 0.029), (0.0, math.pi * 0.5, 0.0), r=0.0065, d=0.007, seg=10, parent=piv)
    return piv


def _add_disposable_coffee_cup(pfx, col, parent, loc, rot_z, mat_cup, mat_sleeve, mat_lid, mat_out, outline, tilted=False):
    """Gelas kopi kertas realistis: cangkang berongga, heat sleeve karton, & tutup plastik berlubang."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent

    _add_hollow_vessel(pfx + "_Body", mat_cup, col, (0.0, 0.0, 0.0), r_bot=0.026, r_top=0.036, height=0.104, wall=0.0035, rim_flare=0.002, seg=20, outline=outline, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_Sleeve", mat_sleeve, col, (0.0, 0.0, 0.052), r=0.0305, r2=0.0335, d=0.044, seg=20, parent=piv)
    # Tutup plastik bertingkat + lubang teguk
    lid_rot = (0.06, 0.0, 0.2) if tilted else (0.0, 0.0, 0.0)
    add_cyl(pfx + "_LidRim", mat_lid, col, (0.0, 0.0, 0.107), lid_rot, r=0.0385, d=0.010, seg=20, outline=outline * 0.85, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_LidDome", mat_lid, col, (0.0, 0.0, 0.115), lid_rot, r=0.035, r2=0.031, d=0.009, seg=20, parent=piv)
    add_box(pfx + "_SipSpout", mat_lid, col, (0.0, -0.024, 0.121), lid_rot, size=(0.014, 0.008, 0.006), parent=piv)
    return piv


def _add_monitor_ui(pfx, col, parent, screen_w, screen_h, is_night, mat_hdr, mat_card, mat_line, mat_accent, variant=0):
    """Elemen UI tipis di depan permukaan layar agar monitor terlihat hidup & realistis."""
    y_ui = -0.0195
    # Top window bar & bottom taskbar
    add_box(pfx + "_TopBar", mat_hdr, col, (0.0, y_ui, screen_h * 0.44), size=(screen_w * 0.96, 0.0018, screen_h * 0.09), parent=parent)
    add_box(pfx + "_TaskBar", mat_hdr, col, (0.0, y_ui, -screen_h * 0.45), size=(screen_w * 0.96, 0.0018, screen_h * 0.07), parent=parent)
    # Left sidebar
    add_box(pfx + "_SideBar", mat_hdr, col, (-screen_w * 0.37, y_ui, 0.0), size=(screen_w * 0.20, 0.0018, screen_h * 0.78), parent=parent)

    if variant == 0:
        # Spreadsheet / dashboard grid
        for r in range(5):
            rz = 0.085 - r * 0.042
            add_box(pfx + f"_Row_{r}", mat_card if r % 2 == 0 else mat_line, col, (screen_w * 0.10, y_ui - 0.0008, rz), size=(screen_w * 0.68, 0.0014, 0.024), parent=parent)
        add_box(pfx + "_AlertBadge", mat_accent, col, (screen_w * 0.32, y_ui - 0.0014, 0.085), size=(0.075, 0.0014, 0.026), parent=parent)
    else:
        # Code / document & mini chart panels
        add_box(pfx + "_PanelL", mat_card, col, (-0.02, y_ui - 0.0008, 0.01), size=(0.17, 0.0014, 0.19), parent=parent)
        add_box(pfx + "_PanelR", mat_card, col, (0.16, y_ui - 0.0008, 0.01), size=(0.14, 0.0014, 0.19), parent=parent)
        for li in range(4):
            add_box(pfx + f"_Code_{li}", mat_line, col, (-0.03, y_ui - 0.0014, 0.07 - li * 0.036), size=(0.12 - (li % 2) * 0.03, 0.0012, 0.014), parent=parent)
        for bi, bh in enumerate([0.05, 0.09, 0.07, 0.12]):
            add_box(pfx + f"_Bar_{bi}", mat_accent if bi == 3 else mat_line, col, (0.115 + bi * 0.030, y_ui - 0.0014, -0.07 + bh * 0.5), size=(0.018, 0.0014, bh), parent=parent)


def _add_rolling_pedestal(pfx, col, parent, loc, mat_body, mat_front, mat_dark, mat_chrome, mat_out, outline):
    """Laci dorong 3 tingkat berdiri mantap di lantai (roda + 3 muka laci + gagang + kunci)."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent

    # 4 roda kecil menyentuh Z=0.0
    for cx in [-0.14, 0.14]:
        for cy in [-0.21, 0.21]:
            add_cyl(pfx + f"_Wheel_{cx:+.2f}_{cy:+.2f}", mat_dark, col, (cx, cy, 0.018), (0.0, math.pi * 0.5, 0.0), r=0.018, d=0.018, seg=10, parent=piv)
    # Bodi kabinet (bottom Z=0.036, top Z=0.596 — lega 12cm di bawah meja Z=0.72)
    add_box(pfx + "_Body", mat_body, col, (0.0, 0.0, 0.316), size=(0.36, 0.52, 0.56), bevel=0.006, outline=outline, mat_outline=mat_out, parent=piv)
    # 3 muka laci + gagang aluminium + lubang kunci atas
    for di, (dz, dh) in enumerate([(0.495, 0.145), (0.335, 0.145), (0.145, 0.205)]):
        add_box(pfx + f"_DrawerF_{di}", mat_front, col, (0.0, -0.264, dz), size=(0.336, 0.014, dh), bevel=0.003, parent=piv)
        add_box(pfx + f"_Handle_{di}", mat_chrome, col, (0.0, -0.278, dz + dh * 0.28), size=(0.11, 0.014, 0.012), bevel=0.002, parent=piv)
    add_cyl(pfx + "_Lock", mat_chrome, col, (0.125, -0.273, 0.535), (math.pi * 0.5, 0.0, 0.0), r=0.009, d=0.008, seg=10, parent=piv)
    return piv


def _add_tropical_potted_plant(pfx, loc, col, mat_pot, mat_soil, mat_leaf1, mat_leaf2, mat_out, outline, scale=1.0, seed=19):
    """Tanaman hias indoor kantor dengan pot keramik berongga, tanah, batang bercabang & daun melengkung."""
    rng = random.Random(seed)
    piv = bpy.data.objects.new(pfx + "Plant_Pivot", None)
    piv.location = loc
    piv.scale = (scale, scale, scale)
    move_to_col(piv, col)

    _add_hollow_vessel(
        pfx + "Pot",
        mat_pot,
        col,
        (0.0, 0.0, 0.0),
        r_bot=0.125,
        r_top=0.165,
        height=0.30,
        wall=0.014,
        rim_flare=0.012,
        seg=22,
        outline=outline,
        mat_outline=mat_out,
        parent=piv,
    )
    add_sphere(pfx + "Soil", mat_soil, col, (0.0, 0.0, 0.265), scale=(0.146, 0.146, 0.030), seg=14, rings=8, parent=piv)

    for li in range(11):
        ang = li * (2.0 * math.pi / 11.0) + rng.uniform(-0.18, 0.18)
        tier = 0 if li < 5 else 1
        h_stem = rng.uniform(0.24, 0.40) if tier == 0 else rng.uniform(0.42, 0.66)
        spread = rng.uniform(0.18, 0.28) if tier == 0 else rng.uniform(0.10, 0.20)
        sx = math.cos(ang) * spread
        sy = math.sin(ang) * spread
        lmat = mat_leaf1 if li % 2 == 0 else mat_leaf2
        add_curve_tube(
            pfx + f"Stem_{li}",
            [(0.0, 0.0, 0.26), (sx * 0.45, sy * 0.45, 0.26 + h_stem * 0.65), (sx, sy, 0.26 + h_stem)],
            0.006,
            mat_leaf1,
            col,
            parent=piv,
        )
        bm = bmesh.new()
        nx_l, ny_l = 4, 6
        l_len = rng.uniform(0.16, 0.23)
        l_wid = rng.uniform(0.085, 0.125)
        grid = []
        for j in range(ny_l + 1):
            v = j / ny_l
            w_env = math.sin(v * math.pi) ** 0.72
            droop = -0.055 * (v ** 1.8)
            row = []
            for i in range(nx_l + 1):
                u = (i / nx_l) - 0.5
                cup = 0.014 * abs(u) * w_env
                row.append(bm.verts.new((v * l_len, u * l_wid * w_env, droop + cup)))
            grid.append(row)
        for j in range(ny_l):
            for i in range(nx_l):
                bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.004)
        _make_mesh_obj(
            pfx + f"Leaf_{li}",
            bm,
            lmat,
            col,
            loc=(sx, sy, 0.26 + h_stem),
            rot=(rng.uniform(-0.16, 0.16), rng.uniform(0.16, 0.40), ang),
            smooth=True,
            outline=outline * 0.6,
            mat_outline=mat_out,
            parent=piv,
        )
    return piv


# ====================================================================
# MAIN ENVIRONMENT BUILDER
# ====================================================================

def build_env_kantor(scene=None, mode="day"):
    """mode in ('day', 'night')."""
    is_night = (mode == "night")
    scene = scene or bpy.context.scene
    root_col, cols = ensure_env_hierarchy("Col_Env_Kantor", scene=scene)
    col_arch = cols["Arch_Shell"]
    col_l1 = cols["L1_Hero"]
    col_l2 = cols["L2_Storytelling"]
    col_l3 = cols["L3_MicroClutter"]
    col_dyn = cols["Dynamic_Animated"]
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)

    mat_out = make_outline_mat("Mat_Env_Outline_Ink", "#111318")

    # Sky & Window Backdrop
    if is_night:
        make_painterly_sky_world(
            scene,
            zenith_hex="#070B18",
            horizon_hex="#15203B",
            nadir_hex="#090D16",
            sun_hex=None,
            strength=0.45,
            clouds=True,
            cloud_hex="#1E2C4D",
            cloud_shadow_hex="#0D1426",
        )
    else:
        make_painterly_sky_world(
            scene,
            zenith_hex="#68A4D9",
            horizon_hex="#DCEAF7",
            nadir_hex="#BAC6D4",
            sun_hex="#FFFDF5",
            sun_dir=(-0.35, 0.80, 0.45),
            strength=1.12,
            clouds=True,
            cloud_hex="#FFFFFF",
            cloud_shadow_hex="#C5D4E6",
        )

    # Lighting Setup: Cool 5500K Fluorescent (Day) vs Dark + Blue Monitor Light (Night)
    sun_ld = bpy.data.lights.new("Kantor_Window_Sun", type="SUN")
    sun_ld.energy = 0.55 if is_night else 3.2
    sun_ld.color = (0.35, 0.52, 0.92) if is_night else (0.94, 0.97, 1.0)
    sun_ld.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("Kantor_Window_Sun", sun_ld)
    sun_obj.rotation_euler = (math.radians(56.0), math.radians(-12.0), math.radians(160.0))
    move_to_col(sun_obj, col_rig)

    ceiling_lights = []
    for lx in [-2.4, 0.0, 2.4]:
        for ly in [-1.0, 1.8]:
            ald = bpy.data.lights.new(f"Kantor_Fluoro_{lx:+.1f}_{ly:+.1f}", type="AREA")
            if is_night:
                ald.energy = 26.0 if (lx > 1.5 and ly < 0.0) else 3.5
                ald.color = (0.55, 0.68, 0.95)
            else:
                ald.energy = 155.0
                ald.color = (0.91, 0.96, 1.0)
            ald.size = 1.65
            aobj = bpy.data.objects.new(ald.name, ald)
            aobj.location = (lx, ly, 3.05)
            move_to_col(aobj, col_rig)
            ceiling_lights.append(aobj)

    mon_ld = bpy.data.lights.new("Kantor_Monitor_BlueGlow", type="AREA")
    mon_ld.energy = 95.0 if is_night else 14.0
    mon_ld.color = (0.28, 0.60, 1.0)
    mon_ld.size = 0.85
    mon_light_obj = bpy.data.objects.new("Kantor_Monitor_BlueGlow", mon_ld)
    mon_light_obj.location = (-1.60, 1.66, 1.04)
    mon_light_obj.rotation_euler = (math.radians(-78.0), 0.0, 0.0)
    move_to_col(mon_light_obj, col_rig)

    # Materials
    m_carpet = make_stylized_mat("Mat_Kantor_Carpet", "#5B6575", tex_kind="concrete_office", hex_alt="#444D5C", tex_scale=4.2, tex_mix=0.35)
    m_wall = make_stylized_mat("Mat_Kantor_Wall", "#E5EAF0", tex_kind="plaster_peel", hex_alt="#CBD4E0", tex_scale=3.2, tex_mix=0.18)
    m_baseboard = make_stylized_mat("Mat_Kantor_Baseboard", "#475569", tex_kind="plain_noise", hex_alt="#334155")
    m_ceil = make_stylized_mat("Mat_Kantor_Ceiling", "#2B313D", tex_kind="concrete_office", hex_alt="#1D222B", tex_scale=3.0)
    m_duct = make_stylized_mat("Mat_Kantor_Duct", "#94A3B8", tex_kind="metal_brushed", hex_alt="#64748B", glossy=True, gloss_strength=0.25)
    m_mullion = make_stylized_mat("Mat_Kantor_Mullion", "#272D38", tex_kind="metal_brushed", hex_alt="#171B22")
    m_cubicle = make_stylized_mat("Mat_Kantor_Cubicle", "#6C7B8E", tex_kind="fabric_crumpled", hex_alt="#515E70", tex_scale=5.0)
    m_blind = make_stylized_mat("Mat_Kantor_RollerBlind", "#CBD5E1", tex_kind="fabric_crumpled", hex_alt="#94A3B8", tex_scale=6.0)
    m_desk = make_stylized_mat("Mat_Kantor_DeskTop", "#E8DEC8", tex_kind="wood", hex_alt="#CBBFA6", tex_scale=4.0, tex_mix=0.22)
    m_deskmat = make_stylized_mat("Mat_Kantor_DeskMat", "#26303D", tex_kind="fabric_crumpled", hex_alt="#1B232E")
    m_dark_metal = make_stylized_mat("Mat_Kantor_DarkMetal", "#1E242E", tex_kind="metal_brushed", hex_alt="#12161D", glossy=True, gloss_strength=0.22)
    m_keycap = make_stylized_mat("Mat_Kantor_Keycap", "#333D4B", tex_kind="plain_noise", hex_alt="#232A35")
    m_chair_bima = make_stylized_mat("Mat_Kantor_ChairBima", "#334155", tex_kind="fabric_crumpled", hex_alt="#1E293B")
    m_chair_dina = make_stylized_mat("Mat_Kantor_ChairDina", "#6EE7B7", tex_kind="fabric_crumpled", hex_alt="#34D399")
    m_paper = make_stylized_mat("Mat_Kantor_Paper", "#F8FAFC", tex_kind="paper_grid", hex_alt="#DCE3EC")
    m_glass = make_glass_mat("Mat_Kantor_Glass", "#BFE8F5", alpha=0.16)
    m_frost_glass = make_glass_mat("Mat_Kantor_FrostGlass", "#DCEEF5", alpha=0.34)
    m_chrome = make_stylized_mat("Mat_Kantor_Chrome", "#CBD5E1", tex_kind="metal_brushed", glossy=True, gloss_strength=0.35)
    m_copier = make_stylized_mat("Mat_Kantor_Copier", "#DDE4ED", tex_kind="plain_noise", hex_alt="#B4BFCE", glossy=True, gloss_strength=0.18)
    m_drawer_front = make_stylized_mat("Mat_Kantor_DrawerFront", "#CFD8E3", tex_kind="plain_noise", hex_alt="#B6C2D1")
    m_tile_splash = make_stylized_mat("Mat_Kantor_PantryTile", "#F1F5F9", tex_kind="ceramic_tile", hex_alt="#CBD5E1", tex_scale=8.0, tex_mix=0.32)
    m_fire_red = make_stylized_mat("Mat_Kantor_FireRed", "#B91C1C", tex_kind="plain_noise", hex_alt="#7F1D1D", glossy=True, gloss_strength=0.25)
    m_safety_yel = make_stylized_mat("Mat_Kantor_SafetyYel", "#EAB308", tex_kind="plain_noise")
    m_sleeve = make_stylized_mat("Mat_Kantor_CupSleeve", "#9C7A54", tex_kind="paper_grid", hex_alt="#7D5E3C")
    m_soil = make_stylized_mat("Mat_Kantor_Soil", "#4A3728", tex_kind="plaster_peel", hex_alt="#2E2016")

    m_fluoro_panel = make_emissive_mat("Mat_Kantor_FluoroTube", "#1E293B" if is_night else "#F0F8FF", strength=0.4 if is_night else 5.2)
    m_pantry_lamp = make_emissive_mat("Mat_Kantor_PantryLamp", "#93C5FD" if is_night else "#F0F8FF", strength=2.2 if is_night else 5.2)
    m_screen_blue = make_emissive_mat("Mat_Kantor_ScreenBlue", "#2563EB", strength=3.2 if is_night else 1.8)
    m_screen_cyan = make_emissive_mat("Mat_Kantor_ScreenCyan", "#3B82F6", strength=2.8 if is_night else 1.6)
    m_ui_hdr = make_emissive_mat("Mat_Kantor_UIHdr", "#1E3A8A", strength=1.5 if is_night else 0.9)
    m_ui_card = make_emissive_mat("Mat_Kantor_UICard", "#93C5FD", strength=2.4 if is_night else 1.5)
    m_ui_line = make_emissive_mat("Mat_Kantor_UILine", "#E0F2FE", strength=2.6 if is_night else 1.6)
    m_ui_accent = make_emissive_mat("Mat_Kantor_UIAccent", "#F97316", strength=2.5 if is_night else 1.6)
    m_led_green = make_emissive_mat("Mat_Kantor_LedGreen", "#22C55E", strength=2.4)
    m_red_mark = make_emissive_mat("Mat_Kantor_RedMark", "#DC2626", strength=1.3)
    m_screen_off = make_stylized_mat("Mat_Kantor_ScreenOff", "#18202C", tex_kind="plain_noise", glossy=True, gloss_strength=0.22)

    # ================================================================
    # 1. ARCH_SHELL — Lantai, Plafon Ekspos (HVAC + Cable Tray), Jendela + Blinds, Skyline
    # ================================================================
    add_box("Kantor_Floor", m_carpet, col_arch, (0.0, 0.75, -0.05), size=(10.4, 8.9, 0.10))
    add_box("Kantor_Ceiling", m_ceil, col_arch, (0.0, 0.75, 3.60), size=(10.4, 8.9, 0.10))
    add_box("Kantor_Wall_W", m_wall, col_arch, (-5.10, 0.75, 1.775), size=(0.16, 8.9, 3.55))
    add_box("Kantor_Wall_E", m_wall, col_arch, (5.10, 0.75, 1.775), size=(0.16, 8.9, 3.55))
    add_box("Kantor_Wall_S", m_wall, col_arch, (0.0, -3.60, 1.775), size=(10.4, 0.16, 3.55))
    # Plin dinding (baseboards) & pilar struktur sudut
    add_box("Kantor_Baseboard_W", m_baseboard, col_arch, (-5.012, 0.75, 0.055), size=(0.018, 8.6, 0.11))
    add_box("Kantor_Baseboard_E", m_baseboard, col_arch, (5.012, 0.75, 0.055), size=(0.018, 8.6, 0.11))
    add_box("Kantor_Baseboard_S", m_baseboard, col_arch, (0.0, -3.512, 0.055), size=(10.04, 0.018, 0.11))
    for px in [-4.86, 4.86]:
        add_box(f"Kantor_CornerCol_{px:+.2f}", m_wall, col_arch, (px, 4.72, 1.775), size=(0.32, 0.32, 3.55), bevel=0.008, outline=OL_ARCH, mat_outline=mat_out)

    # North Panoramic Glass Window Wall (Y=+4.90) + Mullions + Roller Blinds
    add_box("Kantor_WinSill", m_wall, col_arch, (0.0, 4.90, 0.25), size=(10.2, 0.22, 0.50), outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kantor_WinSillCap", m_mullion, col_arch, (0.0, 4.88, 0.505), size=(10.1, 0.25, 0.025), bevel=0.004)
    add_box("Kantor_WinHeader", m_mullion, col_arch, (0.0, 4.90, 3.45), size=(10.2, 0.22, 0.20))
    add_box("Kantor_WinGlass", m_glass, col_arch, (0.0, 4.90, 1.92), size=(10.0, 0.02, 2.84))
    mullion_xs = [-4.8, -3.2, -1.6, 0.0, 1.6, 3.2, 4.8]
    for mx in mullion_xs:
        add_box(f"Kantor_MullionV_{mx:+.1f}", m_mullion, col_arch, (mx, 4.90, 1.92), size=(0.08, 0.14, 2.86), outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kantor_MullionH", m_mullion, col_arch, (0.0, 4.90, 2.55), size=(10.0, 0.12, 0.065))

    # Roller blinds di tiap bentang jendela dengan tinggi gulungan bervariasi alami
    blind_drops = [0.68, 0.36, 0.52, 0.30, 0.62, 0.44]
    for bi in range(len(mullion_xs) - 1):
        bx = 0.5 * (mullion_xs[bi] + mullion_xs[bi + 1])
        drop = blind_drops[bi]
        add_cyl(f"Kantor_BlindRoll_{bi}", m_chrome, col_arch, (bx, 4.81, 3.31), (0.0, math.pi * 0.5, 0.0), r=0.024, d=1.48, seg=12)
        add_box(f"Kantor_BlindSheet_{bi}", m_blind, col_arch, (bx, 4.81, 3.31 - drop * 0.5), size=(1.46, 0.006, drop))
        add_cyl(f"Kantor_BlindBar_{bi}", m_mullion, col_arch, (bx, 4.81, 3.31 - drop), (0.0, math.pi * 0.5, 0.0), r=0.009, d=1.47, seg=8)

    # City Skyline Towers outside North window (28 multi-depth CBD towers, elevated LRT viaduct & rooftop beacons)
    m_bldg = make_stylized_mat("Mat_Kantor_SkylineBldg", "#1E293B" if is_night else "#76879E", tex_kind="concrete_office", hex_alt="#0F172A" if is_night else "#58687E", tex_scale=2.2)
    m_bldg_far = make_stylized_mat("Mat_Kantor_SkylineFar", "#172033" if is_night else "#94A5BA", tex_kind="concrete_office", hex_alt="#0B1120" if is_night else "#7C8FA6", tex_scale=2.6)
    m_win_warm = make_emissive_mat("Mat_Kantor_CityWinGlow", "#FBBF24", strength=2.2 if is_night else 0.18)
    m_win_cool = make_emissive_mat("Mat_Kantor_CityWinCool", "#93C5FD", strength=1.8 if is_night else 0.15)
    m_beacon_r = make_emissive_mat("Mat_Kantor_SkyBeaconRed", "#EF4444", strength=4.2)
    rng = random.Random(102)
    for bi in range(28):
        tier = bi % 3
        bx = -17.5 + bi * 1.28 + rng.uniform(-0.22, 0.22)
        by = 9.8 + tier * 5.2 + rng.uniform(0.0, 2.8)
        bh = rng.uniform(8.5, 16.5) + tier * 3.8
        bw = rng.uniform(1.4, 2.3)
        bmat_cur = m_bldg if tier < 2 else m_bldg_far
        add_box(f"City_Tower_{bi}", bmat_cur, col_arch, (bx, by, bh * 0.5 - 2.0), size=(bw, bw * 0.9, bh), outline=OL_ARCH * 0.55, mat_outline=mat_out)
        # Mahkota atap, podium setback & antena gedung
        add_box(f"City_Crown_{bi}", bmat_cur, col_arch, (bx, by, bh - 1.80), size=(bw * 0.65, bw * 0.58, 0.65))
        if bi % 2 == 0:
            add_cyl(f"City_Spire_{bi}", m_mullion, col_arch, (bx, by, bh - 0.7), r=0.04, d=1.8, seg=6)
            add_sphere(f"City_Beacon_{bi}", m_beacon_r, col_arch, (bx, by, bh + 0.25), r=0.075, seg=8, rings=6)
        cols_n = 3 if bw < 1.95 else 4
        col_step = (bw * 0.76) / cols_n
        floors_n = int((bh - 3.0) / 1.05)
        for fl in range(min(floors_n, 13)):
            wz = 0.8 + fl * 1.05
            if wz > bh - 2.4:
                break
            for ci in range(cols_n):
                if rng.random() < 0.28:
                    continue
                wx = bx - (bw * 0.38) + (ci + 0.5) * col_step
                wmat = m_win_warm if rng.random() < 0.62 else m_win_cool
                add_box(f"City_Win_{bi}_{fl}_{ci}", wmat, col_arch, (wx, by - bw * 0.455, wz), size=(col_step * 0.68, 0.04, 0.40))

    # Jalan layang / LRT viaduct di seberang gedung + tiang pancang terlihat dari jendela utara
    add_box("City_ViaductDeck", m_bldg, col_arch, (0.0, 8.4, 0.35), size=(32.0, 1.4, 0.55), outline=OL_ARCH * 0.5, mat_outline=mat_out)
    for px in range(-12, 13, 4):
        add_box(f"City_ViaductPillar_{px}", m_bldg, col_arch, (float(px), 8.4, -1.2), size=(0.55, 0.65, 2.8))

    # Background interior corner dressing (rak arsip tinggi & tanaman kantor di sudut kanan/kiri belakang)
    add_box("Bg_TallCabinet_R", m_mullion, col_arch, (3.95, 4.15, 1.05), size=(0.88, 0.48, 2.10), bevel=0.015, outline=OL_ARCH, mat_outline=mat_out)
    add_cyl("Bg_Pot_L", make_stylized_mat("Mat_Kantor_PotB", "#D6CFC2", tex_kind="ceramic_tile"), col_arch, (-4.15, 4.05, 0.28), r=0.22, r2=0.28, d=0.56, seg=12, outline=OL_ARCH, mat_outline=mat_out)
    add_sphere("Bg_Plant_L", make_stylized_mat("Mat_Kantor_FoliageB", "#2D6A4F", tex_kind="foliage", hex_alt="#1B4332"), col_arch, (-4.15, 4.05, 0.92), scale=(0.38, 0.38, 0.52), seg=10, rings=7)

    # Exposed Ceiling HVAC Ducts + Diffusers + Metal Cable Tray + Sprinkler Pipe + Fluorescent Fixtures
    for dy in [-1.4, 0.8, 3.0]:
        add_box(f"Kantor_ACDuct_{dy:+.1f}", m_duct, col_arch, (0.0, dy, 3.28), size=(9.8, 0.42, 0.28), bevel=0.015, outline=OL_ARCH, mat_outline=mat_out)
        for fx in [-3.5, -1.2, 1.2, 3.5]:
            add_box(f"Kantor_ACFlange_{dy:+.1f}_{fx:+.1f}", m_mullion, col_arch, (fx, dy, 3.28), size=(0.04, 0.46, 0.32))
            add_cyl(f"Kantor_ACHanger_{dy:+.1f}_{fx:+.1f}", m_mullion, col_arch, (fx, dy, 3.45), r=0.011, d=0.24, seg=6)
        # Kisi diffuser udara di bawah pipa AC
        for gx in [-2.4, 0.0, 2.4]:
            add_box(f"Kantor_ACGrille_{dy:+.1f}_{gx:+.1f}", m_mullion, col_arch, (gx, dy, 3.132), size=(0.36, 0.26, 0.018))
    add_box("Kantor_ACMainSpine", m_duct, col_arch, (-4.35, 0.75, 3.30), size=(0.50, 8.2, 0.32), bevel=0.015, outline=OL_ARCH, mat_outline=mat_out)

    # Cable tray plafon & pipa sprinkler merah
    for ty in [-0.30, 1.95]:
        add_box(f"Kantor_CableTray_{ty:+.2f}", m_mullion, col_arch, (0.0, ty, 3.34), size=(9.4, 0.20, 0.032))
        add_cyl(f"Kantor_TrayBundle_{ty:+.2f}", m_dark_metal, col_arch, (0.0, ty, 3.368), (0.0, math.pi * 0.5, 0.0), r=0.018, d=9.2, seg=8)
    add_cyl("Kantor_SprinklerPipe", m_fire_red, col_arch, (0.0, 2.35, 3.44), (0.0, math.pi * 0.5, 0.0), r=0.016, d=9.6, seg=8)

    # Hanging LED Fluorescent Light Fixtures
    for lx in [-2.4, 0.0, 2.4]:
        for ly in [-1.0, 1.8]:
            lmat = m_pantry_lamp if (lx > 1.5 and ly < 0.0) else m_fluoro_panel
            add_box(f"Kantor_LightBody_{lx:+.1f}_{ly:+.1f}", m_mullion, col_arch, (lx, ly, 3.08), size=(1.35, 0.18, 0.058), bevel=0.008, outline=OL_ARCH, mat_outline=mat_out)
            add_box(f"Kantor_LightTube_{lx:+.1f}_{ly:+.1f}", lmat, col_arch, (lx, ly, 3.046), size=(1.28, 0.12, 0.016))
            for sx in [-0.52, 0.52]:
                add_cyl(f"Kantor_LightRod_{lx:+.1f}_{ly:+.1f}_{sx:+.2f}", m_mullion, col_arch, (lx + sx, ly, 3.32), r=0.008, d=0.48, seg=6)

    # Low Cubicle Partitions dengan frame aluminium, strip kaca buram atas, & kaki baja
    for bay_x0, bay_x1, tag_s in [(-3.85, -0.85, "L"), (0.85, 3.85, "R")]:
        bx_mid = (bay_x0 + bay_x1) * 0.5
        bw = abs(bay_x1 - bay_x0)
        for py in [-1.15, 1.95]:
            add_box(f"Cubicle_Back_{tag_s}_{py:+.2f}", m_cubicle, col_arch, (bx_mid, py, 0.56), size=(bw, 0.056, 1.06), bevel=0.006, outline=OL_ARCH, mat_outline=mat_out)
            add_box(f"Cubicle_Kick_{tag_s}_{py:+.2f}", m_mullion, col_arch, (bx_mid, py, 0.032), size=(bw, 0.062, 0.064))
            add_box(f"Cubicle_MidRail_{tag_s}_{py:+.2f}", m_mullion, col_arch, (bx_mid, py, 1.105), size=(bw + 0.02, 0.064, 0.030))
            # Strip kaca buram privasi di bagian atas partisi belakang
            add_box(f"Cubicle_FrostTop_{tag_s}_{py:+.2f}", m_frost_glass, col_arch, (bx_mid, py, 1.205), size=(bw - 0.06, 0.014, 0.17))
            add_box(f"Cubicle_Cap_{tag_s}_{py:+.2f}", m_mullion, col_arch, (bx_mid, py, 1.30), size=(bw + 0.02, 0.044, 0.024))
        for px in [bay_x0, bx_mid, bay_x1]:
            for sy_c, suf in [(1.50, "A"), (-1.60, "B")]:
                add_box(f"Cubicle_Side_{tag_s}_{px:+.2f}_{suf}", m_cubicle, col_arch, (px, sy_c, 0.56), size=(0.054, 0.88, 1.06), bevel=0.006, outline=OL_ARCH, mat_outline=mat_out)
                add_box(f"Cubicle_SideCap_{tag_s}_{px:+.2f}_{suf}", m_mullion, col_arch, (px, sy_c, 1.105), size=(0.062, 0.90, 0.030))
                add_box(f"Cubicle_SideKick_{tag_s}_{px:+.2f}_{suf}", m_mullion, col_arch, (px, sy_c, 0.032), size=(0.060, 0.88, 0.064))
                # Tiang penutup tepi depan partisi
                front_y = sy_c - 0.445
                add_box(f"Cubicle_EndPost_{tag_s}_{px:+.2f}_{suf}", m_mullion, col_arch, (px, front_y, 0.56), size=(0.060, 0.026, 1.12), bevel=0.004)

    # ================================================================
    # 2. L1_HERO — Meja Bima (Anti-Clipping), Kursi Ergonomis, Whiteboard Kaca
    # ================================================================
    # 2A. Hero_BimaDesk at (-1.60, +1.54, 0.0), width 1.36m x depth 0.68m (4cm lega dari semua partisi!)
    bdesk = bpy.data.objects.new("Hero_BimaDesk_Pivot", None)
    bdesk.location = (-1.60, 1.54, 0.0)
    move_to_col(bdesk, col_l1)

    add_box("BimaDesk_Top", m_desk, col_l1, (0.0, 0.0, 0.740), size=(1.36, 0.68, 0.032), bevel=0.006, outline=OL_FURN, mat_outline=mat_out, parent=bdesk)
    # Rangka besi bawah + kaki + palang kaki + lubang kabel grommet
    add_box("BimaDesk_Apron", m_dark_metal, col_l1, (0.0, 0.16, 0.708), size=(1.28, 0.036, 0.034), parent=bdesk)
    add_cyl("BimaDesk_Grommet", m_dark_metal, col_l1, (0.0, 0.27, 0.757), r=0.028, d=0.005, seg=14, parent=bdesk)
    for lx in [-0.645, 0.645]:
        for ly in [-0.28, 0.28]:
            add_box(f"BimaDesk_Leg_{lx:+.3f}_{ly:+.2f}", m_dark_metal, col_l1, (lx, ly, 0.362), size=(0.036, 0.036, 0.724), bevel=0.004, parent=bdesk)
            add_cyl(f"BimaDesk_Foot_{lx:+.3f}_{ly:+.2f}", m_dark_metal, col_l1, (lx, ly, 0.008), r=0.022, d=0.016, seg=10, parent=bdesk)
        add_box(f"BimaDesk_SideRail_{lx:+.3f}", m_dark_metal, col_l1, (lx, 0.0, 0.08), size=(0.026, 0.56, 0.028), parent=bdesk)

    # Laci dorong 3 tingkat berdiri mantap di lantai (Z=0.0) + PC Tower di kiri bawah
    _add_rolling_pedestal("BimaDesk_Pedestal", col_l1, bdesk, (0.42, -0.02, 0.0), m_wall, m_drawer_front, m_dark_metal, m_chrome, mat_out, OL_PROP)
    add_box("Bima_PCTower", m_dark_metal, col_l1, (-0.47, 0.02, 0.225), size=(0.20, 0.44, 0.45), bevel=0.008, outline=OL_PROP, mat_outline=mat_out, parent=bdesk)
    add_box("Bima_PCFrontMesh", m_mullion, col_l1, (-0.47, -0.202, 0.215), size=(0.155, 0.008, 0.34), parent=bdesk)
    add_cyl("Bima_PCPowerLed", m_led_green, col_l1, (-0.47, -0.204, 0.415), (math.pi * 0.5, 0.0, 0.0), r=0.007, d=0.005, seg=10, parent=bdesk)

    # Dual 24" Monitors (spaced cleanly: gap tengah 5.5cm, sticky notes bebas tabrakan!)
    sticky_cols = ["#FEF08A", "#F472B6", "#6EE7B7", "#FB923C", "#BAE6FD"]
    sticky_mats = [make_stylized_mat(f"Mat_Sticky_{i}", c, tex_kind="paper_grid") for i, c in enumerate(sticky_cols)]
    for side, mx, mrot in [("L", -0.285, -0.14), ("R", 0.285, 0.14)]:
        add_box(f"Bima_MonFoot_{side}", m_dark_metal, col_l1, (mx, 0.20, 0.764), size=(0.19, 0.15, 0.014), bevel=0.004, parent=bdesk)
        add_box(f"Bima_MonNeck_{side}", m_dark_metal, col_l1, (mx, 0.23, 0.895), size=(0.048, 0.036, 0.25), bevel=0.004, parent=bdesk)
        mpiv = bpy.data.objects.new(f"Bima_Monitor_{side}_Pivot", None)
        mpiv.location = (mx, 0.185, 1.03)
        mpiv.rotation_euler = (0.0, 0.0, mrot)
        mpiv.parent = bdesk
        move_to_col(mpiv, col_l1)

        add_box(f"Bima_MonFrame_{side}", m_dark_metal, col_l1, (0.0, 0.0, 0.0), size=(0.52, 0.028, 0.32), bevel=0.005, outline=OL_FURN, mat_outline=mat_out, parent=mpiv)
        add_box(f"Bima_MonScreen_{side}", m_screen_blue if side == "L" else m_screen_cyan, col_l1, (0.0, -0.0155, 0.004), size=(0.485, 0.003, 0.278), parent=mpiv)
        add_cyl(f"Bima_MonLed_{side}", m_led_green, col_l1, (0.21, -0.015, -0.148), (math.pi * 0.5, 0.0, 0.0), r=0.0035, d=0.004, seg=8, parent=mpiv)
        _add_monitor_ui(f"Bima_UI_{side}", col_l1, mpiv, 0.485, 0.278, is_night, m_ui_hdr, m_ui_card, m_ui_line, m_ui_accent, variant=0 if side == "L" else 1)

        # Sticky notes hanya di tepi atas, bawah, & sisi LUAR monitor agar tidak saling bertabrakan di celah tengah!
        if side == "L":
            note_positions = [
                (-0.21, 0.155), (-0.12, 0.155), (-0.02, 0.155), (0.08, 0.155), (0.17, 0.155),
                (-0.255, 0.075), (-0.255, -0.020), (-0.16, -0.152),
            ]
        else:
            note_positions = [
                (-0.17, 0.155), (-0.07, 0.155), (0.03, 0.155), (0.13, 0.155), (0.21, 0.155),
                (0.255, 0.080), (0.255, -0.030), (0.16, -0.152),
            ]
        for ni, (nx, nz) in enumerate(note_positions):
            nm = sticky_mats[(ni + (2 if side == "R" else 0)) % len(sticky_mats)]
            add_box(f"Bima_Sticky_{side}_{ni}", nm, col_l1, (nx, -0.0185, nz), (0.0, rng.uniform(-0.11, 0.11), 0.0), size=(0.052, 0.0025, 0.052), outline=OL_SMALL * 0.65, mat_outline=mat_out, parent=mpiv)

    # Desk mat + Keyboard ber-tombol + Mouse + Ponsel Bima di meja
    add_box("BimaDesk_Mat", m_deskmat, col_l1, (-0.02, -0.13, 0.758), size=(0.68, 0.27, 0.004), bevel=0.002, parent=bdesk)
    _add_detailed_keyboard("BimaDesk_Keyboard", col_l1, bdesk, (-0.09, -0.12, 0.760), 0.0, m_dark_metal, m_keycap, m_red_mark, mat_out, OL_SMALL)
    _add_detailed_mouse("BimaDesk_Mouse", col_l1, bdesk, (0.20, -0.13, 0.760), -0.06, m_dark_metal, m_chrome, mat_out, OL_SMALL)
    # Ponsel Bima di sisi kiri desk mat
    add_box("BimaDesk_Phone", m_dark_metal, col_l1, (-0.42, -0.17, 0.762), (0.0, 0.0, 0.22), size=(0.072, 0.142, 0.009), bevel=0.003, outline=OL_SMALL * 0.8, mat_outline=mat_out, parent=bdesk)
    add_box("BimaDesk_PhoneScr", m_screen_off, col_l1, (-0.42, -0.17, 0.7675), (0.0, 0.0, 0.22), size=(0.064, 0.128, 0.002), parent=bdesk)

    # Kalender Meja A-Frame dengan ring spiral & coretan X merah bersih (bebas clipping)
    cal_piv = bpy.data.objects.new("BimaDesk_Calendar_Pivot", None)
    cal_piv.location = (-0.54, -0.02, 0.756)
    cal_piv.rotation_euler = (0.0, 0.0, math.radians(-24.0))
    cal_piv.parent = bdesk
    move_to_col(cal_piv, col_l1)
    # Rangka segitiga A-frame (depan, belakang, alas)
    add_box("Cal_StandFront", m_dark_metal, col_l1, (0.0, -0.016, 0.064), (0.24, 0.0, 0.0), size=(0.165, 0.007, 0.135), bevel=0.002, outline=OL_SMALL, mat_outline=mat_out, parent=cal_piv)
    add_box("Cal_StandBack", m_dark_metal, col_l1, (0.0, 0.016, 0.064), (-0.24, 0.0, 0.0), size=(0.165, 0.007, 0.135), bevel=0.002, parent=cal_piv)
    add_box("Cal_StandBot", m_dark_metal, col_l1, (0.0, 0.0, 0.003), size=(0.165, 0.064, 0.005), parent=cal_piv)
    # Halaman kalender + pita bulan merah + 5 ring kawat spiral atas
    add_box("Cal_Page", m_paper, col_l1, (0.0, -0.023, 0.066), (0.24, 0.0, 0.0), size=(0.155, 0.006, 0.118), parent=cal_piv)
    add_box("Cal_MonthBar", m_fire_red, col_l1, (0.0, -0.016, 0.106), (0.24, 0.0, 0.0), size=(0.152, 0.003, 0.022), parent=cal_piv)
    for rx in [-0.056, -0.028, 0.0, 0.028, 0.056]:
        add_torus(f"Cal_Spiral_{rx:+.3f}", m_chrome, col_l1, (rx, 0.0, 0.132), (0.0, math.pi * 0.5, 0.0), maj=0.010, min_r=0.002, seg=10, parent=cal_piv)
    # Coretan silang merah mengambang tipis 2mm di depan permukaan kertas miring
    for xi, (cx, cz) in enumerate([(-0.040, 0.072), (0.0, 0.072), (0.040, 0.046), (-0.040, 0.046)]):
        # Offset y menyesuaikan sudut miring 0.24 rad agar duduk rata di atas halaman
        cy_surf = -0.0285 + (cz - 0.066) * math.tan(0.24)
        add_box(f"Cal_RedX1_{xi}", m_red_mark, col_l1, (cx, cy_surf, cz), (0.24, 0.78, 0.0), size=(0.024, 0.0025, 0.0045), parent=cal_piv)
        add_box(f"Cal_RedX2_{xi}", m_red_mark, col_l1, (cx, cy_surf, cz), (0.24, -0.78, 0.0), size=(0.024, 0.0025, 0.0045), parent=cal_piv)

    # Tumpukan Map Plastik realistis (sampul warna + tumpukan kertas putih di dalam + binder clip)
    folder_hex = ["#DC2626", "#2563EB", "#F59E0B", "#16A34A", "#DC2626", "#E2E8F0", "#2563EB"]
    folder_mats = [make_stylized_mat(f"Mat_Kantor_Folder_{i}", h, tex_kind="plain_noise", glossy=True, gloss_strength=0.16) for i, h in enumerate(["#DC2626", "#2563EB", "#F59E0B", "#16A34A", "#E2E8F0"])]
    f_idx_map = [0, 1, 2, 3, 0, 4, 1]
    for fi, mi in enumerate(f_idx_map):
        fz = 0.768 + fi * 0.0235
        fang = math.radians((fi % 3 - 1) * 5.5)
        add_box(f"BimaDesk_FolderCover_{fi}", folder_mats[mi], col_l1, (0.48, -0.05, fz), (0.0, 0.0, fang), size=(0.225, 0.295, 0.020), bevel=0.0025, outline=OL_SMALL, mat_outline=mat_out, parent=bdesk)
        # Lembaran kertas putih sedikit menyembul dari tepi depan & kiri map
        add_box(f"BimaDesk_FolderPaper_{fi}", m_paper, col_l1, (0.476, -0.054, fz), (0.0, 0.0, fang), size=(0.220, 0.292, 0.012), parent=bdesk)
    # Penjepit kertas (binder clip) di map paling atas
    add_box("BimaDesk_BinderClip", m_dark_metal, col_l1, (0.48, -0.195, 0.916), (0.0, 0.0, 0.08), size=(0.034, 0.018, 0.016), bevel=0.002, parent=bdesk)

    # 3 Gelas Kopi Kertas Realistis (berongga, heat sleeve, tutup dome) + Pen Holder berisi pulpen
    m_cup = make_stylized_mat("Mat_Kantor_PaperCup", "#F1E8D6", tex_kind="paper_grid", hex_alt="#D7C7A8")
    for ci, (cx, cy, crot, ctilt) in enumerate([(-0.52, -0.22, 0.3, False), (-0.42, -0.25, -0.4, True), (0.31, -0.23, 0.8, False)]):
        _add_disposable_coffee_cup(f"BimaDesk_Cup_{ci}", col_l1, bdesk, (cx, cy, 0.756), crot, m_cup, m_sleeve, m_paper, mat_out, OL_SMALL, tilted=ctilt)

    _add_hollow_vessel("BimaDesk_PenCup", m_dark_metal, col_l1, (0.58, 0.16, 0.756), r_bot=0.032, r_top=0.035, height=0.092, wall=0.004, rim_flare=0.001, seg=16, outline=OL_SMALL, mat_outline=mat_out, parent=bdesk)
    for pi, (px, py, prot_x, prot_y, pmat) in enumerate([
        (0.575, 0.162, 0.14, -0.08, m_fire_red),
        (0.588, 0.155, -0.12, 0.12, m_screen_blue),
        (0.580, 0.168, 0.08, 0.16, m_safety_yel),
    ]):
        add_cyl(f"BimaDesk_Pen_{pi}", pmat, col_l1, (px, py, 0.825), (prot_x, prot_y, 0.0), r=0.0045, d=0.135, seg=8, parent=bdesk)

    # Swivel Chairs for Bima & Dina (tetap menjaga posisi & nama pivot!)
    bima_chair = _build_swivel_chair("Hero_Chair_Bima", (-1.60, 0.84, 0.0), math.radians(12.0), col_l1, m_chair_bima, m_dark_metal, m_chrome, mat_out, OL_FURN)
    dina_chair = _build_swivel_chair("Hero_Chair_Dina", (-3.10, 0.70, 0.0), math.radians(-22.0), col_l1, m_chair_dina, m_dark_metal, m_chrome, mat_out, OL_FURN)

    # 2B. Hero_Whiteboard on West Wall (X=-4.96, Y=+1.35, Z=1.58) dengan baut sudut, spidol, penghapus & magnet
    wb_piv = bpy.data.objects.new("Hero_Whiteboard_Pivot", None)
    wb_piv.location = (-4.96, 1.35, 1.58)
    move_to_col(wb_piv, col_l1)
    add_box("Whiteboard_Frame", m_chrome, col_l1, (0.0, 0.0, 0.0), size=(0.042, 2.30, 1.24), bevel=0.007, outline=OL_FURN, mat_outline=mat_out, parent=wb_piv)
    add_box("Whiteboard_Glass", m_paper, col_l1, (0.020, 0.0, 0.0), size=(0.014, 2.18, 1.12), parent=wb_piv)
    for by in [-1.05, 1.05]:
        for bz in [-0.52, 0.52]:
            add_cyl(f"Whiteboard_Bolt_{by:+.2f}_{bz:+.2f}", m_chrome, col_l1, (0.030, by, bz), (0.0, math.pi * 0.5, 0.0), r=0.014, d=0.014, seg=12, parent=wb_piv)
    # Baki spidol + 3 spidol warna + penghapus papan tulis
    add_box("Whiteboard_Tray", m_chrome, col_l1, (0.056, 0.0, -0.585), size=(0.072, 0.68, 0.018), bevel=0.003, outline=OL_SMALL, mat_outline=mat_out, parent=wb_piv)
    for mi, (my, mcol) in enumerate([(-0.18, m_dark_metal), (-0.02, m_fire_red), (0.14, m_screen_blue)]):
        add_cyl(f"Whiteboard_Marker_{mi}", m_paper, col_l1, (0.062, my, -0.568), (math.pi * 0.5, 0.0, 0.05), r=0.008, d=0.125, seg=10, parent=wb_piv)
        add_cyl(f"Whiteboard_MarkerCap_{mi}", mcol, col_l1, (0.062, my + 0.055, -0.568), (math.pi * 0.5, 0.0, 0.05), r=0.009, d=0.036, seg=10, parent=wb_piv)
    add_box("Whiteboard_Eraser", m_dark_metal, col_l1, (0.058, 0.27, -0.558), size=(0.044, 0.11, 0.032), bevel=0.004, parent=wb_piv)

    # Grafik, Sumbu X/Y, Pie Chart, Magnet + Kertas Tempel & Teks "TARGET Q4 - REVISI!!"
    m_chart_b = make_stylized_mat("Mat_Chart_Blue", "#2563EB", tex_kind="plain_noise")
    m_chart_g = make_stylized_mat("Mat_Chart_Green", "#16A34A", tex_kind="plain_noise")
    add_text_3d("Whiteboard_Hdr", "TARGET Q4 - REVISI!!", m_red_mark, col_l1, (0.033, -0.35, 0.42), (math.pi * 0.5, 0.0, math.pi * 0.5), size=0.108, extrude=0.005, parent=wb_piv)
    # Sumbu grafik batang
    add_box("Whiteboard_AxisX", m_dark_metal, col_l1, (0.031, -0.42, -0.39), size=(0.004, 1.02, 0.010), parent=wb_piv)
    add_box("Whiteboard_AxisY", m_dark_metal, col_l1, (0.031, -0.92, -0.06), size=(0.004, 0.010, 0.68), parent=wb_piv)
    for gi, gh in enumerate([0.22, 0.36, 0.28, 0.48, 0.56, 0.40]):
        add_box(f"Whiteboard_Bar_{gi}", m_chart_b if gi % 2 == 0 else m_chart_g, col_l1, (0.032, -0.82 + gi * 0.16, -0.385 + gh * 0.5), size=(0.005, 0.088, gh), parent=wb_piv)
    add_curve_tube("Whiteboard_LineGraph", [(0.034, 0.20, -0.25), (0.034, 0.42, -0.05), (0.034, 0.62, -0.18), (0.034, 0.85, 0.28)], 0.010, m_red_mark, col_l1, parent=wb_piv)
    add_torus("Whiteboard_PieRing", m_chart_b, col_l1, (0.034, 0.54, 0.23), (0.0, math.pi * 0.5, 0.0), maj=0.135, min_r=0.013, seg=20, parent=wb_piv)
    # Lembar jadwal tertempel magnet di sudut kanan bawah whiteboard
    add_box("Whiteboard_MemoSheet", m_paper, col_l1, (0.030, 0.86, -0.28), (0.04, 0.0, 0.0), size=(0.004, 0.20, 0.26), parent=wb_piv)
    add_cyl("Whiteboard_Magnet", m_fire_red, col_l1, (0.035, 0.86, -0.17), (0.0, math.pi * 0.5, 0.0), r=0.014, d=0.008, seg=12, parent=wb_piv)

    # ================================================================
    # 3. L2_STORYTELLING — 5 Kubikel Rekan Kerja Berisi, Fotokopi, Tanaman, Pantry & Jam
    # ================================================================
    # Cluster A: 5 Kubikel Rekan Kerja (berpusat tepat di tengah tiap bay: -3.10, -1.60, +1.60, +3.10)
    coworker_locs = [
        ("Dina", -3.10, 1.54, math.radians(-18.0), True),
        ("CW1", -1.60, -1.56, math.radians(15.0), False),
        ("CW2", -3.10, -1.56, math.radians(-10.0), False),
        ("CW3", 1.60, 1.54, math.radians(-14.0), False),
        ("CW4", 3.10, 1.54, math.radians(20.0), False),
    ]
    m_tumbler_dina = make_stylized_mat("Mat_Kantor_DinaTumbler", "#10B981", tex_kind="plain_noise", glossy=True, gloss_strength=0.25)
    m_mug_cw = make_stylized_mat("Mat_Kantor_MugCW", "#F8FAFC", tex_kind="ceramic_tile", glossy=True, gloss_strength=0.22)
    m_succ_leaf = make_stylized_mat("Mat_Kantor_Succulent", "#22C55E", tex_kind="foliage")

    for idx, (cname, dx, dy, ch_rot, is_dina) in enumerate(coworker_locs):
        cw_piv = bpy.data.objects.new(f"Desk_{cname}_Pivot", None)
        cw_piv.location = (dx, dy, 0.0)
        move_to_col(cw_piv, col_l2)

        add_box(f"Desk_{cname}_Top", m_desk, col_l2, (0.0, 0.0, 0.740), size=(1.34, 0.68, 0.032), bevel=0.006, outline=OL_FURN * 0.9, mat_outline=mat_out, parent=cw_piv)
        for lx in [-0.635, 0.635]:
            for ly in [-0.27, 0.27]:
                add_box(f"Desk_{cname}_Leg_{lx:+.3f}_{ly:+.2f}", m_dark_metal, col_l2, (lx, ly, 0.362), size=(0.034, 0.034, 0.724), parent=cw_piv)
            add_box(f"Desk_{cname}_Rail_{lx:+.3f}", m_dark_metal, col_l2, (lx, 0.0, 0.08), size=(0.024, 0.54, 0.024), parent=cw_piv)

        # Laci bawah meja rekan kerja
        _add_rolling_pedestal(f"Desk_{cname}_Ped", col_l2, cw_piv, (0.41 if idx % 2 == 0 else -0.41, -0.02, 0.0), m_wall, m_drawer_front, m_dark_metal, m_chrome, mat_out, OL_PROP * 0.85)

        # Monitor + stand + UI (hidup siang hari pada sebagian meja, mati di malam hari)
        add_box(f"Desk_{cname}_MonFoot", m_dark_metal, col_l2, (0.0, 0.20, 0.763), size=(0.19, 0.14, 0.014), bevel=0.003, parent=cw_piv)
        add_box(f"Desk_{cname}_MonStand", m_dark_metal, col_l2, (0.0, 0.23, 0.89), size=(0.048, 0.036, 0.24), parent=cw_piv)
        scr_active = (not is_night) and (is_dina or idx in (1, 3))
        scr_mat = m_screen_cyan if scr_active else m_screen_off
        cw_mon = bpy.data.objects.new(f"Desk_{cname}_MonPiv", None)
        cw_mon.location = (0.0, 0.185, 1.02)
        cw_mon.parent = cw_piv
        move_to_col(cw_mon, col_l2)
        add_box(f"Desk_{cname}_Mon", m_dark_metal, col_l2, (0.0, 0.0, 0.0), size=(0.54, 0.028, 0.32), bevel=0.005, outline=OL_FURN * 0.85, mat_outline=mat_out, parent=cw_mon)
        add_box(f"Desk_{cname}_Scr", scr_mat, col_l2, (0.0, -0.0155, 0.004), size=(0.50, 0.003, 0.28), parent=cw_mon)
        if scr_active:
            _add_monitor_ui(f"Desk_{cname}_UI", col_l2, cw_mon, 0.50, 0.28, is_night, m_ui_hdr, m_ui_card, m_ui_line, m_ui_accent, variant=idx % 2)

        # Desk mat + keyboard detail + mouse
        add_box(f"Desk_{cname}_Mat", m_deskmat, col_l2, (0.0, -0.12, 0.758), size=(0.64, 0.25, 0.003), parent=cw_piv)
        _add_detailed_keyboard(f"Desk_{cname}_Kbd", col_l2, cw_piv, (-0.06, -0.11, 0.760), 0.0, m_dark_metal, m_keycap, m_red_mark, mat_out, OL_SMALL)
        _add_detailed_mouse(f"Desk_{cname}_Mouse", col_l2, cw_piv, (0.21, -0.12, 0.760), 0.05, m_dark_metal, m_chrome, mat_out, OL_SMALL)

        # Set dressing individual tiap meja agar kantor terasa hidup & personal
        if is_dina:
            # Tumbler hijau Dina + pot sukulen mini + buku catatan & sticky notes di dinding partisi
            add_cyl("Dina_Tumbler", m_tumbler_dina, col_l2, (0.44, -0.16, 0.848), r=0.034, r2=0.038, d=0.18, seg=16, outline=OL_SMALL, mat_outline=mat_out, parent=cw_piv)
            add_cyl("Dina_TumblerCap", m_dark_metal, col_l2, (0.44, -0.16, 0.946), r=0.037, d=0.018, seg=16, parent=cw_piv)
            _add_hollow_vessel("Dina_MiniPot", m_paper, col_l2, (-0.48, 0.14, 0.756), r_bot=0.032, r_top=0.042, height=0.068, wall=0.005, rim_flare=0.002, seg=16, outline=OL_SMALL, mat_outline=mat_out, parent=cw_piv)
            add_sphere("Dina_Succulent", m_succ_leaf, col_l2, (-0.48, 0.14, 0.835), scale=(0.045, 0.045, 0.028), seg=10, rings=6, parent=cw_piv)
            add_box("Dina_Notebook", folder_mats[3], col_l2, (-0.44, -0.14, 0.764), (0.0, 0.0, -0.16), size=(0.17, 0.23, 0.014), bevel=0.002, outline=OL_SMALL, mat_outline=mat_out, parent=cw_piv)
            for dni, (dnx, dnz) in enumerate([(-0.35, 0.94), (-0.25, 0.98), (0.38, 0.96)]):
                add_box(f"Dina_WallNote_{dni}", sticky_mats[dni], col_l2, (dnx, 0.372, dnz), (0.0, rng.uniform(-0.1, 0.1), 0.0), size=(0.065, 0.003, 0.065), parent=cw_piv)
        else:
            # Tumpukan map / buku + mug keramik / laptop samping
            for fi in range(2 + (idx % 2)):
                add_box(f"Desk_{cname}_Folder_{fi}", folder_mats[(idx + fi) % len(folder_mats)], col_l2, (-0.46 if idx % 2 == 0 else 0.46, -0.06, 0.766 + fi * 0.022), (0.0, 0.0, (fi - 1) * 0.08), size=(0.21, 0.27, 0.018), bevel=0.002, outline=OL_SMALL, mat_outline=mat_out, parent=cw_piv)
            mx_mug = 0.42 if idx % 2 == 0 else -0.42
            _add_hollow_vessel(f"Desk_{cname}_Mug", m_mug_cw, col_l2, (mx_mug, -0.18, 0.756), r_bot=0.034, r_top=0.037, height=0.088, wall=0.005, rim_flare=0.001, seg=18, outline=OL_SMALL, mat_outline=mat_out, parent=cw_piv)
            add_torus(f"Desk_{cname}_MugH", m_mug_cw, col_l2, (mx_mug + 0.040, -0.18, 0.800), (math.pi * 0.5, 0.0, 0.0), maj=0.020, min_r=0.005, seg=12, parent=cw_piv)
            _build_swivel_chair(f"Chair_{cname}", (dx + rng.uniform(-0.10, 0.10), dy - 0.68, 0.0), ch_rot, col_l2, m_chair_bima, m_dark_metal, m_chrome, mat_out, OL_FURN * 0.9)

    # Cluster B: Equipment Corner (North-East) — Mesin Fotokopi Detail + Tanaman Tropis + Paper Bin Berongga
    cop_piv = bpy.data.objects.new("Kantor_Photocopier_Pivot", None)
    cop_piv.location = (4.50, 3.20, 0.0)
    cop_piv.rotation_euler = (0.0, 0.0, math.radians(90.0))  # Depan (-Y lokal) menghadap -X (ke ruang kantor)
    move_to_col(cop_piv, col_l2)

    # Roda bawah + bodi + 3 laci kertas + rongga output gelap + tutup ADF + panel sentuh
    add_box("Copier_Plinth", m_dark_metal, col_l2, (0.0, 0.0, 0.035), size=(0.68, 0.62, 0.07), parent=cop_piv)
    add_box("Copier_Base", m_copier, col_l2, (0.0, 0.0, 0.43), size=(0.72, 0.66, 0.72), bevel=0.012, outline=OL_FURN, mat_outline=mat_out, parent=cop_piv)
    for ti, tz in enumerate([0.19, 0.37, 0.55]):
        add_box(f"Copier_TrayF_{ti}", m_drawer_front, col_l2, (0.0, -0.335, tz), size=(0.56, 0.016, 0.155), bevel=0.004, parent=cop_piv)
        add_box(f"Copier_TrayH_{ti}", m_dark_metal, col_l2, (0.0, -0.346, tz + 0.035), size=(0.14, 0.012, 0.018), bevel=0.002, parent=cop_piv)
    # Rongga keluar kertas (output cavity) + lembaran hasil cetak
    add_box("Copier_OutBay", m_dark_metal, col_l2, (-0.06, -0.04, 0.84), size=(0.58, 0.56, 0.14), bevel=0.006, parent=cop_piv)
    add_box("Copier_OutPaper", m_paper, col_l2, (-0.10, -0.08, 0.79), size=(0.24, 0.30, 0.012), parent=cop_piv)
    add_box("Copier_TopDeck", m_copier, col_l2, (0.0, 0.02, 0.94), size=(0.72, 0.64, 0.07), bevel=0.010, outline=OL_FURN, mat_outline=mat_out, parent=cop_piv)
    add_box("Copier_ScannerLid", m_dark_metal, col_l2, (0.0, 0.03, 1.015), size=(0.70, 0.60, 0.085), bevel=0.012, outline=OL_FURN * 0.9, mat_outline=mat_out, parent=cop_piv)
    add_box("Copier_Panel", m_dark_metal, col_l2, (0.19, -0.345, 0.94), (0.45, 0.0, 0.0), size=(0.26, 0.036, 0.135), bevel=0.005, outline=OL_SMALL, mat_outline=mat_out, parent=cop_piv)
    add_box("Copier_Screen", m_screen_cyan if not is_night else m_screen_off, col_l2, (0.16, -0.362, 0.946), (0.45, 0.0, 0.0), size=(0.14, 0.004, 0.085), parent=cop_piv)
    add_cyl("Copier_Led", m_led_green, col_l2, (0.28, -0.360, 0.946), (math.pi * 0.5 + 0.45, 0.0, 0.0), r=0.008, d=0.005, seg=10, parent=cop_piv)
    add_box("Copier_SideTray", m_copier, col_l2, (-0.44, 0.0, 0.68), (0.0, 0.22, 0.0), size=(0.22, 0.40, 0.024), bevel=0.004, parent=cop_piv)
    add_box("Copier_PaperStack", m_paper, col_l2, (-0.43, 0.0, 0.710), (0.0, 0.22, 0.0), size=(0.17, 0.29, 0.032), parent=cop_piv)

    _add_tropical_potted_plant(
        "Kantor_PlasticPlant_",
        (4.46, 4.28, 0.0),
        col_l2,
        make_stylized_mat("Mat_Kantor_PotWhite", "#E2E8F0", tex_kind="ceramic_tile", glossy=True, gloss_strength=0.22),
        m_soil,
        make_stylized_mat("Mat_Kantor_LeafA", "#15803D", tex_kind="foliage", hex_alt="#14532D"),
        make_stylized_mat("Mat_Kantor_LeafB", "#34D399", tex_kind="foliage", hex_alt="#16A34A"),
        mat_out,
        OL_PROP,
        scale=1.50,
        seed=19,
    )
    _add_hollow_vessel("Kantor_PaperBin", m_dark_metal, col_l2, (3.70, 3.88, 0.0), r_bot=0.145, r_top=0.185, height=0.44, wall=0.008, rim_flare=0.008, seg=20, outline=OL_PROP, mat_outline=mat_out)
    for bi in range(4):
        add_sphere(f"Kantor_BinBall_{bi}", m_paper, col_l2, (3.70 + rng.uniform(-0.07, 0.07), 3.88 + rng.uniform(-0.07, 0.07), 0.14 + bi * 0.06), scale=(0.042, 0.035, 0.030), seg=7, rings=5)

    # Cluster C: Pantry Area (Flush ke Dinding Timur & Bebas Clipping dengan Dispenser!)
    add_box("Pantry_Kick", m_dark_metal, col_l2, (4.67, -1.35, 0.045), size=(0.66, 1.80, 0.09))
    add_box("Pantry_Counter", m_wall, col_l2, (4.64, -1.35, 0.485), size=(0.74, 1.84, 0.79), bevel=0.008, outline=OL_FURN, mat_outline=mat_out)
    # 4 pintu kabinet bawah + gagang
    for di, dy_c in enumerate([-2.02, -1.57, -1.13, -0.68]):
        add_box(f"Pantry_DoorLow_{di}", m_drawer_front, col_l2, (4.265, dy_c, 0.485), size=(0.016, 0.42, 0.72), bevel=0.003)
        add_cyl(f"Pantry_HandLow_{di}", m_chrome, col_l2, (4.248, dy_c + (0.15 if di % 2 == 0 else -0.15), 0.72), r=0.007, d=0.14, seg=8)
    add_box("Pantry_CounterTop", m_dark_metal, col_l2, (4.62, -1.35, 0.90), size=(0.78, 1.88, 0.044), bevel=0.006, outline=OL_FURN * 0.8, mat_outline=mat_out)
    add_box("Pantry_Backsplash", m_tile_splash, col_l2, (5.005, -1.35, 1.36), size=(0.018, 1.84, 0.88))

    add_box("Pantry_UpperCab", m_cubicle, col_l2, (4.80, -1.35, 2.15), size=(0.42, 1.84, 0.64), bevel=0.008, outline=OL_FURN, mat_outline=mat_out)
    for di, dy_c in enumerate([-2.02, -1.57, -1.13, -0.68]):
        add_box(f"Pantry_DoorUp_{di}", m_drawer_front, col_l2, (4.585, dy_c, 2.15), size=(0.016, 0.42, 0.58), bevel=0.003)
        add_cyl(f"Pantry_HandUp_{di}", m_chrome, col_l2, (4.568, dy_c + (0.15 if di % 2 == 0 else -0.15), 1.96), r=0.006, d=0.12, seg=8)

    # Microwave detail + Teko listrik + Mesin kopi + Rak gelas di atas CounterTop (Z_top = 0.922)
    add_box("Pantry_Microwave", m_copier, col_l2, (4.64, -0.86, 1.072), size=(0.38, 0.54, 0.30), bevel=0.008, outline=OL_PROP, mat_outline=mat_out)
    add_box("Pantry_MicroDoor", m_dark_metal, col_l2, (4.445, -0.92, 1.072), size=(0.016, 0.36, 0.22), bevel=0.003)
    add_cyl("Pantry_MicroHandle", m_chrome, col_l2, (4.428, -0.76, 1.072), r=0.008, d=0.19, seg=8)
    add_box("Pantry_MicroClock", m_led_green, col_l2, (4.445, -0.66, 1.155), size=(0.008, 0.085, 0.032))
    # Teko listrik
    _add_hollow_vessel("Pantry_Kettle", m_chrome, col_l2, (4.62, -1.48, 0.938), r_bot=0.072, r_top=0.056, height=0.20, wall=0.006, rim_flare=0.003, seg=18, outline=OL_SMALL, mat_outline=mat_out)
    add_cyl("Pantry_KettleBase", m_dark_metal, col_l2, (4.62, -1.48, 0.930), r=0.078, d=0.016, seg=18)
    add_torus("Pantry_KettleH", m_dark_metal, col_l2, (4.62, -1.55, 1.04), (0.0, math.pi * 0.5, 0.0), maj=0.055, min_r=0.010, seg=12)
    # 3 Mug tersusun di area pantry
    for mi, (mx_p, my_p) in enumerate([(4.46, -1.82), (4.46, -1.96), (4.58, -1.90)]):
        _add_hollow_vessel(f"Pantry_Mug_{mi}", m_mug_cw, col_l2, (mx_p, my_p, 0.922), r_bot=0.034, r_top=0.037, height=0.088, wall=0.005, rim_flare=0.001, seg=16, outline=OL_SMALL, mat_outline=mat_out)

    # Water Dispenser berdiri terpisah rapi di sebelah Selatan Counter (Y=-2.66, jarak aman 20cm!)
    disp_piv = bpy.data.objects.new("Pantry_Dispenser_Pivot", None)
    disp_piv.location = (4.68, -2.66, 0.0)
    move_to_col(disp_piv, col_l2)
    add_box("Pantry_Dispenser", m_copier, col_l2, (0.0, 0.0, 0.49), size=(0.38, 0.38, 0.98), bevel=0.010, outline=OL_FURN, mat_outline=mat_out, parent=disp_piv)
    add_box("Pantry_DispRecess", m_dark_metal, col_l2, (-0.175, 0.0, 0.72), size=(0.05, 0.24, 0.24), parent=disp_piv)
    add_box("Pantry_DispDrip", m_dark_metal, col_l2, (-0.21, 0.0, 0.60), size=(0.07, 0.24, 0.025), bevel=0.004, parent=disp_piv)
    add_box("Pantry_TapHot", m_fire_red, col_l2, (-0.20, -0.055, 0.785), size=(0.032, 0.022, 0.038), parent=disp_piv)
    add_box("Pantry_TapCold", m_screen_blue, col_l2, (-0.20, 0.055, 0.785), size=(0.032, 0.022, 0.038), parent=disp_piv)
    add_cyl("Pantry_GalonCollar", m_copier, col_l2, (0.0, 0.0, 1.00), r=0.115, d=0.045, seg=18, parent=disp_piv)
    m_galon = make_stylized_mat("Mat_Kantor_Galon", "#38BDF8", tex_kind="plain_noise", hex_alt="#0284C7", glossy=True, gloss_strength=0.30)
    add_cyl("Pantry_GalonShoulder", m_galon, col_l2, (0.0, 0.0, 1.06), r=0.045, r2=0.135, d=0.085, seg=18, parent=disp_piv)
    add_cyl("Pantry_Galon", m_galon, col_l2, (0.0, 0.0, 1.28), r=0.135, d=0.36, seg=20, outline=OL_PROP, mat_outline=mat_out, parent=disp_piv)
    for gz in [1.20, 1.34]:
        add_torus(f"Pantry_GalonRib_{int(gz * 100)}", m_galon, col_l2, (0.0, 0.0, gz), maj=0.136, min_r=0.005, seg=20, parent=disp_piv)

    # Tabung pemadam api (APAR) di pojok Selatan-Timur kantor
    add_cyl("Kantor_FireExtBody", m_fire_red, col_l2, (4.80, -3.30, 0.24), r=0.068, d=0.46, seg=16, outline=OL_PROP, mat_outline=mat_out)
    add_sphere("Kantor_FireExtDome", m_fire_red, col_l2, (4.80, -3.30, 0.47), r=0.068, seg=14, rings=8)
    add_cyl("Kantor_FireExtValve", m_dark_metal, col_l2, (4.80, -3.30, 0.56), r=0.018, d=0.06, seg=10)
    add_curve_tube("Kantor_FireExtHose", [(4.80, -3.30, 0.56), (4.70, -3.26, 0.48), (4.72, -3.24, 0.22)], 0.011, m_dark_metal, col_l2)

    # Large Wall Clock (animatable untuk Time-lapse, kini tertambat braket ke header kaca!)
    add_cyl("Kantor_ClockDropRod", m_mullion, col_arch, (3.45, 4.86, 3.06), r=0.014, d=0.62, seg=10)
    clk_piv = bpy.data.objects.new("Kantor_WallClock_Pivot", None)
    clk_piv.location = (3.45, 4.82, 2.75)
    move_to_col(clk_piv, col_dyn)
    add_cyl("Kantor_ClockRing", m_dark_metal, col_dyn, (0.0, 0.0, 0.0), (math.pi * 0.5, 0.0, 0.0), r=0.26, d=0.05, seg=28, outline=OL_FURN, mat_outline=mat_out, parent=clk_piv)
    add_cyl("Kantor_ClockFace", m_paper, col_dyn, (0.0, -0.026, 0.0), (math.pi * 0.5, 0.0, 0.0), r=0.232, d=0.01, seg=28, parent=clk_piv)
    for ti in range(12):
        ta = ti * (math.pi / 6.0)
        tl = 0.036 if ti % 3 == 0 else 0.020
        add_box(f"Kantor_ClockTick_{ti}", m_dark_metal, col_dyn, (math.sin(ta) * 0.195, -0.033, math.cos(ta) * 0.195), (0.0, ta, 0.0), size=(0.010, 0.005, tl), parent=clk_piv)
    clk_h = bpy.data.objects.new("Kantor_ClockHour_Pivot", None)
    clk_h.location = (0.0, -0.038, 0.0)
    clk_h.rotation_euler = (0.0, math.radians(140.0 if is_night else 35.0), 0.0)
    clk_h.parent = clk_piv
    move_to_col(clk_h, col_dyn)
    add_box("Kantor_ClockHandH", m_dark_metal, col_dyn, (0.0, 0.0, 0.06), size=(0.018, 0.009, 0.12), parent=clk_h)
    clk_m = bpy.data.objects.new("Kantor_ClockMin_Pivot", None)
    clk_m.location = (0.0, -0.043, 0.0)
    clk_m.rotation_euler = (0.0, math.radians(240.0 if is_night else 15.0), 0.0)
    clk_m.parent = clk_piv
    move_to_col(clk_m, col_dyn)
    add_box("Kantor_ClockHandM", m_red_mark, col_dyn, (0.0, 0.0, 0.085), size=(0.011, 0.009, 0.17), parent=clk_m)
    add_sphere("Kantor_ClockCenterPin", m_chrome, col_dyn, (0.0, -0.047, 0.0), r=0.014, parent=clk_piv)

    # ================================================================
    # 4. L3_MICROCLUTTER — Kabel Bawah Meja, Terminal Listrik, Floor Cable Cover, Sticky Jatuh
    # ================================================================
    # Terminal listrik lantai bawah meja Bima + kabel tersambung rapi dari monitor & PC
    add_box("Bima_UnderPowerStrip", m_paper, col_l3, (-1.65, 1.80, 0.016), (0.0, 0.0, 0.22), size=(0.062, 0.28, 0.032), bevel=0.004)
    add_box("Bima_PowerStripSw", m_red_mark, col_l3, (-1.63, 1.70, 0.034), (0.0, 0.0, 0.22), size=(0.020, 0.024, 0.008))
    for k in range(5):
        kx = -1.92 + k * 0.13
        add_cable_catenary(f"Bima_UnderCable_{k}", (kx, 1.76, 0.72), (-1.65 + (k % 2) * 0.06, 1.80, 0.025), 0.20 + (k % 3) * 0.06, 0.0065, m_dark_metal, col_l3)
    # Kertas remas di sekitar tempat sampah
    for pi in range(5):
        add_sphere(f"Kantor_PaperBall_{pi}", m_paper, col_l3, (3.42 + rng.uniform(-0.28, 0.25), 3.68 + rng.uniform(-0.28, 0.25), 0.024), (pi, pi * 0.5, 0.0), scale=(0.030, 0.024, 0.020), seg=7, rings=5)
    # Floor cable protector bridge dengan garis kuning pengaman
    add_box("Kantor_CableCover", m_dark_metal, col_l3, (-0.82, 0.25, 0.011), size=(0.14, 2.35, 0.022), bevel=0.006)
    add_box("Kantor_CableStripe", m_safety_yel, col_l3, (-0.82, 0.25, 0.023), size=(0.042, 2.32, 0.003))
    # Sticky notes jatuh di lantai sekitar meja Bima (duduk tepat di Z=0.002)
    for si, (sx, sy) in enumerate([(-1.95, 1.05), (-1.22, 1.18), (-2.12, 1.40)]):
        add_box(f"Kantor_FallenSticky_{si}", sticky_mats[si % len(sticky_mats)], col_l3, (sx, sy, 0.002), (0.0, 0.0, rng.uniform(-0.8, 0.8)), size=(0.062, 0.062, 0.002))

    return dict(
        root_col=root_col,
        subcols=cols,
        sun=sun_obj,
        monitor_light=mon_light_obj,
        ceiling_lights=ceiling_lights,
        bima_chair=bima_chair,
        dina_chair=dina_chair,
        clock_hour=clk_h,
        clock_min=clk_m,
        anchors=dict(
            bima_seat=(-1.60, 0.92, 0.0),
            dina_spot=(-2.35, 0.65, 0.0),
            hendra_spot=(-0.65, 1.05, 0.0),
        ),
    )