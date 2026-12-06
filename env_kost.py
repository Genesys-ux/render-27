"""
Lokasi 1: Kamar Kost & Lorong Kost (Pagi) — "Senin 1%" (v3: Anti-Clipping & Proportional Outline)
Atmosfer: Cahaya pagi tajam menyilaukan (harsh morning sun), bayangan panjang,
          dinding cat krem agak mengelupas, lantai keramik putih, god rays hangat lembut.
Kompatibel penuh dengan env_common.py, hierarchy Col_Env_Kost, pivot animasi, dan anchors.
"""

import math
import random
import bpy
import bmesh
from env_common import (
    OUTLINE_HERO,
    OUTLINE_CTX,
    OUTLINE_MICRO,
    ensure_col,
    ensure_env_hierarchy,
    move_to_col,
    make_outline_mat,
    make_stylized_mat,
    make_emissive_mat,
    make_glass_mat,
    make_painterly_sky_world,
    build_sky_clouds_3d,
    add_box,
    add_cyl,
    add_cone,
    add_sphere,
    add_torus,
    add_curve_tube,
    add_cable_catenary,
    add_displaced_sheet,
    add_text_3d,
    add_god_ray_beam,
)


# ====================================================================
# PROPORTIONAL OUTLINE SCALES (Cegah garis terlalu tebal & spike)
# ====================================================================
OL_ARCH = min(OUTLINE_CTX, 0.0036)           # Kusen, pintu, pilar, parapet
OL_FURN = min(OUTLINE_HERO * 0.42, 0.0038)   # Dipan, kasur, meja lipat, rak sepatu, papan
OL_PROP = min(OUTLINE_CTX * 0.48, 0.0024)    # Selimut, bantal, kipas, ember, galon, jemuran, pot, sapu
OL_SMALL = min(OUTLINE_CTX * 0.30, 0.0015)   # Mug, cup mie, sepatu, buku, charger, gayung, ponsel


# ====================================================================
# LOCAL PROCEDURAL BMESH & PROP BUILDERS (Anti-Clipping & Clean Hull)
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
        # Matikan even_offset agar sudut tajam tidak meledak menjadi spike hitam
        mod.use_even_offset = False
        mod.thickness_clamp = 0.0

        # Khusus wadah berongga: outline hanya diterapkan pada cangkang luar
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
    r_bot=0.12,
    r_top=0.16,
    height=0.30,
    wall=0.008,
    rim_flare=0.008,
    seg=24,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Wadah berongga bebas tembus: dinding dalam dikecualikan dari inverted-hull outline."""
    bm = bmesh.new()
    safe_wall = max(wall, outline * 2.6 + 0.002)
    rim_h = min(0.020, height * 0.11)
    r_in_top = max(0.006, r_top - safe_wall)
    r_in_bot = max(0.006, r_bot - safe_wall)

    # Ring 0..3 = sisi luar & bibir atas (mendapat outline); Ring 4..5 = sisi dalam (tanpa outline)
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


def _add_puddle_mesh(name, mat, col, loc=(0.0, 0.0, 0.002), r=0.28, seg=30, seed=11):
    """Genangan air tunggal berbentuk organik (bebas z-fighting)."""
    bm = bmesh.new()
    rng = random.Random(seed)
    p1 = rng.uniform(0.0, 6.28)
    p2 = rng.uniform(0.0, 6.28)
    c_vert = bm.verts.new((0.0, 0.0, 0.0025))
    ring = []
    for i in range(seg):
        a = 2.0 * math.pi * i / seg
        rad = r * (1.0 + 0.20 * math.sin(2.0 * a + p1) + 0.12 * math.cos(3.0 * a + p2) + 0.06 * math.sin(5.0 * a))
        ring.append(bm.verts.new((math.cos(a) * rad, math.sin(a) * rad, 0.001)))
    for i in range(seg):
        ni = (i + 1) % seg
        bm.faces.new((c_vert, ring[i], ring[ni]))
    return _make_mesh_obj(name, bm, mat, col, loc, smooth=True, outline=0.0)


def _add_pillow_mesh(
    name,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    sx=0.35,
    sy=0.52,
    sz=0.14,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Bantal kain dengan lekukan tengah dan tepi jahitan halus."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=5, use_grid_fill=True)

    for v in bm.verts:
        u = v.co.x * 2.0
        w = v.co.y * 2.0
        t = v.co.z * 2.0
        puff = max(0.0, 1.0 - 0.55 * (u * u) - 0.55 * (w * w))
        pinch = 1.0 - 0.13 * abs(u * w)
        dent = -0.12 * math.exp(-((u * 1.8) ** 2 + (w * 1.8) ** 2)) if t > 0 else 0.0
        crease = 0.025 * math.sin(u * 4.5 + w * 3.0) * (1.0 - abs(u) * 0.4)
        v.co.x = u * (sx * 0.5) * pinch
        v.co.y = w * (sy * 0.5) * pinch
        v.co.z = t * (sz * 0.5) * (0.28 + 0.84 * math.sqrt(max(0.02, puff))) + (dent + crease) * sz

    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_outline, parent)


def _add_draped_blanket(
    name,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    len_x=1.16,
    wid_y=0.83,
    drape_y=0.25,
    thick=0.016,
    nx=24,
    ny=20,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Selimut kontinu dari sisi belakang (+Y) ke depan (-Y) lalu membelok mulus menjuntai ke bawah."""
    bm = bmesh.new()
    verts = []
    ny_top = int(ny * 0.62)
    ny_drop = ny - ny_top
    turn_r = 0.036

    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * len_x
            if j <= ny_top:
                # Bergerak mulus dari tepi belakang (+wid_y/2) ke tepi depan (-wid_y/2)
                v_top = j / ny_top
                y = wid_y * 0.5 - v_top * wid_y
                edge_fade = math.sin(v_top * math.pi)
                # Offset selalu positif agar tidak pernah menembus kasur
                wrinkle = (
                    0.010 * (0.5 + 0.5 * math.sin(u * 9.5 + v_top * 4.5))
                    + 0.007 * (0.5 + 0.5 * math.cos(u * 16.0 - v_top * 7.0))
                    + 0.012 * math.exp(-((u - 0.70) * 4.5) ** 2)
                ) * (0.35 + 0.65 * edge_fade)
                z = 0.007 + wrinkle
            else:
                v_dr = (j - ny_top) / ny_drop  # 0..1 turun melewati tepi depan kasur
                if v_dr <= 0.35:
                    ang = (v_dr / 0.35) * (math.pi * 0.5)
                    y = -wid_y * 0.5 - turn_r * math.sin(ang)
                    z = 0.007 - turn_r * (1.0 - math.cos(ang))
                else:
                    t_drop = (v_dr - 0.35) / 0.65
                    # Menjuntai sedikit mengembang di luar rangka besi (-0.43)
                    wave_y = 0.014 * math.sin(u * 8.5 + 0.6) * t_drop
                    y = -wid_y * 0.5 - turn_r - 0.014 * t_drop + wave_y
                    z = 0.007 - turn_r - (drape_y - turn_r) * t_drop
            row.append(bm.verts.new((x, y, z)))
        verts.append(row)

    for j in range(ny):
        for i in range(nx):
            bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))

    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=thick)
    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_outline, parent)


def _add_pleated_curtain(
    name,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    width=0.38,
    height=1.50,
    folds=5.0,
    depth=0.032,
    phase=0.0,
    nx=24,
    nz=14,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Gorden berlipat (pleated) vertikal dengan jarak aman dari kusen & ambang jendela."""
    bm = bmesh.new()
    verts = []
    for k in range(nz + 1):
        vz = k / nz
        z = -vz * height
        spread = 1.0 + 0.12 * vz
        row = []
        for i in range(nx + 1):
            u = i / nx
            y = (u - 0.5) * width * spread
            pleat = math.sin(u * folds * 2.0 * math.pi + phase) * depth * (0.65 + 0.35 * vz)
            breeze = -0.018 * math.sin(vz * math.pi) * (0.4 + 0.6 * u)
            x = pleat + breeze
            row.append(bm.verts.new((x, y, z)))
        verts.append(row)

    for k in range(nz):
        for i in range(nx):
            bm.faces.new((verts[k][i], verts[k][i + 1], verts[k + 1][i + 1], verts[k + 1][i]))

    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.008)
    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_outline, parent)


def _add_flared_broom_bristles(
    name,
    mat,
    col,
    loc=(0.0, 0.0, 0.0),
    rot=(0.0, 0.0, 0.0),
    top_w=0.14,
    bot_w=0.32,
    height=0.19,
    thick=0.044,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Kepala sapu ijuk berbentuk kipas melebar dengan ujung serabut bergerigi halus."""
    bm = bmesh.new()
    nx = 10
    nz = 4
    grid_f = []
    grid_b = []

    for k in range(nz + 1):
        vz = k / nz
        w_curr = bot_w * (1.0 - vz) + top_w * vz
        t_curr = thick * (0.58 + 0.42 * vz)
        row_f = []
        row_b = []
        for i in range(nx + 1):
            u = (i / nx) - 0.5
            y = u * w_curr
            jag = -0.009 * ((i % 2) * 2 - 1) * (1.0 - vz) if k == 0 else 0.0
            arch = 0.010 * (1.0 - 4.0 * u * u) * (1.0 - vz)
            z = vz * height + jag - arch
            row_f.append(bm.verts.new((t_curr * 0.5, y, z)))
            row_b.append(bm.verts.new((-t_curr * 0.5, y, z)))
        grid_f.append(row_f)
        grid_b.append(row_b)

    for k in range(nz):
        for i in range(nx):
            bm.faces.new((grid_f[k][i], grid_f[k][i + 1], grid_f[k + 1][i + 1], grid_f[k + 1][i]))
            bm.faces.new((grid_b[k][i + 1], grid_b[k][i], grid_b[k + 1][i], grid_b[k + 1][i + 1]))
        bm.faces.new((grid_b[k][0], grid_f[k][0], grid_f[k + 1][0], grid_b[k + 1][0]))
        bm.faces.new((grid_f[k][nx], grid_b[k][nx], grid_b[k + 1][nx], grid_f[k + 1][nx]))

    for i in range(nx):
        bm.faces.new((grid_b[0][i], grid_b[0][i + 1], grid_f[0][i + 1], grid_f[0][i]))
        bm.faces.new((grid_f[nz][i], grid_f[nz][i + 1], grid_b[nz][i + 1], grid_b[nz][i]))

    return _make_mesh_obj(name, bm, mat, col, loc, rot, False, outline, mat_outline, parent)


def _add_sneaker(
    pfx,
    col,
    parent,
    loc,
    rot_z,
    mat_upper,
    mat_sole,
    mat_lining,
    mat_lace,
    mat_out,
    outline,
    scale=0.84,
):
    """Sepatu sneaker proporsional dengan outline tipis agar duduk rapi di rak pipa."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    piv.scale = (scale, scale, scale)
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent

    add_box(pfx + "_Sole", mat_sole, col, (0.0, 0.0, 0.011), size=(0.240, 0.086, 0.022), bevel=0.008, outline=outline, mat_outline=mat_out, parent=piv)
    add_sphere(pfx + "_ToeCap", mat_sole, col, (0.092, 0.0, 0.023), scale=(0.042, 0.040, 0.019), seg=12, rings=8, parent=piv)
    add_sphere(pfx + "_Vamp", mat_upper, col, (0.040, 0.0, 0.036), (0.0, 0.18, 0.0), scale=(0.080, 0.039, 0.027), seg=12, rings=8, outline=outline, mat_outline=mat_out, parent=piv)
    add_box(pfx + "_Heel", mat_upper, col, (-0.055, 0.0, 0.048), size=(0.114, 0.076, 0.056), bevel=0.015, outline=outline, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_Opening", mat_lining, col, (-0.052, 0.0, 0.074), (0.0, -0.14, 0.0), r=0.028, d=0.016, seg=12, parent=piv)
    add_box(pfx + "_Tongue", mat_upper, col, (0.002, 0.0, 0.067), (0.0, -0.44, 0.0), size=(0.040, 0.044, 0.013), bevel=0.004, parent=piv)
    for li, (lx, lz) in enumerate([(0.048, 0.053), (0.028, 0.060), (0.008, 0.066)]):
        add_box(pfx + f"_Lace_{li}", mat_lace, col, (lx, 0.0, lz), (0.0, 0.25, 0.0), size=(0.007, 0.046, 0.004), parent=piv)
    return piv


def _add_flipflop(pfx, col, parent, loc, rot_z, mat_base, mat_top, mat_strap, mat_out, outline):
    """Sandal jepit berkontur dengan sol 2 lapis dan tali Y-strap."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)
    if parent is not None:
        piv.parent = parent

    add_cyl(pfx + "_ForeSole", mat_base, col, (0.0, 0.045, 0.007), r=0.045, d=0.014, seg=14, outline=outline, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_HeelSole", mat_base, col, (0.0, -0.065, 0.007), r=0.035, d=0.014, seg=14, outline=outline, mat_outline=mat_out, parent=piv)
    add_box(pfx + "_MidSole", mat_base, col, (0.0, -0.010, 0.007), size=(0.072, 0.115, 0.014), bevel=0.005, parent=piv)
    add_box(pfx + "_TopInsole", mat_top, col, (0.0, -0.005, 0.015), size=(0.066, 0.180, 0.004), bevel=0.002, parent=piv)
    add_curve_tube(pfx + "_StrapL", [(0.0, 0.060, 0.016), (0.0, 0.046, 0.040), (-0.022, 0.014, 0.038), (-0.034, -0.012, 0.015)], 0.005, mat_strap, col, parent=piv)
    add_curve_tube(pfx + "_StrapR", [(0.0, 0.060, 0.016), (0.0, 0.046, 0.040), (0.022, 0.014, 0.038), (0.034, -0.012, 0.015)], 0.005, mat_strap, col, parent=piv)
    return piv


def _add_hanging_tshirt(pfx, col, parent, mat_cloth, mat_wire, mat_pin, mat_out, outline):
    """Kaos gantung pada gantungan kawat dengan kait tepat mengunci tali jemuran."""
    add_curve_tube(pfx + "_Hook", [(0.0, 0.0, 0.006), (0.0, 0.015, 0.014), (0.0, 0.016, -0.014), (0.0, 0.0, -0.046)], 0.003, mat_wire, col, parent=parent)
    add_cyl(pfx + "_HangerL", mat_wire, col, (0.0, -0.092, -0.072), (0.28, 0.0, 0.0), r=0.003, d=0.19, seg=6, parent=parent)
    add_cyl(pfx + "_HangerR", mat_wire, col, (0.0, 0.092, -0.072), (-0.28, 0.0, 0.0), r=0.003, d=0.19, seg=6, parent=parent)
    add_box(pfx + "_Pin", mat_pin, col, (0.0, 0.016, 0.012), size=(0.013, 0.013, 0.040), bevel=0.002, parent=parent)
    add_displaced_sheet(pfx + "_Torso", mat_cloth, col, (0.0, 0.0, -0.265), (0.0, math.pi * 0.5, 0.0), size=(0.39, 0.33, 0.024), nx=10, ny=10, wave_amp=0.012, wave_freq=4.5, outline=outline, mat_outline=mat_out, parent=parent)
    add_box(pfx + "_SleeveL", mat_cloth, col, (0.0, -0.205, -0.145), (0.48, 0.0, 0.0), size=(0.030, 0.135, 0.125), bevel=0.008, outline=outline * 0.85, mat_outline=mat_out, parent=parent)
    add_box(pfx + "_SleeveR", mat_cloth, col, (0.0, 0.205, -0.145), (-0.48, 0.0, 0.0), size=(0.030, 0.135, 0.125), bevel=0.008, outline=outline * 0.85, mat_outline=mat_out, parent=parent)
    add_torus(pfx + "_Collar", mat_cloth, col, (0.0, 0.0, -0.074), (0.0, 0.0, 0.0), maj=0.050, min_r=0.009, seg=14, parent=parent)


def _add_hanging_towel(pfx, col, parent, mat_cloth, mat_stripe, mat_pin, mat_out, outline):
    """Handuk dilipat menggantung rapi melewati tali dengan garis border & 2 jepit."""
    add_cyl(pfx + "_FoldTop", mat_cloth, col, (0.0, 0.0, 0.0), (math.pi * 0.5, 0.0, 0.0), r=0.017, d=0.39, seg=12, parent=parent)
    add_displaced_sheet(pfx + "_Front", mat_cloth, col, (0.016, 0.0, -0.205), (0.0, math.pi * 0.5, 0.0), size=(0.39, 0.39, 0.012), nx=10, ny=10, wave_amp=0.010, wave_freq=4.0, outline=outline, mat_outline=mat_out, parent=parent)
    add_displaced_sheet(pfx + "_Back", mat_cloth, col, (-0.016, 0.0, -0.185), (0.0, math.pi * 0.5, 0.0), size=(0.35, 0.39, 0.012), nx=8, ny=8, wave_amp=0.009, wave_freq=3.8, phase=1.1, outline=outline * 0.8, mat_outline=mat_out, parent=parent)
    add_box(pfx + "_Stripe", mat_stripe, col, (0.025, 0.0, -0.345), size=(0.007, 0.385, 0.026), parent=parent)
    for py in [-0.14, 0.14]:
        add_box(pfx + f"_Pin_{py:+.2f}", mat_pin, col, (0.0, py, 0.020), size=(0.015, 0.013, 0.042), bevel=0.002, parent=parent)


def _add_hanging_pants(pfx, col, parent, mat_cloth, mat_pin, mat_out, outline):
    """Celana dijepit dari pinggang dengan dua pipa kaki terpisah."""
    add_box(pfx + "_Waist", mat_cloth, col, (0.0, 0.0, -0.055), size=(0.034, 0.31, 0.095), bevel=0.008, outline=outline, mat_outline=mat_out, parent=parent)
    add_box(pfx + "_LegL", mat_cloth, col, (0.004, -0.086, -0.250), (0.05, 0.0, 0.0), size=(0.036, 0.130, 0.33), bevel=0.010, outline=outline, mat_outline=mat_out, parent=parent)
    add_box(pfx + "_LegR", mat_cloth, col, (-0.004, 0.086, -0.250), (-0.04, 0.0, 0.0), size=(0.036, 0.130, 0.33), bevel=0.010, outline=outline, mat_outline=mat_out, parent=parent)
    for py in [-0.12, 0.12]:
        add_box(pfx + f"_Pin_{py:+.2f}", mat_pin, col, (0.0, py, 0.016), size=(0.015, 0.013, 0.042), bevel=0.002, parent=parent)


def _add_tropical_potted_plant(pfx, loc, col, mat_pot, mat_soil, mat_leaf1, mat_leaf2, mat_out, outline, seed=7):
    """Pot tanah liat berongga bersih + gundukan tanah + daun tropis melengkung."""
    rng = random.Random(seed)
    piv = bpy.data.objects.new(pfx + "Plant_Pivot", None)
    piv.location = loc
    move_to_col(piv, col)

    _add_hollow_vessel(
        pfx + "Pot",
        mat_pot,
        col,
        (0.0, 0.0, 0.0),
        r_bot=0.105,
        r_top=0.148,
        height=0.25,
        wall=0.014,
        rim_flare=0.014,
        seg=20,
        outline=outline,
        mat_outline=mat_out,
        parent=piv,
    )
    add_sphere(pfx + "Soil", mat_soil, col, (0.0, 0.0, 0.215), scale=(0.128, 0.128, 0.028), seg=14, rings=8, parent=piv)

    for li in range(9):
        ang = li * (2.0 * math.pi / 9.0) + rng.uniform(-0.20, 0.20)
        h_stem = rng.uniform(0.24, 0.42)
        spread = rng.uniform(0.13, 0.23)
        sx = math.cos(ang) * spread
        sy = math.sin(ang) * spread
        lmat = mat_leaf1 if li % 2 == 0 else mat_leaf2
        add_curve_tube(
            pfx + f"Stem_{li}",
            [(0.0, 0.0, 0.21), (sx * 0.45, sy * 0.45, 0.21 + h_stem * 0.68), (sx, sy, 0.21 + h_stem)],
            0.006,
            mat_leaf1,
            col,
            parent=piv,
        )
        bm = bmesh.new()
        nx_l, ny_l = 4, 6
        l_len = rng.uniform(0.15, 0.21)
        l_wid = rng.uniform(0.075, 0.110)
        grid = []
        for j in range(ny_l + 1):
            v = j / ny_l
            w_env = math.sin(v * math.pi) ** 0.72
            droop = -0.050 * (v ** 1.8)
            row = []
            for i in range(nx_l + 1):
                u = (i / nx_l) - 0.5
                cup = 0.012 * abs(u) * w_env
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
            loc=(sx, sy, 0.21 + h_stem),
            rot=(rng.uniform(-0.16, 0.16), rng.uniform(0.15, 0.40), ang),
            smooth=True,
            outline=outline * 0.65,
            mat_outline=mat_out,
            parent=piv,
        )
    return piv


def _add_wall_outlet(pfx, col, loc, rot_z, mat_body, mat_slot, mat_out, has_switch=False):
    """Stopkontak / saklar dinding khas rumah & kost Indonesia."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    piv.rotation_euler = (0.0, 0.0, rot_z)
    move_to_col(piv, col)
    w = 0.155 if has_switch else 0.082
    add_box(pfx + "_Plate", mat_body, col, (0.0, 0.0, 0.0), size=(0.016, w, 0.082), bevel=0.003, outline=OL_SMALL * 0.7, mat_outline=mat_out, parent=piv)
    sx = -0.034 if has_switch else 0.0
    add_cyl(pfx + "_SocketWell", mat_slot, col, (0.008, sx, 0.0), (0.0, math.pi * 0.5, 0.0), r=0.022, d=0.008, seg=14, parent=piv)
    add_cyl(pfx + "_HoleA", mat_slot, col, (0.012, sx - 0.009, 0.0), (0.0, math.pi * 0.5, 0.0), r=0.0035, d=0.006, seg=8, parent=piv)
    add_cyl(pfx + "_HoleB", mat_slot, col, (0.012, sx + 0.009, 0.0), (0.0, math.pi * 0.5, 0.0), r=0.0035, d=0.006, seg=8, parent=piv)
    if has_switch:
        add_box(pfx + "_Rocker", mat_body, col, (0.012, 0.036, 0.0), (0.0, 0.16, 0.0), size=(0.012, 0.032, 0.044), bevel=0.002, parent=piv)
    return piv


# ====================================================================
# MAIN ENVIRONMENT BUILDER
# ====================================================================

def build_env_kost(scene=None):
    scene = scene or bpy.context.scene
    root_col, cols = ensure_env_hierarchy("Col_Env_Kost", scene=scene)
    col_arch = cols["Arch_Shell"]
    col_l1 = cols["L1_Hero"]
    col_l2 = cols["L2_Storytelling"]
    col_l3 = cols["L3_MicroClutter"]
    col_dyn = cols["Dynamic_Animated"]
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)

    mat_out = make_outline_mat("Mat_Env_Outline_Ink", "#121318")

    # Painterly Morning Sky + Sun
    make_painterly_sky_world(
        scene,
        zenith_hex="#7EB8E6",
        horizon_hex="#FFF1C9",
        nadir_hex="#D9C7A6",
        sun_hex="#FFF8D6",
        sun_dir=(0.82, 0.28, 0.42),
        strength=1.15,
        clouds=True,
        cloud_hex="#FFFDF5",
        cloud_shadow_hex="#C9D3E6",
        cloud_scale=2.0,
        cloud_coverage=0.44,
    )

    # Lighting: Harsh Morning Sun from East (+X) at low angle
    sun_ld = bpy.data.lights.new("Kost_Morning_Sun", type="SUN")
    sun_ld.energy = 5.4
    sun_ld.color = (1.0, 0.93, 0.78)
    sun_ld.angle = math.radians(1.1)
    sun_obj = bpy.data.objects.new("Kost_Morning_Sun", sun_ld)
    sun_obj.rotation_euler = (math.radians(66.0), math.radians(18.0), math.radians(-105.0))
    move_to_col(sun_obj, col_rig)

    fill_ld = bpy.data.lights.new("Kost_Sky_Fill", type="AREA")
    fill_ld.energy = 55.0
    fill_ld.color = (0.76, 0.86, 1.0)
    fill_ld.size = 4.2
    fill_obj = bpy.data.objects.new("Kost_Sky_Fill", fill_ld)
    fill_obj.location = (-2.4, -0.5, 2.55)
    fill_obj.rotation_euler = (math.radians(8.0), 0.0, 0.0)
    move_to_col(fill_obj, col_rig)

    room_fill_ld = bpy.data.lights.new("Kost_Room_Bounce", type="AREA")
    room_fill_ld.energy = 42.0
    room_fill_ld.color = (1.0, 0.94, 0.82)
    room_fill_ld.size = 2.4
    room_fill_obj = bpy.data.objects.new("Kost_Room_Bounce", room_fill_ld)
    room_fill_obj.location = (0.15, -0.25, 2.60)
    move_to_col(room_fill_obj, col_rig)

    # Materials
    m_wall_cream = make_stylized_mat("Mat_Kost_WallCream", "#EFE5CE", tex_kind="plaster_peel", hex_alt="#C8B99B", tex_scale=3.8, tex_mix=0.26, shadow_cut=0.35)
    m_wall_peel = make_stylized_mat("Mat_Kost_WallPeel", "#8E8778", tex_kind="plaster_peel", hex_alt="#6B655B", tex_scale=6.0, tex_mix=0.38)
    m_wall_damp = make_stylized_mat("Mat_Kost_WallDamp", "#B5A88F", tex_kind="plaster_peel", hex_alt="#8F826C", tex_scale=5.0, tex_mix=0.40)
    m_wall_trim = make_stylized_mat("Mat_Kost_Baseboard", "#B8A98E", tex_kind="plain_noise", hex_alt="#96876E")
    m_tile_floor = make_stylized_mat("Mat_Kost_TileFloor", "#F4F2EC", tex_kind="ceramic_tile", hex_alt="#D5D2CA", tex_scale=5.6, tex_mix=0.38, glossy=True, gloss_strength=0.14)
    m_wood_door = make_stylized_mat("Mat_Kost_WoodDoor", "#7A4C2B", tex_kind="wood", hex_alt="#4D2B14", tex_scale=4.5, tex_mix=0.34)
    m_wood_desk = make_stylized_mat("Mat_Kost_WoodDesk", "#B57B48", tex_kind="wood", hex_alt="#865328", tex_scale=5.0, tex_mix=0.32)
    m_wood_light = make_stylized_mat("Mat_Kost_WoodLight", "#D2A679", tex_kind="wood", hex_alt="#A87C4F", tex_scale=5.5, tex_mix=0.28)
    m_iron_dark = make_stylized_mat("Mat_Kost_IronDark", "#2A2F3A", tex_kind="metal_brushed", hex_alt="#1A1D24", glossy=True, gloss_strength=0.22)
    m_rubber_blk = make_stylized_mat("Mat_Kost_RubberBlk", "#1E2229", tex_kind="plain_noise", hex_alt="#111318")
    m_mattress = make_stylized_mat("Mat_Kost_Mattress", "#D8E0E8", tex_kind="fabric_crumpled", hex_alt="#AEB8C4")
    m_sheet_trim = make_stylized_mat("Mat_Kost_SheetTrim", "#B7C6D6", tex_kind="fabric_crumpled", hex_alt="#8E9FB3")
    m_blanket = make_stylized_mat("Mat_Kost_Blanket", "#537294", tex_kind="fabric_crumpled", hex_alt="#364C66", tex_scale=4.0, tex_mix=0.34)
    m_pillow = make_stylized_mat("Mat_Kost_Pillow", "#E6ECF2", tex_kind="fabric_crumpled", hex_alt="#BCC8D6")
    m_bolster = make_stylized_mat("Mat_Kost_Bolster", "#D9E4EC", tex_kind="fabric_crumpled", hex_alt="#9EB4C7")
    m_plastic_grey = make_stylized_mat("Mat_Kost_PlasticGrey", "#AEB6C2", tex_kind="plain_noise", hex_alt="#828B99", glossy=True, gloss_strength=0.16)
    m_plastic_white = make_stylized_mat("Mat_Kost_PlasticWhite", "#ECEFF3", tex_kind="plain_noise", hex_alt="#CFD6DF", glossy=True, gloss_strength=0.18)
    m_cork = make_stylized_mat("Mat_Kost_Cork", "#C99B62", tex_kind="plain_noise", hex_alt="#A37742", tex_scale=9.0)
    m_paper = make_stylized_mat("Mat_Kost_Paper", "#F7F4EA", tex_kind="paper_grid", hex_alt="#DCD7C9", tex_scale=6.0)
    m_tape = make_stylized_mat("Mat_Kost_MaskingTape", "#EAE0B8", tex_kind="plain_noise", hex_alt="#D5C896")
    m_roof_tile = make_stylized_mat("Mat_Kost_RoofTile", "#B84E32", tex_kind="ceramic_tile", hex_alt="#863420", tex_scale=4.5, tex_mix=0.36)
    m_curtain = make_stylized_mat("Mat_Kost_Curtain", "#8FAAC2", tex_kind="fabric_crumpled", hex_alt="#637E96", tex_scale=4.2, tex_mix=0.34)
    m_glass = make_glass_mat("Mat_Kost_WindowGlass", "#E6F6FC", alpha=0.18)
    m_chrome = make_stylized_mat("Mat_Kost_Chrome", "#CBD5E1", tex_kind="metal_brushed", glossy=True, gloss_strength=0.35)
    m_brass = make_stylized_mat("Mat_Kost_Brass", "#C49A45", tex_kind="metal_brushed", glossy=True, gloss_strength=0.30)
    m_red_alert = make_emissive_mat("Mat_Kost_RedAlert", "#DC2626", strength=2.6)
    m_lamp_warm = make_emissive_mat("Mat_Kost_LampWarm", "#FFF4CC", strength=2.2)
    m_lcd_green = make_emissive_mat("Mat_Kost_LcdGreen", "#86EFAC", strength=1.1)
    m_text_white = make_emissive_mat("Mat_Kost_TextCream", "#FFFBEB", strength=1.15)
    m_water_puddle = make_stylized_mat("Mat_Kost_Puddle", "#6088A8", tex_kind="plain_noise", wet_puddle=True, wet_strength=0.68)
    m_cable = make_stylized_mat("Mat_Kost_CableWhite", "#E2E8F0", tex_kind="plain_noise")
    m_soil = make_stylized_mat("Mat_Kost_Soil", "#4A3728", tex_kind="plaster_peel", hex_alt="#2E2016")

    # ================================================================
    # 1. ARCH_SHELL — Kamar 3x3m + Lorong Kost Memanjang + Atap Luar
    # ================================================================
    add_box("Kost_Floor", m_tile_floor, col_arch, (-0.9, 0.6, -0.04), size=(4.95, 11.2, 0.08))
    add_box("Kost_CourtyardGround", make_stylized_mat("Mat_Kost_Courtyard", "#9E9B91", tex_kind="concrete_office"), col_arch, (-7.8, 0.5, -0.10), size=(8.5, 16.0, 0.16))
    for ri, ry in enumerate([-3.2, 0.8, 4.6]):
        add_box(f"Neighbor_House_{ri}", m_wall_cream, col_arch, (-7.2, ry, 1.35), size=(2.6, 3.2, 2.7))
        add_box(f"Neighbor_Roof_{ri}", m_roof_tile, col_arch, (-7.2, ry, 2.95), (0.0, 0.24, 0.0), size=(3.1, 3.4, 0.18), bevel=0.02, outline=OL_ARCH, mat_outline=mat_out)
        add_box(f"Neighbor_Ridge_{ri}", m_roof_tile, col_arch, (-8.55, ry, 3.35), size=(0.24, 3.44, 0.16), bevel=0.02)
        add_box(f"Neighbor_Win_{ri}", m_wood_door, col_arch, (-5.88, ry, 1.65), size=(0.08, 0.90, 1.05), bevel=0.01)

    # Utility pole + insulator arms + cables outside corridor
    add_cyl("Kost_UtilityPole", m_iron_dark, col_arch, (-4.9, 2.4, 2.6), r=0.09, d=5.4, seg=12, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_PoleArm", m_iron_dark, col_arch, (-4.9, 2.4, 4.3), size=(1.1, 0.08, 0.08))
    for wi, wy in enumerate([-0.35, 0.0, 0.35]):
        add_cyl(f"Kost_Insulator_{wi}", m_plastic_white, col_arch, (-4.9 + wy, 2.4, 4.38), r=0.032, d=0.09, seg=10)
        add_cable_catenary(f"Kost_ExtWire_{wi}", (-4.9 + wy, -4.5, 4.38), (-4.9 + wy, 6.2, 4.38), 0.32, 0.012, m_iron_dark, col_arch)
    build_sky_clouds_3d("Kost_", col_arch, [(-10.0, 8.5, 6.8, 1.8, 1.2, 1.0), (-5.5, 12.0, 7.6, 2.2, 1.4, 1.2), (7.5, 5.5, 6.2, 1.9, 1.2, 1.1)])

    # Rich Indonesian Neighborhood & Distant Skyline (Barat lorong + Timur luar jendela kamar)
    m_ng_bark = make_stylized_mat("Mat_Kost_BgBark", "#5C4033", tex_kind="wood_plank", hex_alt="#3E2723")
    m_ng_leaf_a = make_stylized_mat("Mat_Kost_BgLeafA", "#2E6F40", tex_kind="foliage", hex_alt="#1E4D2B")
    m_ng_leaf_b = make_stylized_mat("Mat_Kost_BgLeafB", "#4D9A5A", tex_kind="foliage", hex_alt="#2E6F40")
    m_ng_tank = make_stylized_mat("Mat_Kost_TorenOrange", "#E06D1F", tex_kind="plastic_sheen", glossy=True, gloss_strength=0.25)
    m_ng_skyhaze = make_stylized_mat("Mat_Kost_DistantHaze", "#9AAAB8", tex_kind="concrete_office", hex_alt="#7F92A4")
    m_ng_wall_b = make_stylized_mat("Mat_Kost_BgWallPeach", "#E8D5C4", tex_kind="plaster_peel", hex_alt="#D5BCAA")
    m_ng_wall_c = make_stylized_mat("Mat_Kost_BgWallSage", "#CFDCD1", tex_kind="plaster_peel", hex_alt="#B8C7BA")

    # Baris kedua rumah/ruko bertingkat, balkon, toren oranye & antena di seberang halaman barat (X=-10.8..-14.5)
    for bi, (bx, by, bh, bmat) in enumerate([
        (-11.2, -5.6, 4.4, m_ng_wall_b), (-11.6, -1.2, 5.0, m_wall_cream),
        (-11.0, 3.2, 4.6, m_ng_wall_c), (-11.8, 7.8, 5.2, m_ng_wall_b),
    ]):
        add_box(f"Neighbor2_House_{bi}", bmat, col_arch, (bx, by, bh * 0.5), size=(3.4, 3.8, bh), outline=OL_ARCH * 0.8, mat_outline=mat_out)
        add_box(f"Neighbor2_Roof_{bi}", m_roof_tile, col_arch, (bx, by, bh + 0.35), (0.0, 0.22, 0.0), size=(3.9, 4.1, 0.22), bevel=0.02, outline=OL_ARCH * 0.8, mat_outline=mat_out)
        add_box(f"Neighbor2_Balcony_{bi}", m_wall_trim, col_arch, (bx + 1.85, by, 2.35), size=(0.55, 2.4, 0.14))
        for ri_z in [2.65, 2.95]:
            add_box(f"Neighbor2_Rail_{bi}_{ri_z:.2f}", m_iron_dark, col_arch, (bx + 2.08, by, ri_z), size=(0.04, 2.3, 0.04))
        add_cyl(f"Neighbor2_Toren_{bi}", m_ng_tank, col_arch, (bx + 0.8, by + 1.1, bh + 0.72), r=0.42, d=0.85, seg=12, outline=OL_ARCH * 0.7, mat_outline=mat_out)
        add_cyl(f"Neighbor2_Antenna_{bi}", m_iron_dark, col_arch, (bx - 0.5, by - 0.9, bh + 1.15), r=0.025, d=1.6, seg=6)
        add_box(f"Neighbor2_AC_{bi}", m_plastic_white, col_arch, (bx + 1.78, by - 0.8, 2.9), size=(0.24, 0.58, 0.40))

    # Pepohonan tropis rindang sepanjang halaman barat & utara
    for ti, (tx, ty, ts) in enumerate([
        (-5.6, -5.2, 1.05), (-6.2, -1.3, 0.95), (-6.0, 2.8, 1.15), (-5.8, 6.8, 1.10),
        (-9.0, -3.4, 1.25), (-9.2, 5.2, 1.20), (-2.2, 8.2, 1.18), (1.8, 8.4, 1.08),
    ]):
        add_cyl(f"Kost_TreeTrunk_{ti}", m_ng_bark, col_arch, (tx, ty, 1.25 * ts), r=0.14 * ts, d=2.5 * ts, seg=8)
        for ci, (dx, dy, dz, cr, cmat) in enumerate([
            (0.0, 0.0, 2.75, 0.95, m_ng_leaf_a), (-0.45, 0.35, 2.55, 0.72, m_ng_leaf_b), (0.48, -0.30, 2.90, 0.76, m_ng_leaf_a),
        ]):
            add_sphere(f"Kost_TreeLeaf_{ti}_{ci}", cmat, col_arch, (tx + dx * ts, ty + dy * ts, dz * ts), r=cr * ts, seg=10, rings=7)

    # Siluet gedung apartemen/kantor jauh berkabut pagi (X=-18..-22)
    for di, (dx, dy, dh, dw) in enumerate([
        (-18.5, -6.5, 11.5, 3.6), (-19.5, -1.5, 14.2, 4.0), (-18.0, 3.5, 10.8, 3.4),
        (-20.2, 8.2, 15.8, 4.4), (-14.5, 11.2, 12.6, 3.8), (-6.5, 13.5, 11.2, 4.2),
    ]):
        add_box(f"Kost_DistantTower_{di}", m_ng_skyhaze, col_arch, (dx, dy, dh * 0.5), size=(dw, dw * 0.95, dh))

    # Lingkungan seberang jendela timur kamar Bima (X=+4.8..+12.0, terlihat dari jendela kamar)
    for ei, (ex, ey, eh) in enumerate([(5.6, -1.6, 3.2), (6.0, 2.2, 3.6), (10.2, 0.4, 7.2)]):
        add_box(f"East_House_{ei}", m_ng_wall_b if ei != 2 else m_ng_skyhaze, col_arch, (ex, ey, eh * 0.5), size=(2.6, 3.0, eh), outline=OL_ARCH * 0.7, mat_outline=mat_out)
        if ei < 2:
            add_box(f"East_Roof_{ei}", m_roof_tile, col_arch, (ex, ey, eh + 0.25), (0.0, -0.22, 0.0), size=(3.0, 3.2, 0.18))
    add_cyl("East_Tree_Trunk", m_ng_bark, col_arch, (4.4, 0.6, 1.3), r=0.13, d=2.6, seg=8)
    add_sphere("East_Tree_Crown", m_ng_leaf_b, col_arch, (4.4, 0.6, 2.85), r=0.98, seg=10, rings=7)
    add_cyl("East_Toren", m_ng_tank, col_arch, (5.2, -1.1, 3.85), r=0.38, d=0.75, seg=10)

    # Bedroom Walls & Plin / Baseboards
    add_box("Kost_NorthWall", m_wall_cream, col_arch, (0.0, 1.54, 1.425), size=(3.16, 0.12, 2.85), outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_NorthBaseboard", m_wall_trim, col_arch, (0.0, 1.475, 0.055), size=(3.0, 0.022, 0.11), bevel=0.004)
    add_box("Kost_SouthWall", m_wall_cream, col_arch, (0.0, -1.54, 1.425), size=(3.16, 0.12, 2.85))
    add_box("Kost_SouthBaseboard", m_wall_trim, col_arch, (0.0, -1.475, 0.055), size=(3.0, 0.022, 0.11), bevel=0.004)
    add_box("Kost_EastBaseboard", m_wall_trim, col_arch, (1.475, 0.0, 0.055), size=(0.022, 3.0, 0.11), bevel=0.004)
    add_box("Kost_RoomCeiling", m_wall_cream, col_arch, (-0.9, 0.6, 2.91), size=(4.95, 11.2, 0.12))
    add_box("Kost_CrownN", m_wall_trim, col_arch, (0.0, 1.46, 2.82), size=(3.0, 0.05, 0.06))
    add_box("Kost_CrownE", m_wall_trim, col_arch, (1.46, 0.0, 2.82), size=(0.05, 3.0, 0.06))

    # East Wall (X=+1.5) around Window [Y in -0.45..+0.75, Z in 0.92..2.22]
    add_box("Kost_EastWall_Low", m_wall_cream, col_arch, (1.54, 0.0, 0.46), size=(0.12, 3.16, 0.92))
    add_box("Kost_EastWall_Top", m_wall_cream, col_arch, (1.54, 0.0, 2.535), size=(0.12, 3.16, 0.63))
    add_box("Kost_EastWall_South", m_wall_cream, col_arch, (1.54, -1.015, 1.57), size=(0.12, 1.13, 1.30))
    add_box("Kost_EastWall_North", m_wall_cream, col_arch, (1.54, 1.165, 1.57), size=(0.12, 0.83, 1.30))

    # Window Frame + Sill (tepi dalam X=1.40, bersih dari gorden di X=1.335!)
    add_box("Kost_WinFrame_B", m_wood_door, col_arch, (1.49, 0.15, 0.915), size=(0.18, 1.30, 0.052), bevel=0.007, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_WinFrame_T", m_wood_door, col_arch, (1.50, 0.15, 2.22), size=(0.16, 1.26, 0.058), bevel=0.007, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_WinFrame_L", m_wood_door, col_arch, (1.50, -0.45, 1.57), size=(0.16, 0.058, 1.30), bevel=0.007)
    add_box("Kost_WinFrame_R", m_wood_door, col_arch, (1.50, 0.75, 1.57), size=(0.16, 0.058, 1.30), bevel=0.007)
    add_box("Kost_WinMullion", m_wood_door, col_arch, (1.50, 0.15, 1.57), size=(0.075, 0.044, 1.26))
    add_box("Kost_WinSash_T", m_wood_desk, col_arch, (1.50, 0.45, 2.16), size=(0.044, 0.56, 0.038))
    add_box("Kost_WinSash_B", m_wood_desk, col_arch, (1.50, 0.45, 0.98), size=(0.044, 0.56, 0.038))
    add_box("Kost_WinSash_M", m_wood_desk, col_arch, (1.50, 0.45, 1.57), size=(0.038, 0.56, 0.024))
    add_box("Kost_WinLatch", m_brass, col_arch, (1.468, 0.19, 1.52), size=(0.020, 0.016, 0.062), bevel=0.003)
    for lz in [1.06, 1.20, 1.34, 1.48, 1.62, 1.76, 1.90, 2.04]:
        add_box(f"Kost_WinLouver_{int(lz * 100)}", m_wood_door, col_arch, (1.52, -0.15, lz), (0.0, 0.36, 0.0), size=(0.092, 0.54, 0.014), bevel=0.003)
    add_box("Kost_WinGlass", m_glass, col_arch, (1.51, 0.45, 1.57), size=(0.014, 0.54, 1.16))

    # Curtain Rod (X=1.335 agar gorden bergelombang 100% di depan ambang jendela X=1.40)
    add_cyl("Kost_CurtainRod", m_chrome, col_arch, (1.335, 0.15, 2.30), (math.pi * 0.5, 0.0, 0.0), r=0.012, d=1.52, seg=12)
    for by in [-0.56, 0.86]:
        add_box(f"Kost_CurtainBracket_{by:+.2f}", m_iron_dark, col_arch, (1.41, by, 2.30), size=(0.15, 0.022, 0.036), bevel=0.003)
    for fy in [-0.62, 0.92]:
        add_sphere(f"Kost_CurtainFinial_{fy:+.2f}", m_chrome, col_arch, (1.335, fy, 2.30), r=0.022, seg=12)
    for ry in [-0.50, -0.42, -0.34, -0.26, -0.18, 0.48, 0.56, 0.64, 0.72, 0.80]:
        add_torus(f"Kost_CurtainRing_{int((ry + 1.0) * 100)}", m_iron_dark, col_arch, (1.335, ry, 2.30), (0.0, math.pi * 0.5, 0.0), maj=0.020, min_r=0.0035, seg=10)

    _add_pleated_curtain("Kost_Curtain_L", m_curtain, col_arch, (1.335, -0.35, 2.28), width=0.38, height=1.50, folds=5.0, depth=0.028, phase=0.2, outline=OL_PROP, mat_outline=mat_out)
    _add_pleated_curtain("Kost_Curtain_R", m_curtain, col_arch, (1.335, 0.65, 2.28), width=0.36, height=1.50, folds=5.0, depth=0.030, phase=1.6, outline=OL_PROP, mat_outline=mat_out)

    # Soft Morning God Ray Shafts
    add_god_ray_beam("Kost_SunBeam_1", col_dyn, (0.48, 0.16, 1.32), (0.0, math.radians(-58.0), math.radians(-12.0)), r1=0.18, r2=0.62, length=2.75, hex_color="#FFF3C4", alpha=0.055)
    add_god_ray_beam("Kost_SunBeam_2", col_dyn, (0.52, -0.14, 1.24), (0.0, math.radians(-58.0), math.radians(-8.0)), r1=0.15, r2=0.52, length=2.55, hex_color="#FFE8A3", alpha=0.045)

    # West Partition Wall (X=-1.5) dividing Bedroom & Corridor (Doorway Y=[-1.25..-0.45], Z=[0..2.10])
    add_box("Kost_WestWall_N", m_wall_cream, col_arch, (-1.50, 2.85, 1.425), size=(0.12, 6.60, 2.85), outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_WestWall_S", m_wall_cream, col_arch, (-1.50, -3.05, 1.425), size=(0.12, 3.60, 2.85))
    add_box("Kost_WestWall_Hdr", m_wall_cream, col_arch, (-1.50, -0.85, 2.475), size=(0.12, 0.80, 0.75))
    add_box("Kost_CorrBase_N", m_wall_trim, col_arch, (-1.568, 2.85, 0.055), size=(0.016, 6.56, 0.11))
    add_box("Kost_CorrBase_S", m_wall_trim, col_arch, (-1.568, -3.05, 0.055), size=(0.016, 3.56, 0.11))

    # Authentic kost door builder
    def build_kost_door(pfx, loc_hinge, open_deg=0.0, num_label="03", hinge_south=False):
        piv = bpy.data.objects.new(pfx + "_Pivot", None)
        piv.location = loc_hinge
        piv.rotation_euler = (0.0, 0.0, math.radians(open_deg))
        move_to_col(piv, col_arch)
        hx, hy, hz = loc_hinge
        y_dir = 1.0 if hinge_south else -1.0

        add_box(pfx + "_JambA", m_wood_door, col_arch, (hx, hy - 0.02 * y_dir, 1.05), size=(0.16, 0.055, 2.12), bevel=0.005)
        add_box(pfx + "_JambB", m_wood_door, col_arch, (hx, hy + 0.82 * y_dir, 1.05), size=(0.16, 0.055, 2.12), bevel=0.005)
        add_box(pfx + "_JambTop", m_wood_door, col_arch, (hx, hy + 0.40 * y_dir, 2.11), size=(0.16, 0.90, 0.06), bevel=0.005)
        add_box(pfx + "_VentFrame", m_wood_door, col_arch, (hx, hy + 0.40 * y_dir, 2.34), size=(0.14, 0.80, 0.28), bevel=0.005)
        for vz in [2.27, 2.34, 2.41]:
            add_box(pfx + f"_VentSlat_{int(vz * 100)}", m_wood_desk, col_arch, (hx, hy + 0.40 * y_dir, vz), (0.0, 0.42, 0.0), size=(0.09, 0.72, 0.012))

        add_box(pfx + "_Leaf", m_wood_door, col_arch, (0.0, 0.40 * y_dir, 1.04), size=(0.048, 0.78, 2.06), bevel=0.008, outline=OL_ARCH, mat_outline=mat_out, parent=piv)
        add_box(pfx + "_PanelTop", m_wood_desk, col_arch, (0.0, 0.40 * y_dir, 1.46), size=(0.058, 0.54, 0.68), bevel=0.008, parent=piv)
        add_box(pfx + "_PanelBot", m_wood_desk, col_arch, (0.0, 0.40 * y_dir, 0.62), size=(0.058, 0.54, 0.68), bevel=0.008, parent=piv)
        for ez in [0.38, 1.68]:
            add_cyl(pfx + f"_Hinge_{int(ez * 100)}", m_brass, col_arch, (-0.026, 0.015 * y_dir, ez), r=0.009, d=0.085, seg=8, parent=piv)
        add_box(pfx + "_LockPlateOut", m_chrome, col_arch, (-0.028, 0.71 * y_dir, 0.96), size=(0.008, 0.044, 0.16), bevel=0.002, parent=piv)
        add_box(pfx + "_LockPlateIn", m_chrome, col_arch, (0.028, 0.71 * y_dir, 0.96), size=(0.008, 0.044, 0.16), bevel=0.002, parent=piv)
        add_cyl(pfx + "_HandleStemOut", m_chrome, col_arch, (-0.046, 0.71 * y_dir, 0.99), (0.0, math.pi * 0.5, 0.0), r=0.010, d=0.036, seg=10, parent=piv)
        add_cyl(pfx + "_HandleGripOut", m_chrome, col_arch, (-0.062, 0.665 * y_dir, 0.99), (math.pi * 0.5, 0.0, 0.0), r=0.009, d=0.105, seg=10, parent=piv)
        add_cyl(pfx + "_HandleStemIn", m_chrome, col_arch, (0.046, 0.71 * y_dir, 0.99), (0.0, math.pi * 0.5, 0.0), r=0.010, d=0.036, seg=10, parent=piv)
        add_cyl(pfx + "_HandleGripIn", m_chrome, col_arch, (0.062, 0.665 * y_dir, 0.99), (math.pi * 0.5, 0.0, 0.0), r=0.009, d=0.105, seg=10, parent=piv)
        add_box(pfx + "_NumPlate", m_iron_dark, col_arch, (-0.030, 0.40 * y_dir, 1.72), size=(0.012, 0.15, 0.085), bevel=0.003, parent=piv)
        add_text_3d(pfx + "_NumTxt", num_label, m_text_white, col_arch, (-0.038, 0.40 * y_dir, 1.72), (math.pi * 0.5, 0.0, -math.pi * 0.5), size=0.052, extrude=0.004, parent=piv)
        return piv

    bima_door_piv = build_kost_door("Kost_Door_03", (-1.50, -1.25, 0.0), open_deg=-90.0, num_label="03", hinge_south=True)
    build_kost_door("Kost_Door_01", (-1.49, 4.15, 0.0), open_deg=0.0, num_label="01")
    build_kost_door("Kost_Door_02", (-1.49, 1.95, 0.0), open_deg=0.0, num_label="02")
    build_kost_door("Kost_Door_04", (-1.49, -2.55, 0.0), open_deg=0.0, num_label="04")

    # Corridor Outer Parapet Wall (X=-3.30) + Columns + Railings + Ceiling Lights
    add_box("Kost_CorridorParapet", m_wall_cream, col_arch, (-3.30, 0.6, 0.48), size=(0.14, 11.2, 0.96), outline=OL_ARCH, mat_outline=mat_out)
    add_box("Kost_ParapetCap", m_wall_trim, col_arch, (-3.30, 0.6, 0.98), size=(0.19, 11.2, 0.065), bevel=0.008)
    for pi, py in enumerate([-3.6, -1.5, 0.6, 2.7, 4.8]):
        add_box(f"Kost_CorridorPillar_{pi}", m_wall_cream, col_arch, (-3.30, py, 1.45), size=(0.22, 0.22, 2.90), bevel=0.01, outline=OL_ARCH, mat_outline=mat_out)
        add_box(f"Kost_RailBracket_{pi}", m_iron_dark, col_arch, (-3.30, py, 1.07), size=(0.04, 0.04, 0.16))
    add_cyl("Kost_TopRail", m_iron_dark, col_arch, (-3.30, 0.6, 1.15), (math.pi * 0.5, 0.0, 0.0), r=0.018, d=10.8, seg=12)
    add_box("Kost_CorridorHeader", m_wall_cream, col_arch, (-3.30, 0.6, 2.72), size=(0.20, 11.2, 0.36))

    for li, (lx, ly) in enumerate([(-2.40, -1.8), (-2.40, 0.8), (-2.40, 3.4), (0.0, 0.0)]):
        add_cyl(f"Kost_LampBase_{li}", m_plastic_white, col_arch, (lx, ly, 2.83), r=0.065, r2=0.050, d=0.04, seg=14)
        add_sphere(f"Kost_LampBulb_{li}", m_lamp_warm, col_arch, (lx, ly, 2.78), r=0.036, seg=12, rings=8)

    # ================================================================
    # 2. L1_HERO — Kasur, Meja Lipat, Kipas, Papan Pengumuman, Sapu
    # ================================================================
    # 2A. Hero_Bed: Selimut kontinu anti-clipping + bantal + guling + HP alarm
    bed_piv = bpy.data.objects.new("Hero_Bed_Pivot", None)
    bed_piv.location = (0.40, 0.98, 0.0)
    move_to_col(bed_piv, col_l1)

    for lx in [-0.90, 0.90]:
        for ly in [-0.42, 0.42]:
            h = 0.88 if lx > 0 else 0.58
            add_cyl(f"Bed_Post_{lx:+.1f}_{ly:+.1f}", m_iron_dark, col_l1, (lx, ly, h * 0.5), r=0.023, d=h, seg=12, outline=OL_FURN, mat_outline=mat_out, parent=bed_piv)
            add_cyl(f"Bed_FootCap_{lx:+.1f}_{ly:+.1f}", m_rubber_blk, col_l1, (lx, ly, 0.015), r=0.027, d=0.030, seg=10, parent=bed_piv)
            add_sphere(f"Bed_Finial_{lx:+.1f}_{ly:+.1f}", m_iron_dark, col_l1, (lx, ly, h + 0.018), r=0.031, parent=bed_piv)
    for rz in [0.44, 0.82]:
        add_cyl(f"Bed_HeadBar_{int(rz * 100)}", m_iron_dark, col_l1, (0.90, 0.0, rz), (math.pi * 0.5, 0.0, 0.0), r=0.015, d=0.84, seg=10, parent=bed_piv)
    for sy in [-0.28, -0.14, 0.0, 0.14, 0.28]:
        add_cyl(f"Bed_HeadSpindle_{sy:+.2f}", m_iron_dark, col_l1, (0.90, sy, 0.63), r=0.0085, d=0.38, seg=8, parent=bed_piv)
    add_cyl("Bed_FootBar_Top", m_iron_dark, col_l1, (-0.90, 0.0, 0.53), (math.pi * 0.5, 0.0, 0.0), r=0.015, d=0.84, seg=10, parent=bed_piv)
    for sy in [-0.24, 0.0, 0.24]:
        add_cyl(f"Bed_FootSpindle_{sy:+.2f}", m_iron_dark, col_l1, (-0.90, sy, 0.42), r=0.008, d=0.22, seg=8, parent=bed_piv)

    add_box("Bed_DeckFrame", m_iron_dark, col_l1, (0.0, 0.0, 0.305), size=(1.82, 0.86, 0.068), bevel=0.01, outline=OL_FURN, mat_outline=mat_out, parent=bed_piv)
    add_box("Bed_Mattress", m_mattress, col_l1, (0.0, 0.0, 0.425), size=(1.76, 0.82, 0.175), bevel=0.036, outline=OL_FURN, mat_outline=mat_out, parent=bed_piv)
    add_box("Bed_SheetSkirt", m_sheet_trim, col_l1, (0.0, 0.0, 0.355), size=(1.772, 0.832, 0.040), bevel=0.012, parent=bed_piv)

    # Selimut utama kontinu + lipatan atas (bebas self-intersection & bebas tembus tiang/rangka)
    _add_draped_blanket(
        "Bed_Blanket_Main",
        m_blanket,
        col_l1,
        loc=(-0.18, 0.0, 0.514),
        rot=(0.0, 0.0, 0.0),
        len_x=1.16,
        wid_y=0.83,
        drape_y=0.24,
        thick=0.016,
        outline=OL_PROP,
        mat_outline=mat_out,
        parent=bed_piv,
    )
    add_displaced_sheet(
        "Bed_Blanket_Fold",
        m_blanket,
        col_l1,
        (0.24, -0.04, 0.546),
        (0.0, 0.0, -0.14),
        size=(0.34, 0.62, 0.018),
        nx=12,
        ny=10,
        wave_amp=0.012,
        wave_freq=4.5,
        phase=1.2,
        outline=OL_PROP * 0.8,
        mat_outline=mat_out,
        parent=bed_piv,
    )

    # Bantal & Guling duduk tepat di atas kasur (z_top = 0.5125)
    _add_pillow_mesh("Bed_Pillow", m_pillow, col_l1, (0.64, -0.06, 0.578), (0.03, 0.12, 0.10), sx=0.34, sy=0.50, sz=0.140, outline=OL_PROP, mat_outline=mat_out, parent=bed_piv)
    add_cyl("Bed_BolsterBody", m_bolster, col_l1, (0.14, 0.25, 0.606), (0.0, math.pi * 0.5, -0.06), r=0.090, d=0.70, seg=16, outline=OL_PROP, mat_outline=mat_out, parent=bed_piv)
    for bx in [-0.22, 0.50]:
        add_sphere(f"Bed_BolsterCap_{bx:+.2f}", m_bolster, col_l1, (bx, 0.25 - (bx - 0.14) * 0.06, 0.606), scale=(0.036, 0.084, 0.084), seg=12, rings=8, parent=bed_piv)

    add_box("Bed_PhoneBody", m_iron_dark, col_l1, (0.72, -0.31, 0.520), (0.0, 0.0, -0.35), size=(0.074, 0.146, 0.011), bevel=0.003, outline=OL_SMALL, mat_outline=mat_out, parent=bed_piv)
    add_box("Bed_PhoneScreen", m_red_alert, col_l1, (0.72, -0.31, 0.526), (0.0, 0.0, -0.35), size=(0.064, 0.126, 0.003), parent=bed_piv)

    # 2B. Hero_FoldTable: Outline proporsional + mug/cup berongga bersih + kabel menempel meja
    tbl_loc = (0.82, -0.82, 0.0)
    tbl_rot_z = math.radians(-12.0)
    tbl_piv = bpy.data.objects.new("Hero_FoldTable_Pivot", None)
    tbl_piv.location = tbl_loc
    tbl_piv.rotation_euler = (0.0, 0.0, tbl_rot_z)
    move_to_col(tbl_piv, col_l1)

    add_box("FoldTable_Top", m_wood_desk, col_l1, (0.0, 0.0, 0.380), size=(0.68, 0.46, 0.026), bevel=0.008, outline=OL_FURN, mat_outline=mat_out, parent=tbl_piv)
    add_box("FoldTable_UnderFrame", m_iron_dark, col_l1, (0.0, 0.0, 0.360), size=(0.56, 0.34, 0.016), bevel=0.003, parent=tbl_piv)
    for sx in [-0.26, 0.26]:
        add_cyl(f"FoldTable_LegA_{sx:+.2f}", m_chrome, col_l1, (sx, 0.0, 0.186), (0.40, 0.0, 0.0), r=0.011, d=0.395, seg=10, outline=OL_PROP * 0.75, mat_outline=mat_out, parent=tbl_piv)
        add_cyl(f"FoldTable_LegB_{sx:+.2f}", m_chrome, col_l1, (sx, 0.0, 0.186), (-0.40, 0.0, 0.0), r=0.011, d=0.395, seg=10, outline=OL_PROP * 0.75, mat_outline=mat_out, parent=tbl_piv)
        add_cyl(f"FoldTable_PivotBolt_{sx:+.2f}", m_iron_dark, col_l1, (sx, 0.0, 0.186), (0.0, math.pi * 0.5, 0.0), r=0.007, d=0.032, seg=8, parent=tbl_piv)
    for sy in [-0.075, 0.075]:
        add_cyl(f"FoldTable_Spreader_{sy:+.3f}", m_chrome, col_l1, (0.0, sy, 0.020), (0.0, math.pi * 0.5, 0.0), r=0.010, d=0.52, seg=10, parent=tbl_piv)
        for sx in [-0.26, 0.26]:
            add_cyl(f"FoldTable_FootRubber_{sx:+.2f}_{sy:+.3f}", m_rubber_blk, col_l1, (sx, sy, 0.012), r=0.015, d=0.024, seg=10, parent=tbl_piv)

    # Gelas kopi berongga bersih (OuterShell outline = 0.0015m) + ampas + noda cincin + sendok
    m_mug = make_stylized_mat("Mat_Kost_Mug", "#F4F1E8", tex_kind="ceramic_tile", glossy=True, gloss_strength=0.22)
    m_coffee_dreg = make_stylized_mat("Mat_Kost_CoffeeDreg", "#2D1810", tex_kind="plain_noise", glossy=True, gloss_strength=0.30)
    m_coffee_stain = make_stylized_mat("Mat_Kost_CoffeeStain", "#5C3622", tex_kind="plain_noise")
    _add_hollow_vessel("FoldTable_Mug", m_mug, col_l1, (-0.17, 0.08, 0.393), r_bot=0.042, r_top=0.046, height=0.100, wall=0.0065, rim_flare=0.002, seg=22, outline=OL_SMALL, mat_outline=mat_out, parent=tbl_piv)
    add_cyl("FoldTable_CoffeeDreg", m_coffee_dreg, col_l1, (-0.17, 0.08, 0.422), r=0.036, d=0.014, seg=16, parent=tbl_piv)
    add_torus("FoldTable_MugHandle", m_mug, col_l1, (-0.214, 0.08, 0.443), (math.pi * 0.5, 0.0, 0.0), maj=0.024, min_r=0.006, seg=14, parent=tbl_piv)
    add_torus("FoldTable_CoffeeRing", m_coffee_stain, col_l1, (-0.09, 0.03, 0.394), maj=0.041, min_r=0.0022, seg=16, parent=tbl_piv)
    add_cyl("FoldTable_Spoon", m_chrome, col_l1, (-0.155, 0.092, 0.464), (-0.16, 0.22, 0.0), r=0.003, d=0.120, seg=8, parent=tbl_piv)

    # Cup mie instan bersih + tutup terbuka tepat di tepi bibir belakang
    m_cup_noodle = make_stylized_mat("Mat_Kost_CupNoodle", "#DC2626", tex_kind="paper_grid", hex_alt="#FACC15", tex_scale=4.0, tex_mix=0.45)
    _add_hollow_vessel("FoldTable_NoodleCup", m_cup_noodle, col_l1, (-0.23, -0.10, 0.393), r_bot=0.034, r_top=0.047, height=0.106, wall=0.0055, rim_flare=0.003, seg=20, outline=OL_SMALL, mat_outline=mat_out, parent=tbl_piv)
    add_box("FoldTable_NoodleLid", m_paper, col_l1, (-0.23, -0.142, 0.514), (0.48, 0.0, 0.0), size=(0.082, 0.056, 0.0025), parent=tbl_piv)

    # Buku catatan terbuka + pulpen
    m_notebook = make_stylized_mat("Mat_Kost_Notebook", "#1D4ED8", tex_kind="plain_noise", hex_alt="#1E3A8A")
    add_box("FoldTable_BookCover", m_notebook, col_l1, (-0.01, -0.10, 0.398), (0.0, 0.0, 0.14), size=(0.18, 0.14, 0.010), bevel=0.002, outline=OL_SMALL, mat_outline=mat_out, parent=tbl_piv)
    add_box("FoldTable_BookPages", m_paper, col_l1, (-0.01, -0.10, 0.405), (0.0, 0.0, 0.14), size=(0.172, 0.132, 0.006), parent=tbl_piv)
    add_cyl("FoldTable_Pen", m_iron_dark, col_l1, (0.02, -0.085, 0.412), (math.pi * 0.5, 0.0, -0.45), r=0.0042, d=0.132, seg=8, parent=tbl_piv)

    # Tumpukan struk belanja rata menempel meja
    for ri in range(6):
        ang = -0.36 + ri * 0.18
        add_displaced_sheet(
            f"FoldTable_Receipt_{ri}",
            m_paper,
            col_l1,
            (0.16 + (ri % 2) * 0.028, -0.02 + ri * 0.011, 0.396 + ri * 0.0028),
            (0.0, 0.0, ang),
            size=(0.070, 0.162, 0.002),
            nx=4,
            ny=6,
            wave_amp=0.003,
            wave_freq=3.5,
            phase=ri * 0.8,
            parent=tbl_piv,
        )

    # Adaptor charger + kabel menempel mulus di permukaan meja lalu jatuh ke stopkontak lantai
    add_box("FoldTable_ChargerBrick", m_plastic_white, col_l1, (0.06, 0.13, 0.410), (0.0, 0.0, 0.42), size=(0.042, 0.056, 0.034), bevel=0.005, outline=OL_SMALL, mat_outline=mat_out, parent=tbl_piv)
    add_cyl("FoldTable_ChargerNeck", m_plastic_grey, col_l1, (0.078, 0.102, 0.404), (math.pi * 0.5, 0.0, -0.42), r=0.0055, d=0.016, seg=8, parent=tbl_piv)

    def _tbl_to_world(lx, ly, lz):
        c = math.cos(tbl_rot_z)
        s = math.sin(tbl_rot_z)
        return (tbl_loc[0] + lx * c - ly * s, tbl_loc[1] + lx * s + ly * c, tbl_loc[2] + lz)

    strip_loc = (1.26, -1.14, 0.016)
    cable_pts = [
        _tbl_to_world(0.082, 0.095, 0.402),
        _tbl_to_world(0.14, 0.02, 0.398),
        _tbl_to_world(0.10, -0.08, 0.398),
        _tbl_to_world(0.22, -0.18, 0.398),
        _tbl_to_world(0.27, -0.232, 0.392),
        _tbl_to_world(0.285, -0.245, 0.340),
        _tbl_to_world(0.295, -0.255, 0.140),
        (1.16, -1.04, 0.008),
        (strip_loc[0] - 0.015, strip_loc[1] + 0.042, 0.036),
    ]
    add_curve_tube("FoldTable_TangledCable", cable_pts, 0.0048, m_cable, col_l1, outline=OL_SMALL * 0.6, mat_outline=mat_out)
    # Steker charger tertancap di terminal lantai
    add_cyl("FoldTable_CablePlug", m_plastic_white, col_l1, (strip_loc[0] - 0.015, strip_loc[1] + 0.042, 0.042), r=0.011, d=0.022, seg=10)

    # 2C. Hero_StandingFan (animatable Fan_Blade_Pivot tetap utuh)
    fan_piv = bpy.data.objects.new("Hero_StandingFan_Pivot", None)
    fan_piv.location = (-1.02, 1.05, 0.0)
    fan_piv.rotation_euler = (0.0, 0.0, math.radians(-125.0))
    move_to_col(fan_piv, col_l1)
    m_fan_dust = make_stylized_mat("Mat_Kost_FanDust", "#C2C8D1", tex_kind="plaster_peel", hex_alt="#8E96A3", tex_scale=7.0, tex_mix=0.36)
    m_fan_blade = make_stylized_mat("Mat_Kost_FanBlade", "#4B7CA6", tex_kind="plaster_peel", hex_alt="#325678")

    add_cyl("Fan_Base", m_fan_dust, col_l1, (0.0, 0.0, 0.026), r=0.205, r2=0.175, d=0.052, seg=22, outline=OL_PROP, mat_outline=mat_out, parent=fan_piv)
    add_box("Fan_BtnPanel", m_plastic_grey, col_l1, (0.0, -0.102, 0.054), size=(0.145, 0.042, 0.014), bevel=0.003, parent=fan_piv)
    for bi, bx in enumerate([-0.048, -0.016, 0.016, 0.048]):
        bmat = m_red_alert if bi == 0 else m_paper
        add_box(f"Fan_Btn_{bi}", bmat, col_l1, (bx, -0.102, 0.065), size=(0.020, 0.024, 0.016), bevel=0.002, parent=fan_piv)
    add_cyl("Fan_StandLower", m_fan_dust, col_l1, (0.0, 0.0, 0.34), r=0.028, r2=0.024, d=0.58, seg=14, outline=OL_PROP * 0.8, mat_outline=mat_out, parent=fan_piv)
    add_cyl("Fan_HeightCollar", m_iron_dark, col_l1, (0.0, 0.0, 0.63), r=0.032, d=0.045, seg=14, parent=fan_piv)
    add_cyl("Fan_StandUpper", m_chrome, col_l1, (0.0, 0.0, 0.80), r=0.017, d=0.44, seg=12, parent=fan_piv)
    add_box("Fan_NeckJoint", m_fan_dust, col_l1, (0.0, 0.01, 0.96), size=(0.055, 0.065, 0.085), bevel=0.008, parent=fan_piv)
    add_sphere("Fan_MotorHead", m_fan_dust, col_l1, (0.0, 0.035, 1.03), scale=(0.075, 0.118, 0.075), seg=16, outline=OL_PROP, mat_outline=mat_out, parent=fan_piv)
    add_cyl("Fan_OscKnob", m_iron_dark, col_l1, (0.0, 0.045, 1.115), r=0.010, d=0.036, seg=10, parent=fan_piv)
    add_torus("Fan_CageOuter", m_iron_dark, col_l1, (0.0, -0.072, 1.03), (math.pi * 0.5, 0.0, 0.0), maj=0.215, min_r=0.007, seg=28, outline=OL_SMALL, mat_outline=mat_out, parent=fan_piv)
    add_torus("Fan_CageMid", m_iron_dark, col_l1, (0.0, -0.092, 1.03), (math.pi * 0.5, 0.0, 0.0), maj=0.145, min_r=0.0045, seg=22, parent=fan_piv)
    add_torus("Fan_CageInner", m_iron_dark, col_l1, (0.0, -0.098, 1.03), (math.pi * 0.5, 0.0, 0.0), maj=0.082, min_r=0.004, seg=18, parent=fan_piv)
    add_torus("Fan_CageBack", m_iron_dark, col_l1, (0.0, -0.042, 1.03), (math.pi * 0.5, 0.0, 0.0), maj=0.165, min_r=0.0045, seg=22, parent=fan_piv)
    for k in range(12):
        ka = k * math.pi / 6.0
        add_cyl(f"Fan_Spoke_{k}", m_iron_dark, col_l1, (0.0, -0.088, 1.03), (0.0, ka, 0.0), r=0.0028, d=0.42, seg=6, parent=fan_piv)
    add_cyl("Fan_CenterCap", m_fan_dust, col_l1, (0.0, -0.102, 1.03), (math.pi * 0.5, 0.0, 0.0), r=0.044, d=0.016, seg=16, parent=fan_piv)
    add_cyl("Fan_CenterLogo", m_fan_blade, col_l1, (0.0, -0.111, 1.03), (math.pi * 0.5, 0.0, 0.0), r=0.026, d=0.004, seg=14, parent=fan_piv)

    blade_piv = bpy.data.objects.new("Fan_Blade_Pivot", None)
    blade_piv.location = (0.0, -0.068, 1.03)
    blade_piv.parent = fan_piv
    move_to_col(blade_piv, col_dyn)
    add_cyl("Fan_BladeHub", m_fan_blade, col_dyn, (0.0, 0.0, 0.0), (math.pi * 0.5, 0.0, 0.0), r=0.034, d=0.026, seg=14, parent=blade_piv)
    for k in range(3):
        ba = k * (2.0 * math.pi / 3.0)
        add_box(f"Fan_Blade_{k}", m_fan_blade, col_dyn, (math.sin(ba) * 0.105, 0.0, math.cos(ba) * 0.105), (0.0, ba, 0.34), size=(0.088, 0.009, 0.155), bevel=0.014, parent=blade_piv)

    # 2D. Hero_NoticeBoard: Papan pengumuman "BAYAR KOST TANGGAL 1"
    brd_piv = bpy.data.objects.new("Hero_NoticeBoard_Pivot", None)
    brd_piv.location = (-1.56, 0.35, 1.48)
    move_to_col(brd_piv, col_l1)
    m_board_hdr_dark = make_stylized_mat("Mat_Kost_BoardHdrDark", "#7F1D1D", tex_kind="plain_noise", hex_alt="#450A0A")
    m_board_txt = make_emissive_mat("Mat_Kost_BoardTextYellow", "#FEF08A", strength=1.15)
    m_ink_line = make_stylized_mat("Mat_Kost_InkLine", "#334155", tex_kind="plain_noise")

    add_box("NoticeBoard_Back", m_cork, col_l1, (-0.012, 0.0, 0.0), size=(0.018, 0.86, 0.56), parent=brd_piv)
    add_box("NoticeBoard_FrameT", m_wood_door, col_l1, (-0.022, 0.0, 0.29), size=(0.044, 0.94, 0.042), bevel=0.006, outline=OL_FURN, mat_outline=mat_out, parent=brd_piv)
    add_box("NoticeBoard_FrameB", m_wood_door, col_l1, (-0.022, 0.0, -0.29), size=(0.044, 0.94, 0.042), bevel=0.006, outline=OL_FURN, mat_outline=mat_out, parent=brd_piv)
    add_box("NoticeBoard_FrameL", m_wood_door, col_l1, (-0.022, -0.45, 0.0), size=(0.044, 0.042, 0.58), bevel=0.006, outline=OL_FURN, mat_outline=mat_out, parent=brd_piv)
    add_box("NoticeBoard_FrameR", m_wood_door, col_l1, (-0.022, 0.45, 0.0), size=(0.044, 0.042, 0.58), bevel=0.006, outline=OL_FURN, mat_outline=mat_out, parent=brd_piv)
    add_box("NoticeBoard_HeaderBg", m_board_hdr_dark, col_l1, (-0.024, 0.0, 0.195), size=(0.012, 0.83, 0.125), bevel=0.003, parent=brd_piv)
    add_text_3d("NoticeBoard_Title", "BAYAR KOST TANGGAL 1", m_board_txt, col_l1, (-0.034, 0.0, 0.195), (math.pi * 0.5, 0.0, -math.pi * 0.5), size=0.042, extrude=0.005, parent=brd_piv)

    add_box("NoticeBoard_A4", m_paper, col_l1, (-0.024, 0.21, -0.055), (0.04, 0.0, 0.0), size=(0.006, 0.21, 0.26), parent=brd_piv)
    for lzi in range(5):
        add_box(f"NoticeBoard_A4Line_{lzi}", m_ink_line, col_l1, (-0.028, 0.21, 0.03 - lzi * 0.035), (0.04, 0.0, 0.0), size=(0.003, 0.15, 0.008), parent=brd_piv)
    add_sphere("NoticeBoard_Pin_A4", m_red_alert, col_l1, (-0.033, 0.21, 0.058), r=0.009, parent=brd_piv)

    for ni, (ny, nz, nrot, nhex) in enumerate([(-0.04, -0.05, -0.07, "#FEF08A"), (-0.25, -0.03, 0.09, "#BAE6FD"), (-0.11, -0.17, 0.14, "#FECDD3")]):
        add_box(f"NoticeBoard_Note_{ni}", make_stylized_mat(f"Mat_Kost_Note_{ni}", nhex, tex_kind="paper_grid"), col_l1, (-0.025, ny, nz), (nrot, 0.0, 0.0), size=(0.006, 0.145, 0.155), parent=brd_piv)
        add_sphere(f"NoticeBoard_Pin_{ni}", m_red_alert, col_l1, (-0.033, ny, nz + 0.058), r=0.009, parent=brd_piv)
    add_torus("NoticeBoard_RedCircle", m_red_alert, col_l1, (-0.030, -0.04, -0.06), (0.0, math.pi * 0.5, 0.0), maj=0.032, min_r=0.0035, seg=14, parent=brd_piv)

    # Sapu ijuk bersandar mantap ke dinding timur lorong (+rot_y condong ke +X/tembok, jauh dari bingkai papan!)
    broom_piv = bpy.data.objects.new("Hero_Sapu_Pivot", None)
    broom_piv.location = (-1.70, -0.28, 0.0)
    broom_piv.rotation_euler = (0.03, 0.095, 0.0)
    move_to_col(broom_piv, col_l1)
    m_ijuk = make_stylized_mat("Mat_Kost_Ijuk", "#26201C", tex_kind="fabric_crumpled", hex_alt="#14110F", tex_scale=8.0, tex_mix=0.45)
    m_broom_bind = make_stylized_mat("Mat_Kost_BroomBind", "#9A3412", tex_kind="fabric_crumpled", hex_alt="#7C2D12")
    add_cyl("Sapu_Handle", m_wood_desk, col_l1, (0.0, 0.0, 0.72), r=0.013, r2=0.015, d=1.12, seg=12, outline=OL_PROP * 0.85, mat_outline=mat_out, parent=broom_piv)
    add_cyl("Sapu_HandleCap", m_rubber_blk, col_l1, (0.0, 0.0, 1.29), r=0.016, d=0.036, seg=10, parent=broom_piv)
    add_box("Sapu_NeckCollar", m_broom_bind, col_l1, (0.0, 0.0, 0.215), size=(0.044, 0.165, 0.060), bevel=0.010, outline=OL_PROP * 0.85, mat_outline=mat_out, parent=broom_piv)
    add_box("Sapu_BindBand", m_wood_light, col_l1, (0.0, 0.0, 0.195), size=(0.048, 0.178, 0.016), bevel=0.003, parent=broom_piv)
    _add_flared_broom_bristles("Sapu_Bristles", m_ijuk, col_l1, (0.0, 0.0, 0.008), top_w=0.145, bot_w=0.32, height=0.195, thick=0.044, outline=OL_PROP, mat_outline=mat_out, parent=broom_piv)

    # ================================================================
    # 3. L2_STORYTELLING — Poster, Ambalan, Jam, Rak Sepatu, Ember, Jemuran, kWh Meter
    # ================================================================
    # Cluster A (Kamar Tidur)
    m_poster1 = make_stylized_mat("Mat_Kost_Poster1", "#1B3554", tex_kind="paper_grid", hex_alt="#0F1F33", tex_scale=3.0, tex_mix=0.35)
    m_poster1_acc = make_stylized_mat("Mat_Kost_Poster1Acc", "#E11D48", tex_kind="plain_noise")
    m_poster2 = make_stylized_mat("Mat_Kost_Poster2", "#D97706", tex_kind="paper_grid", hex_alt="#92400E", tex_scale=4.0, tex_mix=0.35)
    m_poster2_acc = make_stylized_mat("Mat_Kost_Poster2Acc", "#111827", tex_kind="plain_noise")

    p1_piv = bpy.data.objects.new("Kost_Poster1_Piv", None)
    p1_piv.location = (-0.22, 1.474, 1.72)
    p1_piv.rotation_euler = (0.0, math.radians(-5.5), 0.0)
    move_to_col(p1_piv, col_l2)
    add_box("Kost_Poster_1", m_poster1, col_l2, (0.0, 0.0, 0.0), size=(0.44, 0.006, 0.60), outline=OL_SMALL, mat_outline=mat_out, parent=p1_piv)
    add_cyl("Kost_Poster1_Disc", m_poster1_acc, col_l2, (0.0, -0.005, 0.04), (math.pi * 0.5, 0.0, 0.0), r=0.145, d=0.003, seg=20, parent=p1_piv)
    add_cyl("Kost_Poster1_Hole", m_paper, col_l2, (0.0, -0.007, 0.04), (math.pi * 0.5, 0.0, 0.0), r=0.042, d=0.003, seg=14, parent=p1_piv)
    add_box("Kost_Poster1_TitleBar", m_paper, col_l2, (0.0, -0.005, -0.18), size=(0.34, 0.003, 0.055), parent=p1_piv)
    for tx, tz, tang in [(-0.20, 0.28, 0.65), (0.20, 0.28, -0.65), (-0.20, -0.28, -0.65), (0.20, -0.28, 0.65)]:
        add_box(f"Kost_Poster1_Tape_{tx:+.2f}_{tz:+.2f}", m_tape, col_l2, (tx, -0.006, tz), (0.0, tang, 0.0), size=(0.075, 0.003, 0.022), parent=p1_piv)

    p2_piv = bpy.data.objects.new("Kost_Poster2_Piv", None)
    p2_piv.location = (0.46, 1.474, 1.62)
    p2_piv.rotation_euler = (0.0, math.radians(4.5), 0.0)
    move_to_col(p2_piv, col_l2)
    add_box("Kost_Poster_2", m_poster2, col_l2, (0.0, 0.0, 0.0), size=(0.38, 0.006, 0.48), outline=OL_SMALL, mat_outline=mat_out, parent=p2_piv)
    add_box("Kost_Poster2_Band", m_poster2_acc, col_l2, (0.0, -0.005, -0.11), size=(0.32, 0.003, 0.16), parent=p2_piv)
    add_cyl("Kost_Poster2_Sun", m_paper, col_l2, (0.0, -0.005, 0.07), (math.pi * 0.5, 0.0, 0.0), r=0.095, d=0.003, seg=18, parent=p2_piv)
    for tx, tz, tang in [(-0.17, 0.22, 0.70), (0.17, 0.22, -0.70)]:
        add_box(f"Kost_Poster2_Tape_{tx:+.2f}", m_tape, col_l2, (tx, -0.006, tz), (0.0, tang, 0.0), size=(0.070, 0.003, 0.020), parent=p2_piv)

    # Rak ambalan dinding Utara
    shelf_piv = bpy.data.objects.new("Kost_WallShelf_Piv", None)
    shelf_piv.location = (0.12, 1.37, 1.12)
    move_to_col(shelf_piv, col_l2)
    add_box("WallShelf_Plank", m_wood_desk, col_l2, (0.0, 0.0, 0.0), size=(0.92, 0.20, 0.028), bevel=0.005, outline=OL_PROP, mat_outline=mat_out, parent=shelf_piv)
    for bx in [-0.34, 0.34]:
        add_box(f"WallShelf_BrkV_{bx:+.2f}", m_iron_dark, col_l2, (bx, 0.09, -0.065), size=(0.018, 0.016, 0.11), parent=shelf_piv)
        add_box(f"WallShelf_BrkH_{bx:+.2f}", m_iron_dark, col_l2, (bx, 0.01, -0.020), size=(0.018, 0.15, 0.014), parent=shelf_piv)
    book_cols = ["#DC2626", "#2563EB", "#16A34A", "#CA8A04", "#475569"]
    bx_cur = -0.38
    for bi, (bw, bh, tilt) in enumerate([(0.032, 0.21, 0.0), (0.028, 0.185, 0.0), (0.036, 0.22, 0.0), (0.026, 0.17, 0.0), (0.032, 0.20, -0.22)]):
        bm_book = make_stylized_mat(f"Mat_Kost_Book_{bi}", book_cols[bi], tex_kind="plain_noise")
        add_box(f"WallShelf_Book_{bi}", bm_book, col_l2, (bx_cur + bw * 0.5 + (0.022 if tilt else 0.0), 0.01, 0.014 + bh * 0.5), (0.0, tilt, 0.0), size=(bw, 0.145, bh), bevel=0.003, outline=OL_SMALL, mat_outline=mat_out, parent=shelf_piv)
        bx_cur += bw + 0.005
    add_box("WallShelf_TissueBox", m_plastic_white, col_l2, (0.08, 0.0, 0.056), (0.0, 0.0, 0.08), size=(0.20, 0.11, 0.084), bevel=0.005, outline=OL_SMALL, mat_outline=mat_out, parent=shelf_piv)
    add_displaced_sheet("WallShelf_Tissue", m_paper, col_l2, (0.08, 0.0, 0.116), (0.2, 0.15, 0.3), size=(0.08, 0.06, 0.004), nx=4, ny=4, wave_amp=0.012, wave_freq=4.0, parent=shelf_piv)
    add_cyl("WallShelf_Bottle1", make_stylized_mat("Mat_Kost_BtlGreen", "#15803D", tex_kind="plain_noise", glossy=True, gloss_strength=0.3), col_l2, (0.28, -0.02, 0.068), r=0.022, d=0.105, seg=12, outline=OL_SMALL, mat_outline=mat_out, parent=shelf_piv)
    add_cyl("WallShelf_Bottle1Cap", m_plastic_white, col_l2, (0.28, -0.02, 0.130), r=0.012, d=0.024, seg=10, parent=shelf_piv)
    add_cyl("WallShelf_Bottle2", m_iron_dark, col_l2, (0.36, 0.01, 0.082), r=0.024, d=0.135, seg=12, outline=OL_SMALL, mat_outline=mat_out, parent=shelf_piv)

    # Wall Clock
    add_cyl("Kost_WallClock", m_iron_dark, col_l2, (-0.84, 1.468, 2.02), (math.pi * 0.5, 0.0, 0.0), r=0.145, d=0.036, seg=24, outline=OL_PROP, mat_outline=mat_out)
    add_cyl("Kost_ClockFace", m_paper, col_l2, (-0.84, 1.448, 2.02), (math.pi * 0.5, 0.0, 0.0), r=0.122, d=0.008, seg=24)
    for ti in range(12):
        ta = ti * (math.pi / 6.0)
        tl = 0.020 if ti % 3 == 0 else 0.011
        add_box(f"Kost_ClockTick_{ti}", m_iron_dark, col_l2, (-0.84 + math.sin(ta) * 0.102, 1.442, 2.02 + math.cos(ta) * 0.102), (0.0, ta, 0.0), size=(0.006, 0.004, tl))
    add_box("Kost_ClockHandH", m_iron_dark, col_l2, (-0.875, 1.438, 2.04), (0.0, 0.9, 0.0), size=(0.072, 0.006, 0.011))
    add_box("Kost_ClockHandM", m_red_alert, col_l2, (-0.84, 1.436, 2.065), size=(0.006, 0.006, 0.095))
    add_sphere("Kost_ClockPin", m_brass, col_l2, (-0.84, 1.434, 2.02), r=0.009)

    # Gantungan baju dinding Barat kamar
    hook_piv = bpy.data.objects.new("Kost_WallHooks_Piv", None)
    hook_piv.location = (-1.43, 0.42, 1.56)
    move_to_col(hook_piv, col_l2)
    add_box("WallHooks_Bar", m_wood_door, col_l2, (0.0, 0.0, 0.0), size=(0.022, 0.46, 0.068), bevel=0.004, outline=OL_PROP, mat_outline=mat_out, parent=hook_piv)
    for hy in [-0.16, 0.0, 0.16]:
        add_cyl(f"WallHooks_Peg_{hy:+.2f}", m_chrome, col_l2, (0.032, hy, 0.0), (0.0, 1.25, 0.0), r=0.007, d=0.055, seg=8, parent=hook_piv)
    m_tote = make_stylized_mat("Mat_Kost_ToteBag", "#E7DAC1", tex_kind="fabric_crumpled", hex_alt="#C7B695")
    add_box("WallHooks_ToteBody", m_tote, col_l2, (0.055, 0.16, -0.34), (0.04, 0.06, 0.0), size=(0.06, 0.24, 0.28), bevel=0.014, outline=OL_PROP, mat_outline=mat_out, parent=hook_piv)
    add_curve_tube("WallHooks_ToteStrap", [(0.048, 0.09, -0.20), (0.042, 0.16, 0.01), (0.048, 0.23, -0.20)], 0.008, m_tote, col_l2, parent=hook_piv)
    m_jacket = make_stylized_mat("Mat_Kost_Jacket", "#334155", tex_kind="fabric_crumpled", hex_alt="#1E293B")
    add_box("WallHooks_Jacket", m_jacket, col_l2, (0.062, -0.16, -0.28), (-0.06, 0.08, 0.0), size=(0.085, 0.22, 0.48), bevel=0.026, outline=OL_PROP, mat_outline=mat_out, parent=hook_piv)

    _add_wall_outlet("Kost_SwitchDoor", col_l2, (-1.432, -0.28, 1.32), 0.0, m_plastic_white, m_iron_dark, mat_out, has_switch=True)
    _add_wall_outlet("Kost_OutletBed", col_l2, (1.432, -1.32, 0.34), math.pi, m_plastic_white, m_iron_dark, mat_out, has_switch=False)

    # Galon air mineral + pompa elektrik + Keranjang cucian berongga bersih
    m_gallon = make_stylized_mat("Mat_Kost_Gallon", "#38BDF8", tex_kind="plain_noise", hex_alt="#0284C7", glossy=True, gloss_strength=0.30)
    add_cyl("Kost_Gallon", m_gallon, col_l2, (-1.22, 0.26, 0.19), r=0.135, d=0.38, seg=20, outline=OL_PROP, mat_outline=mat_out)
    for gz in [0.12, 0.24]:
        add_torus(f"Kost_GallonRib_{int(gz * 100)}", m_gallon, col_l2, (-1.22, 0.26, gz), maj=0.136, min_r=0.006, seg=20)
    add_cyl("Kost_GallonShoulder", m_gallon, col_l2, (-1.22, 0.26, 0.425), r=0.135, r2=0.042, d=0.09, seg=20, outline=OL_PROP * 0.85, mat_outline=mat_out)
    add_cyl("Kost_GallonNeck", m_gallon, col_l2, (-1.22, 0.26, 0.495), r=0.038, d=0.055, seg=14)
    add_cyl("Kost_GallonPump", m_plastic_white, col_l2, (-1.22, 0.26, 0.565), r=0.036, d=0.11, seg=14, outline=OL_SMALL, mat_outline=mat_out)
    add_curve_tube("Kost_GallonSpout", [(-1.22, 0.26, 0.595), (-1.15, 0.26, 0.625), (-1.11, 0.26, 0.575)], 0.006, m_chrome, col_l2)

    _add_hollow_vessel("Kost_LaundryBasket", m_plastic_grey, col_l2, (-1.18, -0.14, 0.0), r_bot=0.155, r_top=0.200, height=0.42, wall=0.011, rim_flare=0.012, seg=20, outline=OL_PROP, mat_outline=mat_out)
    # Tumpukan baju pas di dalam rongga keranjang (tidak menembus sisi)
    add_sphere("Kost_LaundryClothes_A", m_blanket, col_l2, (-1.18, -0.14, 0.385), (0.15, 0.1, 0.4), scale=(0.155, 0.145, 0.085), seg=12, rings=8)
    add_sphere("Kost_LaundryClothes_B", make_stylized_mat("Mat_Kost_ClothRed", "#B91C1C", tex_kind="fabric_crumpled"), col_l2, (-1.14, -0.18, 0.435), (-0.1, 0.2, 0.0), scale=(0.105, 0.095, 0.068), seg=10, rings=6)

    # Cluster B (Parapet Barat Lorong): Rak Sepatu Lebih Lebar (0.86m) + Sepatu Rapi Anti-Clipping
    rack_piv = bpy.data.objects.new("Kost_ShoeRack_Pivot", None)
    rack_piv.location = (-3.02, -0.45, 0.0)
    move_to_col(rack_piv, col_l2)
    m_rack = make_stylized_mat("Mat_Kost_RackBlue", "#3B82F6", tex_kind="plain_noise", hex_alt="#1D4ED8")
    m_rack_pipe = make_stylized_mat("Mat_Kost_RackPipe", "#CBD5E1", tex_kind="metal_brushed", glossy=True, gloss_strength=0.28)
    m_shoe_sole = make_stylized_mat("Mat_Kost_ShoeSole", "#F1F5F9", tex_kind="plain_noise", hex_alt="#CBD5E1")
    m_shoe_lining = make_stylized_mat("Mat_Kost_ShoeLining", "#1E293B", tex_kind="fabric_crumpled")

    for rx in [-0.14, 0.14]:
        for ry in [-0.43, 0.43]:
            add_cyl(f"ShoeRack_Post_{rx:+.2f}_{ry:+.2f}", m_rack, col_l2, (rx, ry, 0.39), r=0.014, d=0.78, seg=10, outline=OL_FURN * 0.75, mat_outline=mat_out, parent=rack_piv)
            add_cyl(f"ShoeRack_Cap_{rx:+.2f}_{ry:+.2f}", m_iron_dark, col_l2, (rx, ry, 0.785), r=0.017, d=0.018, seg=10, parent=rack_piv)
    for tz in [0.12, 0.40, 0.68]:
        for ry in [-0.43, 0.43]:
            add_box(f"ShoeRack_EndBar_{int(tz * 100)}_{ry:+.2f}", m_rack, col_l2, (0.0, ry, tz), size=(0.30, 0.024, 0.026), bevel=0.004, outline=OL_PROP * 0.85, mat_outline=mat_out, parent=rack_piv)
        for px in [-0.095, 0.0, 0.095]:
            add_cyl(f"ShoeRack_Rail_{int(tz * 100)}_{px:+.3f}", m_rack_pipe, col_l2, (px, 0.0, tz), (math.pi * 0.5, 0.0, 0.0), r=0.0085, d=0.86, seg=8, parent=rack_piv)

    shoe_pal = ["#DC2626", "#2563EB", "#1E293B", "#D97706", "#E2E8F0"]
    shoe_mats = [make_stylized_mat(f"Mat_Kost_Shoe_{i}", hex_c, tex_kind="fabric_crumpled") for i, hex_c in enumerate(shoe_pal)]
    rng = random.Random(27)
    # 3 pasang per tingkat, duduk persis di atas pipa (tz + 0.009), spasi lega tanpa tabrak tiang!
    for s_idx, (sz, sy, rot_d, col_i) in enumerate([
        (0.129, -0.27, 4, 0), (0.129, 0.00, -3, 1), (0.129, 0.27, 5, 2),
        (0.409, -0.27, -4, 3), (0.409, 0.00, 3, 4), (0.409, 0.27, -5, 0),
        (0.689, -0.27, 3, 2), (0.689, 0.00, -4, 1), (0.689, 0.27, 4, 3),
    ]):
        rz = math.radians(rot_d)
        _add_sneaker(f"Kost_ShoeL_{s_idx}", col_l2, rack_piv, (0.0, sy - 0.048, sz), rz, shoe_mats[col_i], m_shoe_sole, m_shoe_lining, m_paper, mat_out, OL_SMALL, scale=0.84)
        _add_sneaker(f"Kost_ShoeR_{s_idx}", col_l2, rack_piv, (0.0, sy + 0.048, sz), rz + 0.05, shoe_mats[col_i], m_shoe_sole, m_shoe_lining, m_paper, mat_out, OL_SMALL, scale=0.84)

    # Cluster C (Parapet Barat Lorong): Ember Berongga Bersih + Gagang Menempel Rapat + Gayung Aman + Keran + Tanaman
    m_bucket_orange = make_stylized_mat("Mat_Kost_BucketOrange", "#EA580C", tex_kind="plain_noise", hex_alt="#9A3412", glossy=True, gloss_strength=0.18)
    m_bucket_teal = make_stylized_mat("Mat_Kost_BucketTeal", "#0D9488", tex_kind="plain_noise", hex_alt="#115E59", glossy=True, gloss_strength=0.18)

    _add_hollow_vessel("Kost_Bucket_Main", m_bucket_orange, col_l2, (-3.02, -1.55, 0.0), r_bot=0.128, r_top=0.172, height=0.33, wall=0.009, rim_flare=0.010, seg=24, outline=OL_PROP, mat_outline=mat_out)
    add_cyl("Kost_Bucket_Water", m_water_puddle, col_l2, (-3.02, -1.55, 0.265), r=0.152, d=0.010, seg=20)
    add_torus("Kost_Bucket_Ripple", m_glass, col_l2, (-3.06, -1.55, 0.272), maj=0.040, min_r=0.0028, seg=14)
    # Gagang kawat ember menyandar mengikuti kontur bodi luar ember (+X)
    add_curve_tube(
        "Kost_Bucket_Handle",
        [(-3.02, -1.375, 0.308), (-2.885, -1.43, 0.245), (-2.845, -1.55, 0.215), (-2.885, -1.67, 0.245), (-3.02, -1.725, 0.308)],
        0.0042,
        m_chrome,
        col_l2,
    )

    _add_hollow_vessel("Kost_Bucket_Small", m_bucket_teal, col_l2, (-2.96, -1.98, 0.0), r_bot=0.102, r_top=0.135, height=0.24, wall=0.0085, rim_flare=0.009, seg=22, outline=OL_PROP, mat_outline=mat_out)
    # Gayung duduk di tepi ember kecil dengan gagang mengarah ke -Y (jauh dari ember oranye!)
    gayung_piv = bpy.data.objects.new("Kost_Gayung_Piv", None)
    gayung_piv.location = (-2.96, -1.98, 0.236)
    gayung_piv.rotation_euler = (0.12, -0.06, -1.85)
    move_to_col(gayung_piv, col_l2)
    _add_hollow_vessel("Kost_Gayung", m_bucket_orange, col_l2, (0.0, 0.0, 0.0), r_bot=0.050, r_top=0.062, height=0.092, wall=0.006, rim_flare=0.004, seg=18, outline=OL_SMALL, mat_outline=mat_out, parent=gayung_piv)
    add_box("Kost_GayungHandle", m_bucket_orange, col_l2, (0.112, 0.0, 0.074), (0.0, -0.08, 0.0), size=(0.130, 0.020, 0.011), bevel=0.003, outline=OL_SMALL, mat_outline=mat_out, parent=gayung_piv)

    # Keran bocor realistis
    add_cyl("Kost_FaucetFlange", m_chrome, col_l2, (-3.22, -1.55, 0.58), (0.0, math.pi * 0.5, 0.0), r=0.032, d=0.018, seg=14)
    add_cyl("Kost_FaucetPipe", m_chrome, col_l2, (-3.15, -1.55, 0.58), (0.0, math.pi * 0.5, 0.0), r=0.015, d=0.15, seg=12, outline=OL_SMALL, mat_outline=mat_out)
    add_cyl("Kost_FaucetValveStem", m_chrome, col_l2, (-3.13, -1.55, 0.612), r=0.012, d=0.045, seg=10)
    add_box("Kost_FaucetHandle", m_red_alert, col_l2, (-3.13, -1.55, 0.638), (0.0, 0.0, 0.35), size=(0.068, 0.016, 0.012), bevel=0.003, outline=OL_SMALL * 0.8, mat_outline=mat_out)
    add_cyl("Kost_FaucetSpout", m_chrome, col_l2, (-3.08, -1.55, 0.55), r=0.013, d=0.055, seg=10)
    add_sphere("Kost_WaterDrop", m_glass, col_dyn, (-3.08, -1.55, 0.44), scale=(0.013, 0.013, 0.022), seg=10)

    _add_tropical_potted_plant(
        "Kost_Corridor_",
        (-3.04, 1.35, 0.0),
        col_l2,
        make_stylized_mat("Mat_Kost_Pot", "#B45309", tex_kind="ceramic_tile", hex_alt="#92400E"),
        m_soil,
        make_stylized_mat("Mat_Kost_Leaf1", "#1F7A45", tex_kind="foliage", hex_alt="#14532D"),
        make_stylized_mat("Mat_Kost_Leaf2", "#34B368", tex_kind="foliage", hex_alt="#16A34A"),
        mat_out,
        OL_PROP,
        seed=7,
    )

    # Cluster D (Overhead Jemuran Gantung — outline halus)
    add_cable_catenary("Kost_Clothesline_1", (-3.18, -1.2, 2.36), (-1.56, 1.8, 2.36), 0.12, 0.005, m_iron_dark, col_l2)
    add_cable_catenary("Kost_Clothesline_2", (-3.18, 1.2, 2.38), (-1.56, 3.9, 2.38), 0.12, 0.005, m_iron_dark, col_l2)
    hang_specs = [
        (0.24, "tshirt", "#DC2626", "#FDE047"),
        (0.46, "towel", "#F59E0B", "#FEF3C7"),
        (0.68, "pants", "#2563EB", "#EF4444"),
        (0.85, "tshirt", "#10B981", "#F8FAFC"),
    ]
    for hi, (t, kind, c_hex, acc_hex) in enumerate(hang_specs):
        hx = -3.18 + t * (-1.56 - (-3.18))
        hy = -1.2 + t * (1.8 - (-1.2))
        hz = 2.36 - 0.12 * 4.0 * t * (1.0 - t)
        hm = make_stylized_mat(f"Mat_Kost_ClothHang_{hi}", c_hex, tex_kind="fabric_crumpled")
        hpin = make_stylized_mat(f"Mat_Kost_Pin_{hi}", acc_hex, tex_kind="plain_noise")
        cloth_piv = bpy.data.objects.new(f"Kost_HangCloth_{hi}", None)
        cloth_piv.location = (hx, hy, hz)
        line_yaw = math.atan2(3.0, 1.62) - math.pi * 0.5
        cloth_piv.rotation_euler = (math.radians(rng.uniform(-3.0, 3.0)), 0.0, line_yaw + math.radians(rng.uniform(-10.0, 10.0)))
        move_to_col(cloth_piv, col_dyn)
        if kind == "tshirt":
            _add_hanging_tshirt(f"Kost_ClothItem_{hi}", col_dyn, cloth_piv, hm, m_chrome, hpin, mat_out, OL_PROP)
        elif kind == "towel":
            _add_hanging_towel(f"Kost_ClothItem_{hi}", col_dyn, cloth_piv, hm, hpin, m_red_alert, mat_out, OL_PROP)
        else:
            _add_hanging_pants(f"Kost_ClothItem_{hi}", col_dyn, cloth_piv, hm, hpin, mat_out, OL_PROP)

    for hi2, (t2, c_hex) in enumerate([(0.34, "#E2E8F0"), (0.68, "#EC4899")]):
        hx = -3.18 + t2 * (-1.56 - (-3.18))
        hy = 1.2 + t2 * (3.9 - 1.2)
        hz = 2.38 - 0.12 * 4.0 * t2 * (1.0 - t2)
        hm2 = make_stylized_mat(f"Mat_Kost_ClothBack_{hi2}", c_hex, tex_kind="fabric_crumpled")
        piv2 = bpy.data.objects.new(f"Kost_HangClothBack_{hi2}", None)
        piv2.location = (hx, hy, hz)
        piv2.rotation_euler = (0.0, 0.0, math.atan2(2.7, 1.62) - math.pi * 0.5)
        move_to_col(piv2, col_dyn)
        _add_hanging_tshirt(f"Kost_ClothBackItem_{hi2}", col_dyn, piv2, hm2, m_chrome, m_red_alert, mat_out, OL_PROP * 0.85)

    # Cluster E: Meteran Listrik Token (kWh) + Keset Pintu
    for mi, my in enumerate([-1.42, 1.02, 3.22]):
        mpiv = bpy.data.objects.new(f"Kost_KwhMeter_{mi}", None)
        mpiv.location = (-1.58, my, 1.82)
        move_to_col(mpiv, col_l2)
        add_box(f"Kwh_Body_{mi}", m_plastic_white, col_l2, (-0.035, 0.0, 0.0), size=(0.075, 0.135, 0.215), bevel=0.006, outline=OL_SMALL, mat_outline=mat_out, parent=mpiv)
        add_box(f"Kwh_Lcd_{mi}", m_lcd_green, col_l2, (-0.074, 0.0, 0.045), size=(0.006, 0.082, 0.036), parent=mpiv)
        add_box(f"Kwh_Keypad_{mi}", m_iron_dark, col_l2, (-0.074, 0.0, -0.025), size=(0.006, 0.072, 0.068), parent=mpiv)
        add_cyl(f"Kwh_Conduit_{mi}", m_plastic_grey, col_l2, (-0.015, 0.0, 0.52), r=0.011, d=0.95, seg=8, parent=mpiv)

    mat_colors = ["#991B1B", "#1E40AF", "#0F766E", "#92400E"]
    for di, dy in enumerate([3.75, 1.55, -0.85, -2.95]):
        dm = make_stylized_mat(f"Mat_Kost_Doormat_{di}", mat_colors[di], tex_kind="fabric_crumpled", hex_alt="#D6D3D1", tex_scale=8.0, tex_mix=0.40)
        add_box(f"Kost_Doormat_{di}", dm, col_l2, (-1.84, dy, 0.007), (0.0, 0.0, rng.uniform(-0.04, 0.04)), size=(0.36, 0.58, 0.014), bevel=0.005, outline=OL_SMALL * 0.8, mat_outline=mat_out)

    # ================================================================
    # 4. L3_MICROCLUTTER — Cat Mengelupas Tipis, Genangan Tunggal, Sandal, Struk, Kabel Roll
    # ================================================================
    # Bercak cat super tipis menempel rata di permukaan tembok (bebas tabrak rak sepatu!)
    peel_spots = [
        (-1.43, 1.477, 0.22, 0.24, 0.003, 0.28, "Y"),
        (1.42, 1.477, 0.20, 0.26, 0.003, 0.26, "Y"),
        (-1.438, 0.48, 0.18, 0.003, 0.30, 0.24, "X+"),
        (-3.228, -1.55, 0.24, 0.003, 0.42, 0.34, "X-"),
    ]
    for pi, (px, py, pz, sx, sy, sz, axis) in enumerate(peel_spots):
        add_box(f"Kost_DampPatch_{pi}", m_wall_damp, col_l3, (px, py, pz), size=(sx if "X" in axis else sx * 1.32, sy if axis == "Y" else sy * 1.32, sz * 1.24))
        ox = 0.002 if axis == "X-" else (-0.002 if axis == "X+" else 0.0)
        oy = -0.002 if axis == "Y" else 0.0
        add_box(f"Kost_PeelPatch_{pi}", m_wall_peel, col_l3, (px + ox, py + oy, pz - 0.015), size=(sx, sy, sz))

    # Genangan air organik tunggal di bawah keran bocor (bebas z-fighting)
    _add_puddle_mesh("Kost_LeakyPuddle", m_water_puddle, col_l3, (-2.88, -1.56, 0.0015), r=0.29, seg=30, seed=11)

    # Sandal jepit tercecer dekat Pintu 02
    m_sandal_top = make_stylized_mat("Mat_Kost_StraySandal", "#0284C7", tex_kind="plain_noise")
    m_sandal_base = make_stylized_mat("Mat_Kost_StraySandalBase", "#F8FAFC", tex_kind="plain_noise")
    _add_flipflop("Kost_StraySandal_A", col_l3, None, (-1.78, 1.62, 0.0), 0.45, m_sandal_base, m_sandal_top, m_sandal_top, mat_out, OL_SMALL * 0.7)
    _add_flipflop("Kost_StraySandal_B", col_l3, None, (-1.92, 1.84, 0.0), -0.38, m_sandal_base, m_sandal_top, m_sandal_top, mat_out, OL_SMALL * 0.7)

    for ci, (cx, cy) in enumerate([(0.42, -0.95), (0.58, -1.18), (0.28, -0.72), (-1.92, -0.55)]):
        add_sphere(f"Kost_CrumpledPaper_{ci}", m_paper, col_l3, (cx, cy, 0.020), (ci * 0.7, ci * 0.4, ci), scale=(0.026, 0.020, 0.017), seg=7, rings=5)
    for fi, (fx, fy, fang) in enumerate([(-2.62, -0.05, 0.8), (-2.38, 1.12, -0.5)]):
        add_box(f"Kost_FallenPin_{fi}", m_red_alert if fi == 0 else m_sandal_top, col_l3, (fx, fy, 0.008), (0.0, 0.0, fang), size=(0.014, 0.044, 0.014), bevel=0.002)

    # Stopkontak ekstensi lantai
    add_box("Kost_PowerStrip", m_plastic_white, col_l3, strip_loc, (0.0, 0.0, 0.22), size=(0.062, 0.22, 0.032), bevel=0.005, outline=OL_SMALL * 0.75, mat_outline=mat_out)
    add_box("Kost_PowerStripSw", m_red_alert, col_l3, (strip_loc[0] - 0.015, strip_loc[1] - 0.072, 0.034), (0.0, 0.0, 0.22), size=(0.020, 0.026, 0.008))
    for si, sy_off in enumerate([-0.025, 0.022, 0.068]):
        add_cyl(f"Kost_PowerHole_{si}", m_iron_dark, col_l3, (strip_loc[0] - math.sin(0.22) * sy_off, strip_loc[1] + math.cos(0.22) * sy_off, 0.033), r=0.016, d=0.004, seg=12)
    add_cable_catenary("Kost_FloorCord", (strip_loc[0] + 0.02, strip_loc[1] - 0.10, 0.018), (1.42, -1.32, 0.34), 0.05, 0.0055, m_iron_dark, col_l3)

    return dict(
        root_col=root_col,
        subcols=cols,
        sun=sun_obj,
        door_pivot=bima_door_piv,
        fan_blade_pivot=blade_piv,
        anchors=dict(
            bima_bed=(0.45, 0.85, 0.0),
            bima_desk=(0.25, -0.55, 0.0),
            lorong_bima=(-2.25, -0.78, 0.0),
            lorong_ratna=(-2.10, 0.55, 0.0),
        ),
    )