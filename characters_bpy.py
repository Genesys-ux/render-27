"""
Senin 1% — Reusable 2.5D Character Builder & Turnaround Renderer (Blender 4.2+ EEVEE / Cycles)

Menyediakan `CHARACTER_PRESETS` (6 karakter untuk animasi "Senin 1%":
5 karakter utama dari brief + 1 preset NPC karyawan kantor `raka_npc`)
serta fungsi `build_character(...)` yang dapat diimpor langsung oleh skrip scene 3D
atau dijalankan headless untuk menghasilkan file `.blend`, turnaround sheet, lineup skala,
dan grid evaluasi 2x3.

Jalankan:
    blender --background --python characters_bpy.py -- --mode all
"""

import argparse
import json
import math
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# ====================================================================
# 1. PRESET KARAKTER "SENIN 1%" (IDENTIK DENGAN character_generator.html)
# ====================================================================
CHARACTER_PRESETS = {
    "bima": {
        "displayName": "Bima (Protagonis, 26 th, 168 cm)",
        "heightCm": 168,
        "bodyWidth": 0.90,
        "skinColor": "#CFA07C",
        "hair": "messy_bima",
        "hairColor": "#181A20",
        "expr": "tired_polite",
        "pose": "slouched_tired",
        "outfit": "shirt_chino",
        "primaryColor": "#9EB7CE",
        "secondaryColor": "#272D38",
        "accentColor": "#17191E",
        "headgear": "none",
        "handprop": "none",
        "backprop": "backpack_full",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
    "bu_ratna": {
        "displayName": "Bu Ratna (Ibu Kost, 55 th, 156 cm)",
        "heightCm": 156,
        "bodyWidth": 1.14,
        "skinColor": "#C28860",
        "hair": "cepol_jepit",
        "hairColor": "#242224",
        "expr": "stern_talk",
        "pose": "akimbo",
        "outfit": "daster_floral",
        "primaryColor": "#C43D2B",
        "secondaryColor": "#8B261D",
        "accentColor": "#E6A728",
        "headgear": "reading_glasses",
        "handprop": "kost_notebook",
        "backprop": "none",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
    "pak_hendra": {
        "displayName": "Pak Hendra (Bos Kantor, 45 th, 178 cm)",
        "heightCm": 178,
        "bodyWidth": 1.04,
        "skinColor": "#D29D74",
        "hair": "slick_back_uban",
        "hairColor": "#1D2028",
        "expr": "boss_smile",
        "pose": "confident_wide",
        "outfit": "office_vest_lanyard",
        "primaryColor": "#6C7686",
        "secondaryColor": "#1E2D4A",
        "accentColor": "#D8E0EB",
        "headgear": "none",
        "handprop": "folder_stack",
        "backprop": "none",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
    "dina": {
        "displayName": "Dina (Rekan Kerja, 25 th, 154 cm)",
        "heightCm": 154,
        "bodyWidth": 0.88,
        "skinColor": "#E0B28D",
        "hair": "bob_poni",
        "hairColor": "#2B1E1A",
        "expr": "hyper_sparkle",
        "pose": "eager_lean",
        "outfit": "pastel_blazer",
        "primaryColor": "#F6D96B",
        "secondaryColor": "#8AE0C8",
        "accentColor": "#FAFBFD",
        "headgear": "glasses_big",
        "handprop": "coffee_tumbler",
        "backprop": "none",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
    "mas_agung": {
        "displayName": "Mas Agung (Penjual Kopi, 32 th, 170 cm)",
        "heightCm": 170,
        "bodyWidth": 1.08,
        "skinColor": "#BA835A",
        "hair": "short_neat",
        "hairColor": "#1B1C20",
        "expr": "warm_mustache",
        "pose": "hold_item",
        "outfit": "warkop_apron",
        "primaryColor": "#2F4534",
        "secondaryColor": "#7C4F2E",
        "accentColor": "#EADBC2",
        "headgear": "none",
        "handprop": "kopi_gelas",
        "backprop": "none",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
    "raka_npc": {
        "displayName": "Raka (Karyawan NPC, 27 th, 166 cm)",
        "heightCm": 166,
        "bodyWidth": 0.96,
        "skinColor": "#CCA07A",
        "hair": "classic",
        "hairColor": "#221F1D",
        "expr": "calm_kind",
        "pose": "relaxed",
        "outfit": "office_casual",
        "primaryColor": "#5C6D7E",
        "secondaryColor": "#252A34",
        "accentColor": "#D99B38",
        "headgear": "none",
        "handprop": "paper_coffee",
        "backprop": "none",
        "bg": "studio",
        "outlineScale": 1.0,
        "lightAngle": -34,
    },
}

CAST_ORDER = ["bima", "bu_ratna", "pak_hendra", "dina", "mas_agung", "raka_npc"]

Z_HEAD, HEAD_RX, HEAD_RY, HEAD_RZ = 1.400, 0.348, 0.342, 0.296
Z_TORSO, TORSO_RX, TORSO_RY, TORSO_HZ = 0.855, 0.214, 0.212, 0.285

# ====================================================================
# 1B. BULLETPROOF 2.5D OUTLINE CONSTANTS & HELPERS (SHARED BY SCENES)
# ====================================================================
HEAD_OUTLINE_THICKNESS = 0.030
HEAD_OUTLINE_MIN_FACTOR = 0.76
HAIR_OUTLINE_THICKNESS = 0.028
HAIR_OUTLINE_MIN_FACTOR = 0.78
TORSO_OUTLINE_BASE = 0.017
TORSO_OUTLINE_VAR = 0.012

def compute_head_ink_weight(co):
    """Variable-width ink weight for NG_Head with >=0.74 floor on all 3/4 face/cheek/chin edges."""
    nz = max(-1.0, min(1.0, (co.z - Z_HEAD) / HEAD_RZ))
    ang = math.atan2(co.y, co.x)
    w = max(
        0.74,
        min(
            1.0,
            0.42
            + 0.62 * (((1.0 - nz) * 0.5) ** 1.15)
            + (0.09 * math.sin(2.0 * ang + 0.5) + 0.06 * math.cos(3.0 * ang - 0.3))
            * (0.4 + 0.6 * (1.0 - abs(nz))),
        ),
    )
    # Fade strictly deep inside hair-covered upper-back scalp (never touches temples/cheeks/3-4 edges!)
    if nz > 0.58 and co.y > 0.08:
        scalp_fade = max(0.0, 1.0 - (nz - 0.58) / 0.22) * max(0.0, 1.0 - (co.y - 0.08) / 0.14)
        w *= max(0.0, min(1.0, scalp_fade))
    return w

def compute_hair_ink_weight(co, ring_idx, h_nu):
    """Variable-width ink weight for NG_Hair with >=0.42 floor so 3/4 hair silhouette never breaks."""
    if ring_idx < 2:
        return 0.0
    ht = max(0.0, 1.0 - max(0.0, (co.z - Z_HEAD) / HEAD_RZ - 0.18) * 0.65)
    ang = math.atan2(co.y, co.x)
    bw_ink = 0.10 * math.sin(2 * ang + 0.8) + 0.06 * math.cos(4 * ang)
    ef = min(1.0, max(0.0, (ring_idx - 2) - 0.5) / 3.5)
    return max(0.0, min(1.0, ef * max(0.62, 0.62 + 0.36 * ht + bw_ink)))

def compute_torso_outline_offset(co, normal, body_w=1.0):
    """
    Bulletproof torso outline extrusion:
    - Minimum floor w>=0.62 -> >=0.045m radial thickness at shoulders (clears all <=0.012m outfit bands).
    - NEVER tapers X/Y radially at shoulders; only clamps Z at the very top pole (sz>0.80) so chin never pokes.
    """
    sz = max(-1.0, min(1.0, (co.z - Z_TORSO) / TORSO_HZ))
    ang = math.atan2(co.y, co.x)
    w = max(
        0.68,
        min(
            1.0,
            0.68
            + 0.56 * (((1.0 - sz) * 0.5) ** 1.15)
            + (0.09 * math.sin(2.0 * ang - 0.4) + 0.06 * math.cos(3.0 * ang))
            * (0.35 + 0.65 * (1.0 - abs(sz))),
        ),
    )
    radial_thick = TORSO_OUTLINE_BASE + TORSO_OUTLINE_VAR * w
    z_taper = 1.0 if sz <= 0.80 else max(0.12, 1.0 - (sz - 0.80) / 0.20)
    return Vector((
        co.x + normal.x * radial_thick,
        co.y + normal.y * radial_thick,
        co.z + normal.z * radial_thick * z_taper,
    ))

# ====================================================================
# 2. COLOR & SHADER HELPERS
# ====================================================================
def hex_to_rgb01(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

def hex_to_linear(h):
    return tuple(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92 for c in hex_to_rgb01(h))

def shift_hex(h, factor, cool=0.0):
    r, g, b = hex_to_rgb01(h)
    cl = lambda v: max(0, min(255, int(round(v * 255))))
    return "#{:02x}{:02x}{:02x}".format(cl(r * factor - cool * 0.04), cl(g * factor - cool * 0.01), cl(b * factor + cool * 0.05))

def lift_hex(h, mix_w):
    r, g, b = hex_to_rgb01(h)
    cl = lambda v: max(0, min(255, int(round(v * 255))))
    return "#{:02x}{:02x}{:02x}".format(cl(r + (1 - r) * mix_w), cl(g + (1 - g) * mix_w), cl(b + (1 - b) * mix_w))

def make_flat_mat(name, hex_color, backface_cull=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.roughness = 1.0
    mat.specular_intensity = 0.0
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    emit = n.new("ShaderNodeEmission")
    lin = (*hex_to_linear(hex_color), 1.0)
    emit.inputs["Color"].default_value = lin
    emit.inputs["Strength"].default_value = 1.0
    mat.use_backface_culling = backface_cull
    if backface_cull:
        if hasattr(mat, "use_backface_culling_shadow"):
            mat.use_backface_culling_shadow = True
        l.new(emit.outputs["Emission"], out.inputs["Surface"])
    else:
        lp = n.new("ShaderNodeLightPath")
        pbsdf = n.new("ShaderNodeBsdfPrincipled")
        pbsdf.inputs["Base Color"].default_value = lin
        pbsdf.inputs["Roughness"].default_value = 1.0
        if "Specular IOR Level" in pbsdf.inputs:
            pbsdf.inputs["Specular IOR Level"].default_value = 0.0
        if "Metallic" in pbsdf.inputs:
            pbsdf.inputs["Metallic"].default_value = 0.0
        mix_sh = n.new("ShaderNodeMixShader")
        l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
        l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
        l.new(emit.outputs["Emission"], mix_sh.inputs[2])
        l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat

def make_holdout_mat(name, backface_cull=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    l.new(n.new("ShaderNodeHoldout").outputs["Holdout"], n.new("ShaderNodeOutputMaterial").inputs["Surface"])
    mat.use_backface_culling = backface_cull
    return mat

def make_crisp_cel_mat(
    name,
    hex_mid,
    hex_shadow=None,
    hex_highlight=None,
    shadow_cut=0.30,
    shadow_soft=0.0,
    hi_cut=0.78,
    hi_soft=0.0,
    spec_roughness=1.0,
    spec_cut=0.24,
    use_glossy_hi=False,
    no_hi=True,
    isolated_2d=True,
    key_cam_dir=(-0.42, 0.48, 0.77),
    env_light_mix=0.0,
):
    """Hard 2-tone CONSTANT cel-shader (solid base + 1 solid shadow), Specular=0, Roughness=1.0."""
    if hex_shadow is None:
        hex_shadow = shift_hex(hex_mid, 0.62, 0.45)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.roughness = 1.0
    mat.specular_intensity = 0.0
    mat["char_cel_25d"] = bool(isolated_2d)

    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    diff = n.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    if "Roughness" in diff.inputs:
        diff.inputs["Roughness"].default_value = 1.0
    s2rgb = n.new("ShaderNodeShaderToRGB")
    bw = n.new("ShaderNodeRGBToBW")
    l.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
    l.new(s2rgb.outputs["Color"], bw.inputs["Color"])

    geo = n.new("ShaderNodeNewGeometry")
    vtrans = n.new("ShaderNodeVectorTransform")
    vtrans.vector_type = "NORMAL"
    vtrans.convert_from = "WORLD"
    vtrans.convert_to = "CAMERA"
    l.new(geo.outputs["Normal"], vtrans.inputs["Vector"])

    kd = Vector(key_cam_dir).normalized()
    dot_n = n.new("ShaderNodeVectorMath")
    dot_n.operation = "DOT_PRODUCT"
    dot_n.inputs[1].default_value = (kd.x, kd.y, kd.z)
    l.new(vtrans.outputs["Vector"], dot_n.inputs[0])

    iso_ndl = n.new("ShaderNodeMath")
    iso_ndl.operation = "MAXIMUM"
    iso_ndl.inputs[1].default_value = 0.0
    l.new(dot_n.outputs["Value"], iso_ndl.inputs[0])

    fac_mix = n.new("ShaderNodeMix")
    fac_mix.data_type = "FLOAT"
    fac_mix.clamp_factor = True
    fac_mix.inputs[0].default_value = float(env_light_mix if isolated_2d else 1.0)
    l.new(iso_ndl.outputs["Value"], fac_mix.inputs[2])
    l.new(bw.outputs["Val"], fac_mix.inputs[3])

    ramp = n.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.interpolation = "CONSTANT"
    cut_pos = max(0.02, min(0.95, float(shadow_cut)))
    cr.elements[0].position = 0.0
    cr.elements[0].color = (*hex_to_linear(hex_shadow), 1.0)
    cr.elements[1].position = cut_pos
    cr.elements[1].color = (*hex_to_linear(hex_mid), 1.0)
    l.new(fac_mix.outputs[0], ramp.inputs["Fac"])

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    l.new(ramp.outputs["Color"], emit.inputs["Color"])

    pbsdf = n.new("ShaderNodeBsdfPrincipled")
    pbsdf.inputs["Base Color"].default_value = (*hex_to_linear(hex_mid), 1.0)
    pbsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in pbsdf.inputs:
        pbsdf.inputs["Specular IOR Level"].default_value = 0.0
    if "Metallic" in pbsdf.inputs:
        pbsdf.inputs["Metallic"].default_value = 0.0

    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    l.new(pbsdf.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat

def make_detailed_hair_mat(name, base_hex):
    """Flat 2-tone CONSTANT cel-shaded 2D illustration hair material."""
    r, g, b = hex_to_rgb01(base_hex)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 0.04:
        mid_hex = lift_hex(base_hex, 0.07)
        shad_hex = "#0F1117"
    else:
        mid_hex = base_hex
        shad_hex = shift_hex(base_hex, 0.56, 0.15)
    return make_crisp_cel_mat(
        name,
        mid_hex,
        hex_shadow=shad_hex,
        shadow_cut=0.30,
        isolated_2d=True,
    )

def setup_character_light_linking(scene, col_cast, col_lights=None, angle_deg=-34):
    """Isolate character cast with a dedicated Char_Key_Sun + Blender 4.0+ light linking."""
    col_lights = col_lights or scene.collection
    sun_obj = bpy.data.objects.get("Char_Key_Sun")
    if sun_obj is None:
        ld = bpy.data.lights.new("Char_Key_Sun", type="SUN")
        ld.energy = 3.1416
        ld.angle = math.radians(0.6)
        ld.color = (1.0, 1.0, 1.0)
        ld.use_shadow = False
        sun_obj = bpy.data.objects.new("Char_Key_Sun", ld)
        sun_obj.rotation_euler = (math.radians(52.0), math.radians(6.0), math.radians(angle_deg))
        move_to_col(sun_obj, col_lights)
    if hasattr(sun_obj, "light_linking") and col_cast is not None:
        sun_obj.light_linking.receiver_collection = col_cast
    mat_out = bpy.data.materials.get("Mat_Outline_Ink")
    if mat_out and hasattr(mat_out, "use_backface_culling_shadow"):
        mat_out.use_backface_culling_shadow = True
    return sun_obj

# ====================================================================
# 3. COLLECTION & MESH UTILITIES
# ====================================================================
def ensure_collections(scene=None):
    scene = scene or bpy.context.scene
    names = [
        "Col_Rig_And_Lights",
        "Col_Body_And_Floor",
        "Col_Torso_Outline",
        "Col_Torso_Holdout",
        "Col_Torso_Outline_Holdout",
        "Col_Back_Props",
        "Col_Limbs_And_Props",
        "Col_Head",
    ]
    cols = {}
    for nm in names:
        col = bpy.data.collections.get(nm)
        if not col:
            col = bpy.data.collections.new(nm)
            scene.collection.children.link(col)
        cols[nm] = col
    return cols

def move_to_col(obj, target_col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target_col.objects.link(obj)
    return obj

def set_smooth(obj):
    if obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True

def convert_curve_to_mesh(curve_obj):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = curve_obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=depsgraph)
    mesh_obj = bpy.data.objects.new(curve_obj.name, mesh)
    mesh_obj.matrix_world = curve_obj.matrix_world.copy()
    if len(mesh_obj.data.materials) == 0:
        for mat in curve_obj.data.materials:
            mesh_obj.data.materials.append(mat)
    for col in list(curve_obj.users_collection):
        col.objects.link(mesh_obj)
    old_c = curve_obj.data
    bpy.data.objects.remove(curve_obj, do_unlink=True)
    if old_c.users == 0:
        bpy.data.curves.remove(old_c)
    set_smooth(mesh_obj)
    return mesh_obj

def apply_modifier_safe(obj, mod_name):
    for o in list(bpy.context.selected_objects):
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod_name)

# ====================================================================
# 4. ANATOMY MATH & POSE DEFINITIONS
# ====================================================================
def deform_head_point(ux, uy, uz, extra_r=0.0):
    r_xy = math.hypot(ux, uy)
    a = math.atan2(ux, -uy)
    hm = 1.0 + 0.068 * math.exp(-(((uz + 0.24) / 0.40) ** 2)) - 0.052 * (max(0.0, uz) ** 1.35)
    vm = 1.0 - 0.045 * (max(0.0, -uz) ** 2.2)
    wb = (0.024 * math.sin(2 * a + 0.65) + 0.017 * math.cos(3 * a - 0.45) + 0.010 * math.sin(5 * a + 0.20)) * (r_xy ** 1.4)
    return (
        ux * (HEAD_RX * hm * (1 + wb) + extra_r),
        uy * (HEAD_RY * hm * (1 + wb) + extra_r),
        Z_HEAD + uz * (HEAD_RZ * vm + extra_r) + 0.014 * ux * (1 - abs(uz)),
    )

def head_front_y(x, z, offset=0.004):
    ux = max(-0.92, min(0.92, x / HEAD_RX))
    uz = max(-0.92, min(0.92, (z - Z_HEAD) / HEAD_RZ))
    for _ in range(10):
        sq = ux * ux + uz * uz
        if sq > 0.96:
            s = math.sqrt(0.96 / sq)
            ux *= s
            uz *= s
        uy = -math.sqrt(max(0.01, 1.0 - ux * ux - uz * uz))
        px, _, pz = deform_head_point(ux, uy, uz, 0.0)
        ux += (x - px) / HEAD_RX * 0.65
        uz += (z - pz) / HEAD_RZ * 0.65
    uy = -math.sqrt(max(0.01, 1.0 - min(0.96, ux * ux + uz * uz)))
    return deform_head_point(ux, uy, uz, offset)[1]

def torso_radii_at_z(z, body_w=1.0):
    sz = max(-0.996, min(0.996, (z - Z_TORSO) / TORSO_HZ))
    p = 3.2 if sz > 0.0 else 3.0
    rp = (max(0.0, 1.0 - abs(sz) ** p)) ** (1.0 / p)
    t = 1.0 - 0.06 * sz
    return TORSO_RX * body_w * rp * t, TORSO_RY * body_w * rp * t

def torso_front_y(x, z, offset=0.004, body_w=1.0):
    rx, ry = torso_radii_at_z(z, body_w)
    nx = max(-0.985, min(0.985, x / max(0.01, rx)))
    return -ry * math.sqrt(max(0.01, 1.0 - nx * nx)) - offset

def build_capsule_bmesh(r_delta=0.0, z_delta=0.0, n_u=68, n_v=44, max_z=None, body_w=1.0):
    bm = bmesh.new()
    rings, hz = [], TORSO_HZ + z_delta
    for j in range(1, n_v):
        sz = math.sin(-math.pi * 0.5 + (j / n_v) * math.pi)
        z = Z_TORSO + hz * sz
        if max_z is not None and z >= max_z:
            break
        rx, ry = torso_radii_at_z(Z_TORSO + TORSO_HZ * sz, body_w)
        rings.append([
            bm.verts.new((
                max(0.004, rx + r_delta) * math.cos(i / n_u * 2 * math.pi),
                max(0.004, ry + r_delta) * math.sin(i / n_u * 2 * math.pi),
                z,
            ))
            for i in range(n_u)
        ])
    if max_z is not None:
        rx, ry = torso_radii_at_z(max_z, body_w)
        rings.append([
            bm.verts.new((
                max(0.004, rx + r_delta) * math.cos(i / n_u * 2 * math.pi),
                max(0.004, ry + r_delta) * math.sin(i / n_u * 2 * math.pi),
                max_z,
            ))
            for i in range(n_u)
        ])
    top_z = min(Z_TORSO + hz, max_z) if max_z is not None else Z_TORSO + hz
    bot_v, top_v = bm.verts.new((0, 0, Z_TORSO - hz)), bm.verts.new((0, 0, top_z))
    for i in range(n_u):
        inext = (i + 1) % n_u
        bm.faces.new((bot_v, rings[0][inext], rings[0][i]))
        bm.faces.new((rings[-1][i], rings[-1][inext], top_v))
    for j in range(len(rings) - 1):
        for i in range(n_u):
            inext = (i + 1) % n_u
            bm.faces.new((rings[j][i], rings[j][inext], rings[j + 1][inext], rings[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm

HANDHELD_RIGHT_PROPS = (
    "katana_hand",
    "staff",
    "boba",
    "lightsaber",
    "kotak_bekal",
    "branded_bag",
    "teacher_folder",
    "kost_notebook",
    "folder_stack",
    "coffee_tumbler",
    "kopi_gelas",
    "paper_coffee",
)

def get_pose_data(pose, handprop="none", body_w=1.0):
    sx = 0.185 * body_w
    rh = handprop in HANDHELD_RIGHT_PROPS
    if pose == "slouched_tired":
        return dict(
            armL=[(-sx, -0.015, 1.004, 0.74), (-0.270 * body_w, -0.040, 0.870, 0.98), (-0.275 * body_w, -0.065, 0.720, 0.94), (-0.238 * body_w, -0.075, 0.592, 0.80)],
            handL=(-0.232 * body_w, -0.078, 0.578),
            armR=[(sx, -0.015, 1.004, 0.74), (0.270 * body_w, -0.040, 0.870, 0.98), (0.275 * body_w, -0.065, 0.720, 0.94), (0.238 * body_w, -0.075, 0.592, 0.80)],
            handR=(0.232 * body_w, -0.078, 0.578),
            dirR=(0.15, -0.82, 0.55),
        )
    if pose == "confident_wide":
        return dict(
            armL=[(-sx, 0.005, 1.032, 0.78), (-0.365 * body_w, 0.025, 0.955, 1.15), (-0.425 * body_w, -0.010, 0.865, 1.15), (-0.310 * body_w, -0.045, 0.790, 0.88)],
            handL=(-0.298 * body_w, -0.048, 0.784),
            armR=[(sx, 0.005, 1.032, 0.78), (0.335 * body_w, -0.030, 0.935, 1.12), (0.385 * body_w, -0.130, 0.835, 1.10), (0.355 * body_w, -0.205, 0.845, 0.86)],
            handR=(0.352 * body_w, -0.218, 0.848),
            dirR=(0.10, -0.80, 0.58),
        )
    if pose == "eager_lean":
        return dict(
            armL=[(-sx, -0.005, 1.024, 0.74), (-0.285 * body_w, -0.035, 0.920, 1.02), (-0.300 * body_w, -0.145, 0.860, 1.00), (-0.215 * body_w, -0.220, 0.895, 0.82)],
            handL=(-0.205 * body_w, -0.230, 0.902),
            armR=[(sx, -0.005, 1.024, 0.74), (0.295 * body_w, -0.040, 0.935, 1.02), (0.335 * body_w, -0.155, 0.865, 1.00), (0.305 * body_w, -0.230, 0.900, 0.82)],
            handR=(0.302 * body_w, -0.242, 0.905),
            dirR=(0.08, -0.78, 0.62),
        )
    if pose == "humble":
        return dict(
            armL=[(-sx, 0.005, 1.020, 0.78), (-0.275 * body_w, 0.0, 0.885, 1.04), (-0.295 * body_w, -0.025, 0.740, 1.02), (-0.265 * body_w, -0.055, 0.610, 0.84)],
            handL=(-0.260 * body_w, -0.062, 0.594),
            armR=[(sx, 0.005, 1.020, 0.78), (0.285 * body_w, -0.015, 0.895, 1.04), (0.320 * body_w, -0.085, 0.775, 1.04), (0.325 * body_w, -0.155, 0.778, 0.86)],
            handR=(0.326 * body_w, -0.168, 0.780),
            dirR=(0.15, -0.85, 0.45),
        )
    if pose == "defensive":
        return dict(
            armL=[(-sx, 0.005, 1.018, 0.74), (-0.260 * body_w, -0.015, 0.885, 1.00), (-0.268 * body_w, -0.045, 0.735, 0.98), (-0.235 * body_w, -0.060, 0.615, 0.82)],
            handL=(-0.230 * body_w, -0.065, 0.600),
            armR=[(sx, 0.005, 1.018, 0.74), (0.275 * body_w, -0.035, 0.905, 1.00), (0.255 * body_w, -0.165, 0.835, 1.00), (0.125, -0.228 * body_w, 0.880, 0.82)],
            handR=(0.112, -0.232 * body_w, 0.886),
            dirR=(-0.4, -0.5, 0.75),
        )
    if pose == "hug_prop":
        return dict(
            armL=[(-sx, 0.005, 1.020, 0.78), (-0.275 * body_w, -0.060, 0.920, 1.06), (-0.265 * body_w, -0.185, 0.855, 1.04), (-0.155 * body_w, -0.260, 0.845, 0.86)],
            handL=(-0.145 * body_w, -0.268, 0.845),
            armR=[(sx, 0.005, 1.020, 0.78), (0.275 * body_w, -0.060, 0.920, 1.06), (0.265 * body_w, -0.185, 0.855, 1.04), (0.155 * body_w, -0.260, 0.845, 0.86)],
            handR=(0.145 * body_w, -0.268, 0.845),
            dirR=(0.0, -0.9, 0.4),
        )
    if pose == "hold_item":
        return dict(
            armL=[(-sx, 0.005, 1.028, 0.76), (-0.285 * body_w, 0.005, 0.900, 1.02), (-0.305 * body_w, -0.010, 0.750, 1.00), (-0.285 * body_w, -0.025, 0.610, 0.82)],
            handL=(-0.282 * body_w, -0.030, 0.595),
            armR=[(sx, 0.005, 1.028, 0.76), (0.295 * body_w, -0.015, 0.905, 1.04), (0.320 * body_w, -0.095, 0.785, 1.02), (0.285 * body_w, -0.175, 0.790, 0.84)],
            handR=(0.282 * body_w, -0.188, 0.792),
            dirR=(0.05, -0.75, 0.65),
        )
    if pose == "relaxed":
        return dict(
            armL=[(-sx, 0.005, 1.028, 0.76), (-0.290 * body_w, 0.005, 0.900, 1.05), (-0.315 * body_w, -0.005, 0.750, 1.05), (-0.295 * body_w, -0.020, 0.610, 0.85)],
            handL=(-0.292 * body_w, -0.024, 0.595),
            armR=[(sx, 0.005, 1.028, 0.76), (0.290 * body_w, 0.005, 0.900, 1.05), (0.315 * body_w, -0.015, 0.755, 1.05), (0.295 * body_w, -0.055, 0.640, 0.85)],
            handR=(0.292 * body_w, -0.062, 0.628),
            dirR=(0.22, -0.82, 0.52),
        )
    if pose == "wave":
        return dict(
            armL=[(-sx, 0.005, 1.028, 0.76), (-0.352 * body_w, 0.035, 0.925, 1.18), (-0.394 * body_w, 0.050, 0.840, 1.28), (-0.324 * body_w, 0.015, 0.768, 0.92), (-0.232 * body_w, -0.018, 0.742, 0.78)],
            handL=(-0.226 * body_w, -0.022, 0.740),
            armR=[(sx, 0.005, 1.028, 0.76), (0.365 * body_w, -0.025, 1.055, 1.15), (0.495 * body_w, -0.065, 1.185, 1.18), (0.535 * body_w, -0.085, 1.355, 0.88)],
            handR=(0.538 * body_w, -0.088, 1.372),
            dirR=(0.18, -0.10, 0.98),
        )
    if pose == "action":
        return dict(
            armL=[(-sx, 0.005, 1.028, 0.76), (-0.330 * body_w, -0.045, 0.940, 1.15), (-0.375 * body_w, -0.165, 0.880, 1.15), (-0.275 * body_w, -0.260, 0.875, 0.85)],
            handL=(-0.262 * body_w, -0.270, 0.875),
            armR=[(sx, 0.005, 1.028, 0.76), (0.355 * body_w, -0.045, 0.960, 1.15), (0.440 * body_w, -0.170, 0.925, 1.15), (0.415 * body_w, -0.285, 0.955, 0.85)],
            handR=(0.412 * body_w, -0.298, 0.960),
            dirR=(0.18, -0.30, 0.94),
        )
    if pose == "victory":
        return dict(
            armL=[(-sx, 0.005, 1.028, 0.76), (-0.370 * body_w, -0.020, 1.100, 1.15), (-0.490 * body_w, -0.055, 1.265, 1.15), (-0.525 * body_w, -0.075, 1.425, 0.85)],
            handL=(-0.528 * body_w, -0.078, 1.442),
            armR=[(sx, 0.005, 1.028, 0.76), (0.370 * body_w, -0.020, 1.100, 1.15), (0.490 * body_w, -0.055, 1.265, 1.15), (0.525 * body_w, -0.075, 1.425, 0.85)],
            handR=(0.528 * body_w, -0.078, 1.442),
            dirR=(0.18, -0.10, 0.98),
        )
    # Default: akimbo (left hand on hip, right arm opens forward when holding item)
    armR = (
        [(sx, 0.005, 1.028, 0.76), (0.355 * body_w, 0.005, 0.945, 1.15), (0.425 * body_w, -0.065, 0.855, 1.15), (0.410 * body_w, -0.155, 0.875, 0.85)]
        if rh
        else [(sx, 0.005, 1.028, 0.76), (0.366 * body_w, 0.040, 0.960, 1.20), (0.418 * body_w, 0.056, 0.882, 1.30), (0.338 * body_w, 0.020, 0.812, 0.92), (0.232 * body_w, -0.018, 0.785, 0.78)]
    )
    return dict(
        armL=[(-sx, 0.005, 1.028, 0.76), (-0.352 * body_w, 0.035, 0.925, 1.18), (-0.394 * body_w, 0.050, 0.840, 1.28), (-0.324 * body_w, 0.015, 0.768, 0.92), (-0.232 * body_w, -0.018, 0.742, 0.78)],
        handL=(-0.226 * body_w, -0.022, 0.740),
        armR=armR,
        handR=(0.408 * body_w, -0.168, 0.880) if rh else (0.226 * body_w, -0.020, 0.782),
        dirR=(0.16, -0.15, 0.97),
    )

# ====================================================================
# 5. BUILDER KARAKTER REUSABLE (`build_character`)
# ====================================================================
def build_character(preset_key, override=None, location=(0.0, 0.0, 0.0), rot_z=0.0, name_prefix=None, collections=None, single_layer_3d=False):
    """
    Membangun 1 karakter 2.5D lengkap di scene Blender aktif dan mengembalikan
    object root (`Char_<key>_Root`) yang sudah diskalakan ke `heightCm / 165.0`.
    Set `single_layer_3d=True` saat menempatkan karakter langsung ke scene 3D tunggal
    (tanpa 4-view-layer holdout compositor).
    """
    if preset_key not in CHARACTER_PRESETS:
        raise ValueError(f"Unknown preset_key '{preset_key}'. Valid: {list(CHARACTER_PRESETS)}")

    cfg = dict(CHARACTER_PRESETS[preset_key])
    if override:
        cfg.update(override)

    pfx = name_prefix if name_prefix is not None else f"{preset_key}_"
    if isinstance(collections, bpy.types.Collection):
        cols = {k: collections for k in ("Col_Rig_And_Lights", "Col_Body_And_Floor", "Col_Torso_Outline", "Col_Torso_Holdout", "Col_Torso_Outline_Holdout", "Col_Back_Props", "Col_Limbs_And_Props", "Col_Head")}
    else:
        cols = collections or ensure_collections()
    col_rig = cols["Col_Rig_And_Lights"]
    col_body = cols["Col_Body_And_Floor"]
    col_torso_outline = cols["Col_Torso_Outline"]
    col_torso_holdout = cols["Col_Torso_Holdout"]
    col_torso_outline_hold = cols["Col_Torso_Outline_Holdout"]
    col_back = cols["Col_Back_Props"]
    col_limbs = cols["Col_Limbs_And_Props"]
    col_head = cols["Col_Head"]

    body_w = float(cfg.get("bodyWidth", 1.0))
    h_scale = float(cfg.get("heightCm", 165.0)) / 165.0
    outline_scale = float(cfg.get("outlineScale", 1.0))

    root = bpy.data.objects.new(f"Char_{preset_key}_Root", None)
    root.location = location
    root.rotation_euler = (0.0, 0.0, rot_z)
    root.scale = (h_scale, h_scale, h_scale)
    col_rig.objects.link(root)

    # Materials
    mat_outline = bpy.data.materials.get("Mat_Outline_Ink") or make_flat_mat("Mat_Outline_Ink", "#000000", backface_cull=True)
    mat_holdout = bpy.data.materials.get("Mat_Torso_Holdout") or make_holdout_mat("Mat_Torso_Holdout")
    mat_holdout_cull = bpy.data.materials.get("Mat_Torso_Outline_Holdout") or make_holdout_mat("Mat_Torso_Outline_Holdout", backface_cull=True)
    mat_ink = bpy.data.materials.get("Mat_Ink_Black") or make_flat_mat("Mat_Ink_Black", "#000000")
    mat_seam_dark = bpy.data.materials.get("Mat_Seam") or make_flat_mat("Mat_Seam", "#170507")
    mat_white_flat = bpy.data.materials.get("Mat_White_Flat") or make_flat_mat("Mat_White_Flat", "#FFFFFF")

    mat_hair_ink = make_flat_mat(pfx + "Mat_Hair_Ink", shift_hex(cfg["hairColor"], 0.30, 0.1))
    mat_hair_streak = make_flat_mat(pfx + "Mat_Hair_Streak", shift_hex(cfg["hairColor"], 0.62, 0.1))
    mat_silver_hair = make_crisp_cel_mat(pfx + "Mat_Silver_Hair", "#B8BCC4", hex_shadow="#6E7480", shadow_cut=0.30)
    mat_crow_line = make_flat_mat(pfx + "Mat_Crow_Line", shift_hex(cfg["skinColor"], 0.56, 0.25))
    mat_eyebag = make_flat_mat(pfx + "Mat_EyeBag", shift_hex(cfg["skinColor"], 0.52, 0.45))
    mat_blush = make_flat_mat(pfx + "Mat_Blush", shift_hex("#E87D75", 0.96, 0.0))
    mat_tear = make_flat_mat(pfx + "Mat_Tear", "#A5E4FF")
    mat_head = make_crisp_cel_mat(
        pfx + "Mat_Head",
        cfg["skinColor"],
        hex_shadow="#C9D0DC" if cfg["skinColor"].upper() == "#FFFFFF" else shift_hex(cfg["skinColor"], 0.80, 0.30),
        shadow_cut=0.24,
    )
    mat_hair = make_detailed_hair_mat(pfx + "Mat_Hair", cfg["hairColor"])
    mat_primary = make_crisp_cel_mat(pfx + "Mat_Primary", cfg["primaryColor"], hex_shadow=shift_hex(cfg["primaryColor"], 0.58, 0.45), shadow_cut=0.32)
    mat_primary_matte = make_crisp_cel_mat(pfx + "Mat_Primary_Matte", cfg["primaryColor"], hex_shadow=shift_hex(cfg["primaryColor"], 0.58, 0.45), shadow_cut=0.32)
    mat_secondary = make_crisp_cel_mat(pfx + "Mat_Secondary", cfg["secondaryColor"], hex_shadow=shift_hex(cfg["secondaryColor"], 0.56, 0.45), shadow_cut=0.32)
    mat_dark_iron = make_crisp_cel_mat(pfx + "Mat_Dark_Iron", shift_hex(cfg["secondaryColor"], 0.85, 0.2), shadow_cut=0.32)
    mat_accent = make_crisp_cel_mat(pfx + "Mat_Accent", cfg["accentColor"], hex_shadow=shift_hex(cfg["accentColor"], 0.62, 0.40), shadow_cut=0.32)
    mat_accent_matte = make_crisp_cel_mat(pfx + "Mat_Accent_Matte", cfg["accentColor"], hex_shadow=shift_hex(cfg["accentColor"], 0.60, 0.45), shadow_cut=0.32)
    mat_white_cloth = make_crisp_cel_mat(pfx + "Mat_White_Cloth", "#F6F4EE", hex_shadow="#C8D2E2", shadow_cut=0.32)
    mat_tongue = make_crisp_cel_mat(pfx + "Mat_Tongue", "#E87090", hex_shadow="#A33B59", shadow_cut=0.32)
    mat_metal = make_crisp_cel_mat(pfx + "Mat_Metal", "#D4DCE6", hex_shadow="#7E8A9B", shadow_cut=0.30)

    def link_part(obj, target_col):
        obj.parent = root
        return move_to_col(obj, target_col)

    def add_dynamic_outline(obj, max_thickness=0.056, min_factor=0.15, weight_fn=None, locked=False):
        scale = 1.0 if locked else outline_scale
        if scale <= 0.05:
            return None
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat_white_flat)
        obj.data.materials.append(mat_outline)
        vg = obj.vertex_groups.get("InkWeight") or obj.vertex_groups.new(name="InkWeight")
        for v in obj.data.vertices:
            w = max(0.0, min(1.0, float(weight_fn(v.co) if weight_fn else 1.0)))
            vg.add([v.index], w, "REPLACE")
        mod = obj.modifiers.new("Dynamic_Ink_Outline", "SOLIDIFY")
        mod.thickness = max_thickness * scale
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.use_even_offset = False
        mod.use_quality_normals = True
        mod.use_rim = False
        mod.material_offset = 1
        mod.vertex_group = "InkWeight"
        mod.thickness_vertex_group = min_factor
        return mod

    def make_curve_obj(name, pts_r, base_radius, mat, target_col, closed=False, outline=None, post_scale=None, parent_obj=None):
        c = bpy.data.curves.new(pfx + name + "_C", type="CURVE")
        c.dimensions = "3D"
        c.bevel_depth = base_radius
        c.bevel_resolution = 6
        c.use_fill_caps = not closed
        s = c.splines.new("NURBS")
        s.points.add(len(pts_r) - 1)
        for i, (x, y, z, rm) in enumerate(pts_r):
            s.points[i].co = (x, y, z, 1.0)
            s.points[i].radius = rm
        s.use_cyclic_u = closed
        s.use_endpoint_u = not closed
        s.order_u = min(3 if len(pts_r) < 4 else 4, len(pts_r))
        obj = bpy.data.objects.new(pfx + name, c)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        if outline or post_scale:
            obj = convert_curve_to_mesh(obj)
            if post_scale:
                obj.data.transform(Matrix.Diagonal((*post_scale, 1.0)))
            if outline:
                add_dynamic_outline(obj, max_thickness=outline[0], min_factor=outline[1])
        obj.parent = parent_obj or root
        return move_to_col(obj, target_col)

    def add_prim(kind, name, mat, target_col, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), outline=None, parent_obj=None, **kw):
        if kind == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=kw.get("seg", 20), ring_count=kw.get("rings", 14), radius=kw.get("r", 1.0), location=loc, rotation=rot)
        elif kind == "cyl":
            bpy.ops.mesh.primitive_cylinder_add(vertices=kw.get("seg", 20), radius=kw.get("r", 1.0), depth=kw.get("d", 1.0), location=loc, rotation=rot)
        elif kind == "cone":
            bpy.ops.mesh.primitive_cone_add(vertices=kw.get("seg", 20), radius1=kw.get("r1", 1.0), radius2=kw.get("r2", 0.0), depth=kw.get("d", 1.0), location=loc, rotation=rot)
        elif kind == "torus":
            bpy.ops.mesh.primitive_torus_add(major_radius=kw.get("maj", 1.0), minor_radius=kw.get("min", 0.1), location=loc, rotation=rot)
        elif kind == "box":
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
        obj = bpy.context.active_object
        obj.name = pfx + name
        obj.scale = scale
        bpy.ops.object.transform_apply(scale=True)
        obj.data.materials.append(mat)
        if kind != "box":
            set_smooth(obj)
        if outline:
            add_dynamic_outline(obj, max_thickness=outline[0], min_factor=outline[1])
        obj.parent = parent_obj or root
        return move_to_col(obj, target_col)

    # --- 5A. HEAD ---
    bm = bmesh.new()
    NU, NV, rings = 72, 46, []
    for j in range(1, NV):
        phi = -math.pi * 0.5 + (j / NV) * math.pi
        cp, uz = math.cos(phi), math.sin(phi)
        rings.append([bm.verts.new(deform_head_point(cp * math.sin(i / NU * 2 * math.pi - math.pi), -cp * math.cos(i / NU * 2 * math.pi - math.pi), uz)) for i in range(NU)])
    bv, tv = bm.verts.new(deform_head_point(0, 0, -1)), bm.verts.new(deform_head_point(0, 0, 1))
    for i in range(NU):
        inext = (i + 1) % NU
        bm.faces.new((bv, rings[0][inext], rings[0][i]))
        bm.faces.new((rings[-1][i], rings[-1][inext], tv))
    for j in range(len(rings) - 1):
        for i in range(NU):
            inext = (i + 1) % NU
            bm.faces.new((rings[j][i], rings[j][inext], rings[j + 1][inext], rings[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m_head = bpy.data.meshes.new(pfx + "Head_M")
    bm.to_mesh(m_head); bm.free()
    o_head = bpy.data.objects.new(pfx + "NG_Head", m_head)
    bpy.context.collection.objects.link(o_head)
    o_head.data.materials.append(mat_head)
    set_smooth(o_head)

    add_dynamic_outline(o_head, HEAD_OUTLINE_THICKNESS, HEAD_OUTLINE_MIN_FACTOR, compute_head_ink_weight, locked=True)
    link_part(o_head, col_head)

    # --- 5B. HAIR ---
    def base_hairline(a):
        fm = math.exp(-((a / 1.08) ** 4))
        bg = 0.072 * math.cos(7.6 * a + 0.35) - 0.026 * math.sin(4.2 * a - 0.30) + 0.014 * math.cos(12 * a)
        s2b = 0.5 * (1 - math.cos(a))
        return -0.04 - 0.36 * (s2b ** 1.05) - 0.045 * (s2b ** 3) - 0.10 * math.exp(-(((abs(a) - 1.26) / 0.24) ** 2)) + fm * (0.49 + bg)

    def build_hair_dome(hl_fn, extra_fn=None, mat_override=None, add_line=True):
        bm_h, H_NU, H_NV, h_rings = bmesh.new(), 144, 32, []
        for off_phi, ex_r in [(0.020, -0.012), (-0.006, 0.003)]:
            h_rings.append([
                bm_h.verts.new(
                    deform_head_point(
                        math.cos(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi) * math.sin(i / H_NU * 2 * math.pi - math.pi),
                        -math.cos(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi) * math.cos(i / H_NU * 2 * math.pi - math.pi),
                        math.sin(hl_fn(i / H_NU * 2 * math.pi - math.pi) + off_phi),
                        ex_r,
                    )
                )
                for i in range(H_NU)
            ])
        for j in range(H_NV):
            v = j / (H_NV - 1)
            ring = []
            for i in range(H_NU):
                a = i / H_NU * 2 * math.pi - math.pi
                pb = hl_fn(a)
                phi = pb + v * (math.pi * 0.494 - pb)
                ux, uy, uz = math.cos(phi) * math.sin(a), -math.cos(phi) * math.cos(a), math.sin(phi)
                lk = (0.0026 * math.sin(8 * a + 0.6) + 0.0012 * math.cos(13 * a - 0.4)) * (math.sin(v * math.pi) ** 2.2)
                x, y, z = deform_head_point(ux, uy, uz, 0.012 + 0.010 * (v ** 1.1) + lk)
                if extra_fn:
                    dx, dy, dz = extra_fn(ux, uy, uz, a, v)
                    x += dx; y += dy; z += dz
                ring.append(bm_h.verts.new((x, y, z)))
            h_rings.append(ring)
        if extra_fn:
            pts_top = [extra_fn(0.0, 0.0, 1.0, a_t, 1.0) for a_t in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)]
            ex_top = tuple(sum(p[k] for p in pts_top) / 4.0 for k in range(3))
        else:
            ex_top = (0.0, 0.0, 0.0)
        htv_base = deform_head_point(0.0, 0.0, 1.0, 0.022)
        htv = bm_h.verts.new((htv_base[0] + ex_top[0], htv_base[1] + ex_top[1], htv_base[2] + ex_top[2]))
        for j in range(len(h_rings) - 1):
            for i in range(H_NU):
                inext = (i + 1) % H_NU
                bm_h.faces.new((h_rings[j][i], h_rings[j][inext], h_rings[j + 1][inext], h_rings[j + 1][i]))
        for i in range(H_NU):
            bm_h.faces.new((h_rings[-1][i], h_rings[-1][(i + 1) % H_NU], htv))
        bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
        outer_rings_co = [[v.co.copy() for v in ring] for ring in h_rings[2:]]
        htv_co = htv.co.copy()
        mh = bpy.data.meshes.new(pfx + "Hair_M")
        bm_h.to_mesh(mh); bm_h.free()
        oh = bpy.data.objects.new(pfx + "NG_Hair", mh)
        bpy.context.collection.objects.link(oh)
        oh.data.materials.append(mat_override or mat_hair)
        set_smooth(oh)
        link_part(oh, col_head)

        # Dedicated smooth radial NG_Hair_Outline (zero Solidify folding, strictly inward backface-culled ink shell)
        hc_vec = Vector((0.0, 0.0, Z_HEAD))
        bm_ho = bmesh.new()
        collar_ring = []
        ho_rings = []
        for i in range(H_NU):
            p0 = outer_rings_co[0][i]
            rad0 = (p0 - hc_vec).normalized()
            collar_ring.append(bm_ho.verts.new(p0 - rad0 * 0.008))
        ho_rings.append(collar_ring)
        for j, ring_co in enumerate(outer_rings_co):
            ring_v = []
            for i, p in enumerate(ring_co):
                rad = (p - hc_vec).normalized()
                a = i / H_NU * 2.0 * math.pi - math.pi
                back_blend = max(0.0, min(1.0, (abs(a) - 1.15) / 0.40))
                ef_front = min(1.0, (j / 2.0) ** 1.0)
                ef_back = min(1.0, ((j + 0.8) / 3.0) ** 1.1)
                ef = ef_front * (1.0 - back_blend) + ef_back * back_blend
                ht = max(0.0, 1.0 - max(0.0, (p.z - Z_HEAD) / HEAD_RZ - 0.18) * 0.65)
                ang = math.atan2(p.y, p.x)
                bw_ink = 0.10 * math.sin(2.0 * ang + 0.8) + 0.06 * math.cos(4.0 * ang)
                w = max(HAIR_OUTLINE_MIN_FACTOR, min(1.0, 0.68 + 0.30 * ht + bw_ink))
                if j == 0:
                    off = -0.004 * (1.0 - back_blend) + HAIR_OUTLINE_THICKNESS * ef * w * back_blend
                else:
                    off = HAIR_OUTLINE_THICKNESS * ef * w
                ring_v.append(bm_ho.verts.new(p + rad * off))
            ho_rings.append(ring_v)
        htv_rad = (htv_co - hc_vec).normalized()
        htv_out = bm_ho.verts.new(htv_co + htv_rad * (HAIR_OUTLINE_THICKNESS * 0.88))
        for j in range(len(ho_rings) - 1):
            for i in range(H_NU):
                inext = (i + 1) % H_NU
                # Reversed winding relative to outward base dome -> strictly inward normals for backface_cull
                bm_ho.faces.new((ho_rings[j][i], ho_rings[j + 1][i], ho_rings[j + 1][inext], ho_rings[j][inext]))
        for i in range(H_NU):
            bm_ho.faces.new((ho_rings[-1][i], htv_out, ho_rings[-1][(i + 1) % H_NU]))
        m_ho = bpy.data.meshes.new(pfx + "Hair_Outline_M")
        bm_ho.to_mesh(m_ho); bm_ho.free()
        o_hair_out = bpy.data.objects.new(pfx + "NG_Hair_Outline", m_ho)
        bpy.context.collection.objects.link(o_hair_out)
        o_hair_out.data.materials.append(mat_outline)
        set_smooth(o_hair_out)
        link_part(o_hair_out, col_head)
        if add_line:
            hl_pts = []
            for i in range(96):
                a = i / 96 * 2 * math.pi - math.pi
                phi = hl_fn(a)
                px, py, pz = deform_head_point(math.cos(phi) * math.sin(a), -math.cos(phi) * math.cos(a), math.sin(phi), 0.0075)
                hl_pts.append((px, py, pz, 0.85))
            hl_obj = make_curve_obj("NG_Hairline_Ink", hl_pts, 0.0040, mat_hair_ink, col_head, closed=True)
            hl_obj.visible_shadow = False

    st = cfg["hair"]
    if st == "messy_bima":
        # Tousled adult black hair with irregular swept bangs & ruffled crown volume
        def hl_bima(a):
            fm = math.exp(-((a / 1.05) ** 4))
            bangs = 0.068 * math.cos(6.8 * a + 0.65) - 0.036 * math.sin(9.5 * a - 0.4) + 0.018 * math.cos(14 * a)
            s2b = 0.5 * (1 - math.cos(a))
            return -0.08 - 0.36 * (s2b ** 1.05) - 0.12 * math.exp(-(((abs(a) - 1.24) / 0.24) ** 2)) + fm * (0.43 + bangs)

        def extra_bima(ux, uy, uz, a, v):
            cw = max(0.0, uz) ** 1.45
            pole_damp = math.sin(v * math.pi) ** 2.0
            ruff = 0.5 * (1.0 + 0.65 * math.sin(5 * a + 0.4) + 0.35 * math.cos(8 * a - 0.7)) * 0.014 * pole_damp
            top_lift = 0.024 * math.exp(-(((ux + 0.12) ** 2) / 0.14 + ((uy + 0.05) ** 2) / 0.16))
            return (ux * 0.012 * (1 - abs(uz)), uy * 0.012 * (1 - abs(uz)), cw * (top_lift + ruff))

        build_hair_dome(hl_bima, extra_bima)
        # Soft curved tousled locks hugging the crown/forehead cleanly (no exploding SOLIDIFY tips)
        locks = [
            [(-0.08, -0.25, 0.20, 0.85), (-0.15, -0.32, 0.15, 0.92), (-0.19, -0.33, 0.09, 0.28)],
            [(0.04, -0.26, 0.21, 0.85), (0.09, -0.33, 0.16, 0.90), (0.12, -0.34, 0.10, 0.25)],
            [(-0.03, 0.02, 0.26, 0.88), (-0.07, 0.05, 0.30, 0.90), (-0.10, 0.09, 0.29, 0.28)],
            [(0.06, 0.04, 0.26, 0.86), (0.11, 0.08, 0.29, 0.88), (0.15, 0.12, 0.27, 0.26)],
        ]
        for idx, lk in enumerate(locks):
            make_curve_obj(f"Bima_Lock_{idx}", [(x, y, Z_HEAD + z, r) for x, y, z, r in lk], 0.028, mat_hair, col_head, outline=None)
    elif st == "cepol_jepit":
        # Bu Ratna: neatly pulled-up hair with high top bun and large curved turmeric hair clip
        build_hair_dome(lambda a: -0.02 - 0.32 * (0.5 * (1 - math.cos(a))) + math.exp(-((a / 1.12) ** 4)) * (0.54 + 0.04 * math.cos(2 * a)))
        add_prim("sphere", "Ratna_Bun", mat_hair, col_head, (0.0, 0.14, Z_HEAD + 0.305), scale=(0.135, 0.125, 0.135), outline=(0.022, 0.65))
        # Large curved jepit rambut (claw clip) gripping the bun, visible from front, side, and back
        add_prim("box", "Jepit_Spine", mat_accent, col_head, (0.0, 0.245, Z_HEAD + 0.342), (0.35, 0, 0), scale=(0.175, 0.038, 0.062), outline=(0.010, 0.7))
        for idx, cx in enumerate([-0.058, -0.020, 0.020, 0.058]):
            add_prim("box", f"Jepit_Claw_{idx}", mat_accent, col_head, (cx, 0.195, Z_HEAD + 0.378), (0.18, 0, 0), scale=(0.022, 0.075, 0.032), outline=(0.006, 0.7))
        add_prim("torus", "Jepit_Accent", mat_secondary, col_head, (0.0, 0.155, Z_HEAD + 0.270), (1.05, 0, 0), outline=(0.008, 0.7), maj=0.098, min=0.013)
    elif st == "slick_back_uban":
        # Pak Hendra: slicked-back hair with subtle volume crest and silver temple streaks
        def hl_slick(a):
            fm = math.exp(-((a / 1.05) ** 4))
            s2b = 0.5 * (1 - math.cos(a))
            return -0.02 - 0.33 * s2b + fm * (0.58 - 0.03 * math.cos(2 * a))

        def extra_slick(ux, uy, uz, a, v):
            cw = max(0.0, uz) ** 1.65
            crest = 0.052 * math.exp(-(((ux) ** 2) / 0.10 + ((uy + 0.22) ** 2) / 0.14))
            back = 0.020 * math.exp(-(((ux) ** 2) / 0.16 + ((uy - 0.15) ** 2) / 0.18))
            return (0.0, cw * 0.014, cw * (crest + back))

        build_hair_dome(hl_slick, extra_slick)
        for side, sx in [("L", -1), ("R", 1)]:
            upts = [(*deform_head_point(math.sin(sx * (1.24 + idx * 0.07)) * 0.98, -math.cos(sx * (1.24 + idx * 0.07)) * 0.98, dz + 0.04, 0.016), 1.05 if idx == 1 else 0.65) for idx, dz in enumerate([0.05, 0.00, -0.05])]
            make_curve_obj(f"Slick_Uban_{side}", upts, 0.018, mat_silver_hair, col_head)
        for idx, ax in enumerate([-0.14, 0.0, 0.14]):
            pts = [(*deform_head_point(ax, -0.55 + k * 0.35, 0.78 - k * 0.06, 0.024), 0.7) for k in range(3)]
            make_curve_obj(f"Slick_Line_{idx}", pts, 0.0042, mat_hair_streak, col_head)
    elif st == "bob_poni":
        # Dina: shoulder-length curtain bob with full textured bangs
        build_hair_dome(
            lambda a: -0.52 + math.exp(-((a / 0.96) ** 4)) * (0.76 + 0.035 * math.cos(8 * a)),
            lambda ux, uy, uz, a, v: (ux * 0.046 * math.exp(-(((uz + 0.14) / 0.44) ** 2)), uy * 0.046 * math.exp(-(((uz + 0.14) / 0.44) ** 2)), 0.016 * max(0.0, uz)),
        )
    elif st == "short_neat":
        # Mas Agung: clean short neat dark hair (no grey)
        def extra_neat(ux, uy, uz, a, v):
            cw = max(0.0, uz) ** 1.6
            part_lift = 0.026 * math.exp(-(((ux - 0.16) ** 2) / 0.12 + ((uy + 0.08) ** 2) / 0.16))
            return (-ux * 0.004, -uy * 0.004, cw * part_lift)

        build_hair_dome(lambda a: -0.04 - 0.34 * (0.5 * (1 - math.cos(a))) + math.exp(-((a / 1.12) ** 4)) * (0.48 + 0.02 * math.cos(4 * a)), extra_neat)
    elif st == "cepak_uban":
        build_hair_dome(lambda a: -0.02 - 0.34 * (0.5 * (1 - math.cos(a))) + math.exp(-((a / 1.15) ** 4)) * 0.54, lambda ux, uy, uz, a, v: (-ux * 0.006, -uy * 0.006, -uz * 0.004))
        for side, sx in [("L", -1), ("R", 1)]:
            upts = [(*deform_head_point(math.sin(sx * (1.22 + idx * 0.08)) * 0.98, -math.cos(sx * (1.22 + idx * 0.08)) * 0.98, dz + 0.06, 0.016), 1.15 if idx == 1 else 0.72) for idx, dz in enumerate([0.06, 0.01, -0.04])]
            make_curve_obj(f"Uban_A_{side}", upts, 0.024, mat_silver_hair, col_head)
            upts2 = [(*deform_head_point(math.sin(sx * (1.38 + idx * 0.06)) * 0.98, -math.cos(sx * (1.38 + idx * 0.06)) * 0.98, dz + 0.05, 0.015), 0.95 if idx == 1 else 0.60) for idx, dz in enumerate([0.11, 0.07, 0.03])]
            make_curve_obj(f"Uban_B_{side}", upts2, 0.018, mat_silver_hair, col_head)
    elif st == "bob":
        build_hair_dome(
            lambda a: -0.52 + math.exp(-((a / 0.95) ** 4)) * (0.92 + 0.14 * math.exp(-((a / 0.22) ** 2))),
            lambda ux, uy, uz, a, v: (ux * 0.042 * math.exp(-(((uz + 0.12) / 0.45) ** 2)), uy * 0.042 * math.exp(-(((uz + 0.12) / 0.45) ** 2)), 0.015 * max(0.0, uz)),
        )
    elif st == "ponytail":
        build_hair_dome(lambda a: base_hairline(a) + 0.04)
        add_prim("torus", "Hair_Tie", mat_accent, col_head, (0, 0.33, Z_HEAD + 0.12), (1.2, 0, 0), outline=(0.012, 0.7), maj=0.052, min=0.015)
        make_curve_obj("Hair_Ponytail", [(0, 0.33, Z_HEAD + 0.12, 0.85), (0, 0.45, Z_HEAD + 0.14, 1.35), (0, 0.50, Z_HEAD - 0.02, 1.15), (0, 0.46, Z_HEAD - 0.22, 0.45)], 0.056, mat_hair, col_head, outline=(0.024, 0.6))
    elif st == "twinbuns":
        build_hair_dome(lambda a: base_hairline(a) + 0.02)
        for side, sx in [("L", -1), ("R", 1)]:
            add_prim("sphere", f"Hair_Bun_{side}", mat_hair, col_head, (sx * 0.265, 0.03, Z_HEAD + 0.255), scale=(0.115, 0.110, 0.115), outline=(0.024, 0.65))
            add_prim("torus", f"Hair_BunTie_{side}", mat_accent, col_head, (sx * 0.225, 0.025, Z_HEAD + 0.215), (0, sx * 0.85, 0), outline=(0.010, 0.7), maj=0.088, min=0.016)
    elif st == "messy_kid":
        build_hair_dome(lambda a: base_hairline(a) - 0.03 * math.sin(9 * a))
        tufts = [
            ((-0.11, -0.22, 0.21, 0.85), (-0.21, -0.28, 0.29, 0.98), (-0.30, -0.30, 0.31, 0.25)),
            ((0.02, -0.24, 0.23, 0.85), (0.08, -0.30, 0.33, 1.00), (0.14, -0.33, 0.36, 0.22)),
            ((0.16, -0.20, 0.20, 0.80), (0.26, -0.24, 0.28, 0.95), (0.34, -0.26, 0.31, 0.24)),
            ((-0.24, 0.02, 0.16, 0.85), (-0.36, 0.04, 0.21, 0.95), (-0.42, 0.06, 0.22, 0.24)),
            ((0.24, 0.04, 0.16, 0.85), (0.36, 0.07, 0.22, 0.95), (0.42, 0.10, 0.23, 0.24)),
            ((-0.06, 0.20, 0.21, 0.90), (-0.12, 0.30, 0.29, 0.98), (-0.17, 0.36, 0.32, 0.24)),
            ((0.10, 0.22, 0.18, 0.85), (0.17, 0.32, 0.24, 0.92), (0.22, 0.38, 0.25, 0.24)),
        ]
        for idx, tf in enumerate(tufts):
            make_curve_obj(f"Kid_Tuft_{idx}", [(x, y, Z_HEAD + z, r) for x, y, z, r in tf], 0.046, mat_hair, col_head, outline=(0.015, 0.65))
    elif st == "classic":
        def tuft(ux, uy, uz, a, v):
            cw = max(0.0, uz) ** 1.85
            tp = math.exp(-((abs(ux + 0.23) / 0.14) ** 1.38 + (abs(uy + 0.04) / 0.24) ** 2))
            tr = math.exp(-(((ux - 0.19) ** 2) / 0.055 + ((uy - 0.02) ** 2) / 0.14))
            tb = math.exp(-(((ux + 0.04) ** 2) / 0.090 + ((uy - 0.42) ** 2) / 0.12))
            return (cw * (-0.018 * tp + 0.015 * tr), 0.0, cw * (0.080 * tp + 0.036 * tr + 0.022 * tb))
        build_hair_dome(base_hairline, tuft)

    # --- 5C. EXPRESSION ---
    def head_stroke(name, xzr, r, off=0.006, mat=mat_ink):
        make_curve_obj(name, [(x, head_front_y(x, z, off), z, rm) for x, z, rm in xzr], r, mat, col_head)

    def head_disc(name, cx, cz, rx, rz, mat=mat_ink, off=0.0065, half=False):
        bm_d, n = bmesh.new(), 18
        verts = [
            bm_d.verts.new((
                cx + rx * math.cos(-math.pi * (i / n) if half else 2 * math.pi * (i / n)),
                head_front_y(cx + rx * math.cos(-math.pi * (i / n) if half else 2 * math.pi * (i / n)), cz + rz * math.sin(-math.pi * (i / n) if half else 2 * math.pi * (i / n)), off),
                cz + rz * math.sin(-math.pi * (i / n) if half else 2 * math.pi * (i / n)),
            ))
            for i in range(n + (1 if half else 0))
        ]
        bm_d.faces.new(verts); bmesh.ops.recalc_face_normals(bm_d, faces=bm_d.faces)
        md = bpy.data.meshes.new(pfx + name + "_M")
        bm_d.to_mesh(md); bm_d.free()
        od = bpy.data.objects.new(pfx + name, md)
        bpy.context.collection.objects.link(od)
        od.data.materials.append(mat)
        s = od.modifiers.new("Solid", "SOLIDIFY"); s.thickness = 0.005; s.offset = 0.0
        link_part(od, col_head)

    def build_grin(mz, tilt_a, dep, inv=False):
        ns, xmin, xmax = 20, -0.082, 0.088
        tp, bp = [], []
        for i in range(ns + 1):
            t = i / ns; x = xmin + t * (xmax - xmin); u = (t - 0.5) * 2; tl = tilt_a * u
            if not inv:
                tp.append((x, mz - 0.015 * (1 - u * u) + tl))
                bp.append((x, mz - dep * math.sqrt(max(0, 1 - u * u)) + tl))
            else:
                tp.append((x, mz + 0.038 * math.sqrt(max(0, 1 - u * u))))
                bp.append((x, mz - 0.012 * (1 - u * u)))
        bm_t = bmesh.new()
        vl = [bm_t.verts.new((x, head_front_y(x, z, 0.005), z)) for x, z in tp] + [bm_t.verts.new((x, head_front_y(x, z, 0.005), z)) for x, z in reversed(bp[1:-1])]
        bm_t.faces.new(vl); bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
        mt = bpy.data.meshes.new(pfx + "Teeth_M")
        bm_t.to_mesh(mt); bm_t.free()
        ot = bpy.data.objects.new(pfx + "NG_Teeth", mt)
        bpy.context.collection.objects.link(ot)
        ot.data.materials.append(mat_white_flat)
        ot.modifiers.new("Solid", "SOLIDIFY").thickness = 0.005
        link_part(ot, col_head)
        smp = lambda pts, mw: [(pts[int(round(k * ns / 6))][0], pts[int(round(k * ns / 6))][1], 0.24 + (mw - 0.24) * math.sin(k / 6 * math.pi)) for k in range(7)]
        head_stroke("Mouth_Top", smp(tp, 1.05), 0.0102, 0.0074)
        head_stroke("Mouth_Bot", smp(bp, 1.40), 0.0102, 0.0074)
        head_stroke("Teeth_Mid", [(tp[i][0], 0.52 * tp[i][1] + 0.48 * bp[i][1], 0.85) for i in range(3, ns - 2, 3)], 0.0038, 0.0078)
        for tx in [-0.042, -0.014, 0.014, 0.042]:
            idx = max(2, min(ns - 2, int(round((tx - xmin) / (xmax - xmin) * ns))))
            head_stroke(f"Tooth_Sep_{idx}", [(tp[idx][0], tp[idx][1], 0.8), (bp[idx][0], bp[idx][1], 0.8)], 0.0035, 0.0078)

    ex, ez = cfg["expr"], Z_HEAD + 0.001
    if ex == "tired_polite":
        # Bima: droopy low brows, half-lidded tired eyes, visible under-eye bags, polite tired slight smile
        head_stroke("Brow_L", [(-0.146, Z_HEAD + 0.056, 0.24), (-0.092, Z_HEAD + 0.062, 1.05), (-0.040, Z_HEAD + 0.072, 0.26)], 0.0086)
        head_stroke("Brow_R", [(0.040, Z_HEAD + 0.072, 0.26), (0.092, Z_HEAD + 0.062, 1.05), (0.146, Z_HEAD + 0.056, 0.24)], 0.0086)
        for s, cx in [("L", -0.090), ("R", 0.090)]:
            head_stroke(f"Lid_{s}", [(cx - 0.054, ez + 0.006, 0.24), (cx, ez + 0.004, 1.18), (cx + 0.054, ez + 0.006, 0.24)], 0.0092, 0.0072)
            head_disc(f"Pupil_{s}", cx, ez - 0.004, 0.032, 0.032, half=True)
            head_disc(f"Catch_{s}", cx - 0.008, ez - 0.009, 0.007, 0.007, mat_white_flat, 0.0084)
            head_stroke(f"EyeBag_{s}", [(cx - 0.046, ez - 0.042, 0.30), (cx, ez - 0.054, 1.10), (cx + 0.046, ez - 0.042, 0.30)], 0.0056, 0.0055, mat_eyebag)
        head_stroke("Mouth_Polite", [(-0.052, Z_HEAD - 0.112, 0.28), (0.0, Z_HEAD - 0.118, 1.05), (0.056, Z_HEAD - 0.106, 0.32)], 0.0078, 0.0074)
    elif ex == "stern_talk":
        # Bu Ratna: thick expressive asymmetric brows, sharp eyes above reading glasses, open lecturing mouth
        head_stroke("Brow_L", [(-0.150, Z_HEAD + 0.066, 0.25), (-0.092, Z_HEAD + 0.088, 1.38), (-0.034, Z_HEAD + 0.060, 0.35)], 0.0132)
        head_stroke("Brow_R", [(0.034, Z_HEAD + 0.072, 0.35), (0.092, Z_HEAD + 0.104, 1.38), (0.150, Z_HEAD + 0.076, 0.25)], 0.0132)
        for s, cx in [("L", -0.090), ("R", 0.090)]:
            head_stroke(f"Lid_{s}", [(cx - 0.048, ez + 0.014, 0.25), (cx, ez + 0.022, 1.15), (cx + 0.048, ez + 0.014, 0.25)], 0.0080, 0.007)
            head_disc(f"Eye_{s}", cx, ez + 0.004, 0.029, 0.034)
            head_disc(f"Catch_{s}", cx - 0.008, ez + 0.014, 0.009, 0.010, mat_white_flat, 0.0085)
        head_disc("Mouth_Talk", 0.0, Z_HEAD - 0.112, 0.044, 0.032, mat_ink, 0.0066)
        head_disc("Tongue_Talk", 0.0, Z_HEAD - 0.125, 0.026, 0.014, mat_tongue, 0.0076)
    elif ex == "boss_smile":
        # Pak Hendra: confident raised eyebrows, sleek pressuring eyes, big corporate grin
        head_stroke("Brow_L", [(-0.148, Z_HEAD + 0.066, 0.24), (-0.092, Z_HEAD + 0.086, 1.24), (-0.036, Z_HEAD + 0.068, 0.26)], 0.0106)
        head_stroke("Brow_R", [(0.036, Z_HEAD + 0.068, 0.26), (0.092, Z_HEAD + 0.088, 1.24), (0.148, Z_HEAD + 0.068, 0.24)], 0.0106)
        for s, cx, sg in [("L", -0.090, -1), ("R", 0.090, 1)]:
            head_stroke(f"Lid_{s}", [(cx - 0.054, ez + 0.004, 0.24), (cx, ez + 0.012, 1.20), (cx + 0.054, ez + 0.004, 0.24)], 0.0094, 0.007)
            head_disc(f"Pupil_{s}", cx + 0.004, ez + 0.002, 0.031, 0.033, half=True)
            head_disc(f"Catch_{s}", cx - 0.006, ez - 0.005, 0.008, 0.008, mat_white_flat, 0.0084)
            head_stroke(f"SmileLine_{s}", [(cx + sg * 0.048, ez - 0.058, 0.4), (cx + sg * 0.064, ez - 0.082, 0.8)], 0.0038, 0.0054, mat_crow_line)
        build_grin(Z_HEAD - 0.092, 0.008, 0.064)
    elif ex == "hyper_sparkle":
        # Dina: super cheerful arched brows, huge sparkling eyes with double catchlights, wide enthusiastic grin
        head_stroke("Brow_L", [(-0.146, Z_HEAD + 0.076, 0.25), (-0.092, Z_HEAD + 0.106, 1.15), (-0.038, Z_HEAD + 0.084, 0.25)], 0.0088)
        head_stroke("Brow_R", [(0.038, Z_HEAD + 0.084, 0.25), (0.092, Z_HEAD + 0.106, 1.15), (0.146, Z_HEAD + 0.076, 0.25)], 0.0088)
        for s, cx, sg in [("L", -0.090, -1), ("R", 0.090, 1)]:
            head_disc(f"Eye_{s}", cx, ez - 0.003, 0.042, 0.050)
            head_disc(f"CatchA_{s}", cx - 0.011, ez + 0.015, 0.015, 0.017, mat_white_flat, 0.0086)
            head_disc(f"CatchB_{s}", cx + 0.012, ez - 0.015, 0.008, 0.008, mat_white_flat, 0.0086)
            head_stroke(f"Lash_{s}", [(cx + sg * 0.032, ez + 0.028, 0.4), (cx + sg * 0.060, ez + 0.038, 0.9)], 0.0050, 0.0072)
            head_disc(f"Blush_{s}", cx * 1.56, ez - 0.066, 0.034, 0.018, mat_blush, 0.0048)
        build_grin(Z_HEAD - 0.088, 0.0, 0.072)
    elif ex == "warm_mustache":
        # Mas Agung: warm gentle brows, friendly eyes with crow's feet, neat thin mustache, sincere smile
        head_stroke("Brow_L", [(-0.144, Z_HEAD + 0.066, 0.25), (-0.092, Z_HEAD + 0.082, 1.10), (-0.040, Z_HEAD + 0.070, 0.25)], 0.0094)
        head_stroke("Brow_R", [(0.040, Z_HEAD + 0.070, 0.25), (0.092, Z_HEAD + 0.082, 1.10), (0.144, Z_HEAD + 0.066, 0.25)], 0.0094)
        for s, cx, sg in [("L", -0.090, -1), ("R", 0.090, 1)]:
            head_disc(f"Eye_{s}", cx, ez - 0.005, 0.031, 0.036)
            head_disc(f"Catch_{s}", cx - 0.009, ez + 0.008, 0.011, 0.012, mat_white_flat, 0.0085)
            head_stroke(f"CrowA_{s}", [(cx + sg * 0.040, ez - 0.002, 0.5), (cx + sg * 0.068, ez + 0.010, 0.9)], 0.0042, 0.0054, mat_crow_line)
            head_stroke(f"CrowB_{s}", [(cx + sg * 0.040, ez - 0.012, 0.5), (cx + sg * 0.068, ez - 0.020, 0.9)], 0.0042, 0.0054, mat_crow_line)
        head_stroke("Mustache", [(-0.056, Z_HEAD - 0.078, 0.25), (-0.018, Z_HEAD - 0.068, 1.05), (0.018, Z_HEAD - 0.068, 1.05), (0.056, Z_HEAD - 0.078, 0.25)], 0.0068, 0.0074)
        head_stroke("Smile_Warm", [(-0.058, Z_HEAD - 0.112, 0.25), (0.0, Z_HEAD - 0.128, 1.12), (0.058, Z_HEAD - 0.112, 0.25)], 0.0082, 0.0074)
    elif ex == "wry_hurt":
        head_stroke("Brow_L", [(-0.148, Z_HEAD + 0.056, 0.25), (-0.095, Z_HEAD + 0.072, 1.10), (-0.036, Z_HEAD + 0.084, 0.28)], 0.0096)
        head_stroke("Brow_R", [(0.036, Z_HEAD + 0.084, 0.28), (0.095, Z_HEAD + 0.072, 1.10), (0.148, Z_HEAD + 0.056, 0.25)], 0.0096)
        for s, cx, sg in [("L", -0.090, -1), ("R", 0.090, 1)]:
            head_stroke(f"Lid_{s}", [(cx - 0.046, ez + 0.004, 0.25), (cx, ez + 0.014, 1.15), (cx + 0.046, ez + 0.004, 0.25)], 0.0078, 0.007)
            head_disc(f"Eye_{s}", cx, ez - 0.008, 0.028, 0.032)
            head_disc(f"Catch_{s}", cx - 0.008, ez, 0.009, 0.010, mat_white_flat, 0.0085)
            head_stroke(f"CrowA_{s}", [(cx + sg * 0.046, ez - 0.002, 0.5), (cx + sg * 0.074, ez + 0.010, 0.9)], 0.0042, 0.0052, mat_crow_line)
            head_stroke(f"CrowB_{s}", [(cx + sg * 0.046, ez - 0.012, 0.5), (cx + sg * 0.074, ez - 0.020, 0.9)], 0.0042, 0.0052, mat_crow_line)
        head_stroke("Mustache", [(-0.068, Z_HEAD - 0.084, 0.25), (-0.022, Z_HEAD - 0.072, 1.05), (0.022, Z_HEAD - 0.072, 1.05), (0.068, Z_HEAD - 0.084, 0.25)], 0.0078, 0.0074)
        head_stroke("Mouth_Wry", [(-0.056, Z_HEAD - 0.116, 0.25), (-0.006, Z_HEAD - 0.125, 1.10), (0.052, Z_HEAD - 0.110, 0.32)], 0.0082, 0.0074)
    elif ex == "anxious":
        head_stroke("Brow_L", [(-0.146, Z_HEAD + 0.064, 0.25), (-0.092, Z_HEAD + 0.078, 1.10), (-0.036, Z_HEAD + 0.092, 0.30)], 0.0088)
        head_stroke("Brow_R", [(0.036, Z_HEAD + 0.092, 0.30), (0.092, Z_HEAD + 0.078, 1.10), (0.146, Z_HEAD + 0.064, 0.25)], 0.0088)
        for s, cx, sg in [("L", -0.090, -1), ("R", 0.090, 1)]:
            head_disc(f"Eye_{s}", cx, ez - 0.004, 0.037, 0.046)
            head_disc(f"CatchA_{s}", cx - 0.010, ez + 0.012, 0.013, 0.015, mat_white_flat, 0.0085)
            head_disc(f"CatchB_{s}", cx + 0.010, ez - 0.014, 0.006, 0.006, mat_white_flat, 0.0085)
            head_stroke(f"Lash_{s}", [(cx + sg * 0.030, ez + 0.026, 0.4), (cx + sg * 0.054, ez + 0.032, 0.9)], 0.0045, 0.0072)
        head_stroke("Mouth_Anx", [(-0.044, Z_HEAD - 0.114, 0.30), (0.0, Z_HEAD - 0.118, 1.05), (0.044, Z_HEAD - 0.112, 0.30)], 0.0078, 0.0074)
    elif ex == "calm_kind":
        head_stroke("Brow_L", [(-0.140, Z_HEAD + 0.068, 0.25), (-0.092, Z_HEAD + 0.080, 1.05), (-0.044, Z_HEAD + 0.072, 0.25)], 0.0084)
        head_stroke("Brow_R", [(0.044, Z_HEAD + 0.072, 0.25), (0.092, Z_HEAD + 0.080, 1.05), (0.140, Z_HEAD + 0.068, 0.25)], 0.0084)
        for s, cx in [("L", -0.095), ("R", 0.095)]:
            head_stroke(f"Lid_{s}", [(cx - 0.038, ez + 0.012, 0.25), (cx, ez + 0.018, 1.1), (cx + 0.038, ez + 0.012, 0.25)], 0.0065, 0.007)
            head_disc(f"Eye_{s}", cx, ez - 0.006, 0.028, 0.032)
            head_disc(f"Catch_{s}", cx - 0.008, ez + 0.005, 0.009, 0.010, mat_white_flat, 0.0085)
        head_stroke("Smile_Calm", [(-0.054, Z_HEAD - 0.106, 0.25), (0.0, Z_HEAD - 0.118, 1.10), (0.054, Z_HEAD - 0.106, 0.25)], 0.0082, 0.0074)
    else:
        for s, cx in [("L", -0.090), ("R", 0.090)]:
            head_disc(f"Eye_{s}", cx, ez - 0.005, 0.035, 0.042)
        build_grin(Z_HEAD - 0.096, 0.008, 0.056)

    # --- 5D. HEADGEAR ---
    hg = cfg["headgear"]
    if hg == "reading_glasses":
        # Low-perched half-rim reading glasses sitting down on the nose bridge
        z_rg = Z_HEAD - 0.024
        y_rg = -0.370
        for s, sx in [("L", -1), ("R", 1)]:
            cx = sx * 0.092
            pts_rim = [
                (cx - 0.055, y_rg, z_rg + 0.010, 0.9),
                (cx + 0.055, y_rg, z_rg + 0.010, 0.9),
                (cx + 0.048, y_rg, z_rg - 0.026, 0.9),
                (cx - 0.048, y_rg, z_rg - 0.026, 0.9),
            ]
            make_curve_obj(f"ReadRim_{s}", pts_rim, 0.0075, mat_ink, col_head, closed=True)
            arm_pts = [(sx * 0.145, y_rg + 0.004, z_rg + 0.008, 1.0)] + [(*deform_head_point(sx * math.sin(a), -math.cos(a), -0.05 - idx * 0.012, 0.012), 1.0) for idx, a in enumerate([0.55, 0.95, 1.32, 1.62])]
            make_curve_obj(f"ReadArm_{s}", arm_pts, 0.0065, mat_ink, col_head)
        add_prim("box", "ReadBridge", mat_ink, col_head, (0, y_rg, z_rg + 0.008), scale=(0.056, 0.012, 0.012))
    elif hg == "glasses_big":
        # Dina's oversized big round glasses
        z_bg = Z_HEAD - 0.004
        y_bg = -0.376
        for s, sx in [("L", -1), ("R", 1)]:
            add_prim("torus", f"BigGlassRim_{s}", mat_ink, col_head, (sx * 0.096, y_bg, z_bg), (math.pi / 2, 0, 0), maj=0.078, min=0.0085)
            arm_pts = [(sx * 0.172, y_bg + 0.006, z_bg + 0.004, 1.0)] + [(*deform_head_point(sx * math.sin(a), -math.cos(a), 0.01 - idx * 0.015, 0.012), 1.0) for idx, a in enumerate([0.55, 0.95, 1.32, 1.62])]
            make_curve_obj(f"BigGlassArm_{s}", arm_pts, 0.0068, mat_ink, col_head)
        add_prim("box", "BigGlassBridge", mat_ink, col_head, (0, y_bg, z_bg + 0.006), scale=(0.044, 0.012, 0.012))
    elif hg == "glasses":
        for s, sx in [("L", -1), ("R", 1)]:
            add_prim("torus", f"GlassRim_{s}", mat_ink, col_head, (sx * 0.095, -0.368, Z_HEAD - 0.004), (math.pi / 2, 0, 0), maj=0.066, min=0.010)
            arm_pts = [(sx * 0.160, -0.364, Z_HEAD + 0.002, 1.0)] + [(*deform_head_point(sx * math.sin(a), -math.cos(a), 0.01 - idx * 0.015, 0.011), 1.0) for idx, a in enumerate([0.55, 0.95, 1.32, 1.62])]
            make_curve_obj(f"GlassArm_{s}", arm_pts, 0.007, mat_ink, col_head)
        add_prim("box", "GlassBridge", mat_ink, col_head, (0, -0.368, Z_HEAD + 0.004), scale=(0.052, 0.014, 0.014))
    elif hg == "hairpin":
        add_prim("box", "Hairpin_Bar", mat_accent, col_head, (0.165, -0.255, Z_HEAD + 0.165), (0.18, -0.35, 0.45), (0.095, 0.018, 0.022), outline=(0.005, 0.75))
        add_prim("sphere", "Hairpin_P1", mat_white_flat, col_head, (0.138, -0.278, Z_HEAD + 0.155), scale=(0.015, 0.015, 0.015))
        add_prim("sphere", "Hairpin_P2", mat_white_flat, col_head, (0.178, -0.256, Z_HEAD + 0.168), scale=(0.012, 0.012, 0.012))
    elif hg == "battery_1pct":
        mat_bat_red = make_flat_mat(pfx + "Mat_BatRed", "#EF4444")
        mat_bat_body = make_flat_mat(pfx + "Mat_BatBody", "#181C24")
        bz = Z_HEAD + 0.46
        add_prim("box", "Battery_Frame", mat_bat_body, col_head, (0, 0, bz), scale=(0.20, 0.042, 0.105), outline=(0.008, 0.7))
        add_prim("box", "Battery_Tip", mat_white_flat, col_head, (0.112, 0, bz), scale=(0.022, 0.032, 0.048), outline=(0.005, 0.7))
        add_prim("box", "Battery_Bar1", mat_bat_red, col_head, (-0.068, -0.024, bz), scale=(0.036, 0.008, 0.072))

    # --- 5E. TORSO, HOLDOUTS, LIMBS & OUTFIT ---
    ot = cfg["outfit"]
    if ot in ("sma_uniform", "sma_nadia"):
        base_mat = mat_white_cloth
    elif ot == "office_vest_lanyard":
        base_mat = mat_white_cloth
    elif ot in ("hoodie", "wizard", "astronaut", "minimal", "bakso_seller", "daster_apron", "pajama_rocket", "batik_teacher", "shirt_chino", "daster_floral", "pastel_blazer", "warkop_apron", "office_casual"):
        base_mat = mat_primary_matte
    else:
        base_mat = mat_secondary

    base_specs = [("Torso_Base", 0, 0, base_mat, col_body)]
    if not single_layer_3d:
        base_specs.append(("Torso_Holdout", -0.002, -0.002, mat_holdout, col_torso_holdout))
    for name, rd, zd, mat, col in base_specs:
        bm_c = build_capsule_bmesh(rd, zd, body_w=body_w)
        mc = bpy.data.meshes.new(pfx + name + "_M")
        bm_c.to_mesh(mc); bm_c.free()
        oc = bpy.data.objects.new(pfx + name, mc)
        bpy.context.collection.objects.link(oc)
        oc.data.materials.append(mat); set_smooth(oc); link_part(oc, col)

    out_specs = [("Torso_Master_Outline", mat_outline, col_torso_outline)]
    if not single_layer_3d:
        out_specs.append(("Torso_Outline_Holdout", mat_holdout_cull, col_torso_outline_hold))
    for nm, mt, cl in out_specs:
        bm_o = build_capsule_bmesh(0.0, 0.0, body_w=body_w)
        bm_o.verts.ensure_lookup_table(); bm_o.normal_update()
        for v in bm_o.verts:
            v.co = compute_torso_outline_offset(v.co, v.normal, body_w=body_w)
        bmesh.ops.reverse_faces(bm_o, faces=bm_o.faces)
        mo = bpy.data.meshes.new(pfx + nm + "_M")
        bm_o.to_mesh(mo); bm_o.free()
        oo = bpy.data.objects.new(pfx + nm, mo)
        bpy.context.collection.objects.link(oo)
        oo.data.materials.append(mt); set_smooth(oo)
        oo.visible_shadow = False
        link_part(oo, cl)

    def make_armor_band(name, zb, zt, a0, a1, rb, rt, thick, mat, nu=48, nv=2, closed=False, seam=True):
        bm_b, b_rings = bmesh.new(), []
        uc = nu if closed else nu + 1
        for j in range(nv + 1):
            v = j / nv; z = zb + v * (zt - zb); rx, ry = torso_radii_at_z(z, body_w); ro = rb + v * (rt - rb)
            b_rings.append([bm_b.verts.new(((rx + ro) * math.sin(a0 + i / nu * (a1 - a0)), -(ry + ro) * math.cos(a0 + i / nu * (a1 - a0)), z)) for i in range(uc)])
        for j in range(nv):
            for i in range(nu):
                inext = (i + 1) % nu if closed else i + 1
                bm_b.faces.new((b_rings[j][i], b_rings[j][inext], b_rings[j + 1][inext], b_rings[j + 1][i]))
        bmesh.ops.recalc_face_normals(bm_b, faces=bm_b.faces)
        mb = bpy.data.meshes.new(pfx + name + "_M")
        bm_b.to_mesh(mb); bm_b.free()
        ob = bpy.data.objects.new(pfx + name, mb)
        bpy.context.collection.objects.link(ob)
        ob.data.materials.append(mat); set_smooth(ob)
        s = ob.modifiers.new("Thick", "SOLIDIFY"); s.thickness = thick; s.offset = -1.0
        apply_modifier_safe(ob, "Thick")
        link_part(ob, col_body)
        if seam:
            rxb, ryb = torso_radii_at_z(zb, body_w)
            pts = [((rxb + rb + 0.0006) * math.sin(a0 + i / nu * (a1 - a0)), -(ryb + rb + 0.0006) * math.cos(a0 + i / nu * (a1 - a0)), zb, 1.0) for i in range(uc)]
            make_curve_obj(name + "_Seam", pts, 0.0028, mat_seam_dark, col_body, closed=closed)

    def make_lower_shell(name, max_z, mat, r_delta=0.008, z_delta=0.004, seam=True):
        bm_s = build_capsule_bmesh(r_delta, z_delta, n_u=56, n_v=34, max_z=max_z, body_w=body_w)
        ms = bpy.data.meshes.new(pfx + name + "_M")
        bm_s.to_mesh(ms); bm_s.free()
        os_ = bpy.data.objects.new(pfx + name, ms)
        bpy.context.collection.objects.link(os_)
        os_.data.materials.append(mat); set_smooth(os_); link_part(os_, col_body)
        if seam:
            rxt, ryt = torso_radii_at_z(max_z, body_w)
            pts = [((rxt + r_delta + 0.001) * math.sin(i / 44.0 * 2 * math.pi), -(ryt + r_delta + 0.001) * math.cos(i / 44.0 * 2 * math.pi), max_z, 1.0) for i in range(44)]
            make_curve_obj(name + "_WaistSeam", pts, 0.0028, mat_seam_dark, col_body, closed=True)

    pose = get_pose_data(cfg["pose"], cfg["handprop"], body_w)
    make_curve_obj("NG_Arm_L", pose["armL"], 0.022, mat_ink, col_limbs)
    add_prim("sphere", "NG_Hand_L", mat_ink, col_limbs, pose["handL"], scale=(0.036, 0.034, 0.032))
    make_curve_obj("NG_Arm_R", pose["armR"], 0.022, mat_ink, col_limbs)
    add_prim("sphere", "NG_Hand_R", mat_ink, col_limbs, pose["handR"], scale=(0.035, 0.032, 0.030))
    make_curve_obj("NG_Leg_L", [(-0.082, 0, 0.590, 1.32), (-0.084, -0.002, 0.300, 0.92), (-0.084, 0, 0.028, 0.68)], 0.023, mat_ink, col_limbs)
    make_curve_obj("NG_Leg_R", [(0.082, 0, 0.590, 1.32), (0.084, -0.002, 0.300, 0.92), (0.084, 0, 0.028, 0.68)], 0.023, mat_ink, col_limbs)
    for s, sx, yw in [("L", -0.084, -16), ("R", 0.084, 16)]:
        add_prim("sphere", f"NG_Foot_{s}", mat_ink, col_limbs, (sx, -0.034, 0.026), (0, 0, math.radians(yw)), (0.028, 0.060, 0.020))

    if ot == "shirt_chino":
        # Bima: dark chinos + belt + silver buckle + pale blue rumpled shirt + open collar + rolled sleeves + backpack straps
        make_lower_shell("Chino_Pants", 0.752, mat_secondary, 0.005, 0.002, True)
        make_armor_band("Shirt_BeltShadow", 0.728, 0.742, 0, 2 * math.pi, 0.006, 0.006, 0.005, mat_seam_dark, 40, 2, True, False)
        make_armor_band("Shirt_Belt", 0.740, 0.774, 0, 2 * math.pi, 0.008, 0.008, 0.007, mat_accent, 40, 2, True, True)
        add_prim("box", "Shirt_Buckle", mat_metal, col_body, (0, torso_front_y(0, 0.757, 0.011, body_w), 0.757), scale=(0.034, 0.012, 0.028))
        # Undershirt V + casual open collar
        make_armor_band("Shirt_TeeV", 1.022, 1.088, -0.26, 0.26, 0.003, 0.003, 0.005, mat_white_cloth, 10, 2, False, False)
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"Shirt_Collar_{s}", [(sx * 0.095, torso_front_y(sx * 0.095, 1.085, 0.006, body_w), 1.085, 0.85), (sx * 0.048, torso_front_y(sx * 0.048, 1.052, 0.008, body_w), 1.052, 1.05), (sx * 0.012, torso_front_y(sx * 0.012, 1.018, 0.008, body_w), 1.018, 0.75)], 0.011, mat_primary_matte, col_body)
            # Rolled shirt sleeve cuff on shoulders
            ac = -math.pi / 2 if sx < 0 else math.pi / 2
            make_armor_band(f"Shirt_ArmHem_{s}", 0.960, 1.015, ac - 0.42, ac + 0.42, 0.006, 0.006, 0.006, mat_primary_matte, 10, 2, False, True)
            # Front backpack shoulder straps looping continuously over shoulders inside torso outline
            make_curve_obj(
                f"Bima_Strap_{s}",
                [
                    (sx * 0.118 * body_w, -torso_front_y(sx * 0.118 * body_w, 1.020, 0.006, body_w), 1.020, 0.85),
                    (sx * 0.122 * body_w, 0.0, 1.105, 0.92),
                    (sx * 0.135 * body_w, torso_front_y(sx * 0.135 * body_w, 1.020, 0.008, body_w), 1.020, 1.00),
                    (sx * 0.145 * body_w, torso_front_y(sx * 0.145 * body_w, 0.910, 0.008, body_w), 0.910, 1.00),
                    (sx * 0.165 * body_w, torso_front_y(sx * 0.165 * body_w, 0.785, 0.007, body_w), 0.785, 0.90),
                    (sx * 0.155 * body_w, -torso_front_y(sx * 0.155 * body_w, 0.765, 0.006, body_w), 0.765, 0.80),
                ],
                0.0095,
                mat_accent,
                col_body,
            )
        make_armor_band("Shirt_Placket", 0.774, 1.022, -0.06, 0.06, 0.004, 0.004, 0.005, mat_primary_matte, 8, 2, False, True)
        for k, bz in enumerate([0.965, 0.900, 0.835]):
            add_prim("sphere", f"Shirt_Btn_{k}", mat_white_cloth, col_body, (0, torso_front_y(0, bz, 0.008, body_w), bz), scale=(0.006, 0.004, 0.006))
        add_prim("box", "Shirt_Pocket", mat_primary_matte, col_body, (0.082 * body_w, torso_front_y(0.082 * body_w, 0.945, 0.007, body_w), 0.945), (0, 0, -0.08), scale=(0.048, 0.010, 0.052))
    elif ot == "daster_floral":
        # Bu Ratna: bright terracotta floral daster + turmeric neck trim + layered floral clusters + rubber flip-flops
        make_lower_shell("Daster_Skirt", 0.725, mat_primary_matte, 0.005, 0.002, False)
        make_armor_band("Daster_HemTrim", 0.590, 0.625, 0, 2 * math.pi, 0.007, 0.007, 0.005, mat_accent_matte, 40, 2, True, True)
        make_armor_band("Daster_NeckTrim", 1.030, 1.074, 0, 2 * math.pi, 0.007, 0.006, 0.006, mat_accent_matte, 40, 2, True, True)
        make_armor_band("Daster_Placket", 0.910, 1.032, -0.07, 0.07, 0.006, 0.006, 0.005, mat_accent_matte, 8, 2, False, True)
        # Floral batik motifs across front & sides
        flower_spots = [(-0.62, 0.935), (0.58, 0.915), (-0.28, 0.785), (0.45, 0.755), (-0.75, 0.695), (0.12, 0.680), (0.85, 0.695), (2.45, 0.880), (-2.35, 0.780)]
        for idx, (ang, fz) in enumerate(flower_spots):
            rx, ry = torso_radii_at_z(fz, body_w)
            fx, fy = (rx + 0.006) * math.sin(ang), -(ry + 0.006) * math.cos(ang)
            add_prim("sphere", f"Flower_Core_{idx}", mat_secondary, col_body, (fx, fy, fz), scale=(0.014, 0.007, 0.014))
            for k in range(4):
                pa = k * math.pi * 0.5 + 0.35
                add_prim("sphere", f"Flower_Pet_{idx}_{k}", mat_accent_matte, col_body, (fx + 0.018 * math.cos(pa) * math.cos(ang), fy + 0.018 * math.cos(pa) * math.sin(ang), fz + 0.018 * math.sin(pa)), scale=(0.010, 0.006, 0.010))
        # Rubber flip-flop V-straps on feet
        for s, sx, yw in [("L", -0.084, -16), ("R", 0.084, 16)]:
            add_prim("box", f"Sandal_Sole_{s}", mat_accent_matte, col_limbs, (sx, -0.034, 0.011), (0, 0, math.radians(yw)), scale=(0.056, 0.125, 0.012))
            add_prim("box", f"Sandal_StrapA_{s}", mat_primary_matte, col_limbs, (sx - 0.014, -0.042, 0.034), (0.35, 0, math.radians(yw + 24)), scale=(0.012, 0.052, 0.012))
            add_prim("box", f"Sandal_StrapB_{s}", mat_primary_matte, col_limbs, (sx + 0.014, -0.042, 0.034), (0.35, 0, math.radians(yw - 24)), scale=(0.012, 0.052, 0.012))
    elif ot == "office_vest_lanyard":
        # Pak Hendra: navy trousers + white crisp shirt + metallic grey vest + navy tie + lanyard ID + wristwatch
        make_lower_shell("Exec_Pants", 0.745, mat_secondary, 0.005, 0.002, True)
        make_armor_band("Exec_Belt", 0.735, 0.768, 0, 2 * math.pi, 0.009, 0.009, 0.007, mat_ink, 40, 2, True, True)
        add_prim("box", "Exec_Buckle", mat_accent, col_body, (0, torso_front_y(0, 0.752, 0.012, body_w), 0.752), scale=(0.038, 0.012, 0.028))
        # Vest wrapping torso leaving front V shirt opening
        make_armor_band("Exec_Vest", 0.768, 1.055, 0.34, 2 * math.pi - 0.34, 0.008, 0.008, 0.007, mat_primary_matte, 36, 2, False, True)
        make_armor_band("Exec_VestLower", 0.768, 0.890, -0.34, 0.34, 0.008, 0.008, 0.007, mat_primary_matte, 12, 2, False, True)
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"Exec_Lapel_{s}", [(sx * 0.092, torso_front_y(sx * 0.092, 1.065, 0.010, body_w), 1.065, 1.0), (sx * 0.068, torso_front_y(sx * 0.068, 0.975, 0.011, body_w), 0.975, 1.15), (sx * 0.014, torso_front_y(sx * 0.014, 0.890, 0.010, body_w), 0.890, 0.85)], 0.014, mat_primary_matte, col_body)
            make_curve_obj(f"Exec_Collar_{s}", [(sx * 0.088, torso_front_y(sx * 0.088, 1.088, 0.006, body_w), 1.088, 0.8), (sx * 0.038, torso_front_y(sx * 0.038, 1.056, 0.007, body_w), 1.056, 1.0), (0, torso_front_y(0, 1.030, 0.007, body_w), 1.030, 0.75)], 0.010, mat_white_cloth, col_body)
        add_prim("sphere", "Exec_TieKnot", mat_secondary, col_body, (0, torso_front_y(0, 1.032, 0.010, body_w), 1.032), scale=(0.016, 0.009, 0.016))
        make_curve_obj("Exec_Tie", [(0, torso_front_y(0, 1.028, 0.009, body_w), 1.028, 0.85), (0, torso_front_y(0, 0.945, 0.010, body_w), 0.945, 1.25), (0, torso_front_y(0, 0.865, 0.009, body_w), 0.865, 0.65)], 0.011, mat_secondary, col_body)
        for k, bz in enumerate([0.860, 0.815, 0.778]):
            add_prim("sphere", f"Exec_Btn_{k}", mat_ink, col_body, (0, torso_front_y(0, bz, 0.011, body_w), bz), scale=(0.007, 0.005, 0.007))
        # Lanyard ID card kept cleanly inside torso outline
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"Exec_Lanyard_{s}", [(sx * 0.075, torso_front_y(sx * 0.075, 1.068, 0.010, body_w), 1.068, 0.9), (sx * 0.042, torso_front_y(sx * 0.042, 0.955, 0.012, body_w), 0.955, 0.9), (sx * 0.010, torso_front_y(sx * 0.010, 0.865, 0.013, body_w), 0.865, 0.85)], 0.0065, mat_secondary, col_body)
        id_y = torso_front_y(0.018, 0.828, 0.014, body_w)
        add_prim("box", "Exec_IDCard", mat_accent, col_body, (0.018, id_y, 0.822), (-0.08, 0.08, 0.10), scale=(0.046, 0.008, 0.068))
        add_prim("box", "Exec_IDStripe", mat_secondary, col_body, (0.018, id_y - 0.004, 0.840), (-0.08, 0.08, 0.10), scale=(0.042, 0.004, 0.016))
        # Shiny metallic wristwatch on left wrist (visible cleanly on hip gesture)
        lx, ly, lz = pose["handL"]
        add_prim("torus", "Exec_WatchBand", mat_metal, col_limbs, (lx - 0.022, ly + 0.006, lz + 0.018), (0.3, 0.9, 0.2), maj=0.024, min=0.0065)
        add_prim("cyl", "Exec_WatchDial", mat_accent, col_limbs, (lx - 0.026, ly - 0.016, lz + 0.020), (math.pi / 2, 0, -0.3), r=0.015, d=0.008)
    elif ot == "pastel_blazer":
        # Dina: mint trousers/skirt + crisp white inner tee + open pastel yellow blazer + lapels
        make_lower_shell("Dina_Skirt", 0.742, mat_secondary, 0.005, 0.002, True)
        make_armor_band("Dina_WhiteTee", 0.742, 1.062, -0.34, 0.34, 0.004, 0.004, 0.005, mat_white_cloth, 12, 2, False, False)
        make_armor_band("Dina_Blazer", 0.695, 1.058, 0.36, 2 * math.pi - 0.36, 0.009, 0.009, 0.007, mat_primary_matte, 34, 2, False, True)
        make_armor_band("Dina_NeckTrim", 1.028, 1.068, -0.34, 0.34, 0.005, 0.005, 0.005, mat_white_cloth, 12, 2, False, True)
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"Dina_Lapel_{s}", [(sx * 0.095, torso_front_y(sx * 0.095, 1.055, 0.011, body_w), 1.055, 1.0), (sx * 0.072, torso_front_y(sx * 0.072, 0.920, 0.012, body_w), 0.920, 1.15), (sx * 0.068, torso_front_y(sx * 0.068, 0.745, 0.011, body_w), 0.745, 0.95)], 0.015, mat_primary_matte, col_body)
            add_prim("box", f"Dina_Pocket_{s}", mat_secondary, col_body, (sx * 0.118 * body_w, torso_front_y(sx * 0.118 * body_w, 0.790, 0.010, body_w), 0.790), (0, 0, sx * 0.15), scale=(0.044, 0.008, 0.018))
            ac = -math.pi / 2 if sx < 0 else math.pi / 2
            make_armor_band(f"Dina_ArmHem_{s}", 0.958, 1.012, ac - 0.42, ac + 0.42, 0.006, 0.006, 0.005, mat_primary_matte, 10, 2, False, False)
    elif ot == "warkop_apron":
        # Mas Agung: dark trousers + olive tee + brown canvas apron + small cream towel draped over shoulder
        make_lower_shell("Warkop_Pants", 0.745, mat_dark_iron, 0.005, 0.002, True)
        make_armor_band("Warkop_Collar", 1.030, 1.072, 0, 2 * math.pi, 0.006, 0.005, 0.006, mat_primary_matte, 38, 2, True, True)
        make_armor_band("Warkop_ApronShadow", 0.584, 0.598, -0.72, 0.72, 0.007, 0.008, 0.005, mat_seam_dark, 20, 2, False, False)
        make_armor_band("Warkop_Apron", 0.595, 0.965, -0.72, 0.72, 0.009, 0.008, 0.006, mat_secondary, 20, 8, False, True)
        make_armor_band("Warkop_ApronPocketShadow", 0.672, 0.684, -0.40, 0.40, 0.010, 0.011, 0.005, mat_seam_dark, 14, 2, False, False)
        make_armor_band("Warkop_ApronPocket", 0.680, 0.785, -0.40, 0.40, 0.012, 0.011, 0.005, mat_secondary, 14, 2, False, True)
        make_armor_band("Warkop_Tie", 0.755, 0.785, 0, 2 * math.pi, 0.010, 0.010, 0.006, mat_secondary, 38, 2, True, True)
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"Warkop_Strap_{s}", [(sx * 0.110, torso_front_y(sx * 0.110, 0.960, 0.009, body_w), 0.960, 0.95), (sx * 0.090, torso_front_y(sx * 0.090, 1.055, 0.009, body_w), 1.055, 0.95)], 0.008, mat_secondary, col_body)
        # Small cream towel draped over right shoulder (kept tightly inside torso outline)
        make_curve_obj(
            "Warkop_Towel",
            [
                (0.108 * body_w, torso_front_y(0.108 * body_w, 0.875, 0.007, body_w), 0.875, 0.90),
                (0.112 * body_w, torso_front_y(0.112 * body_w, 1.005, 0.008, body_w), 1.005, 1.05),
                (0.114 * body_w, torso_front_y(0.114 * body_w, 1.088, 0.008, body_w), 1.088, 1.05),
                (0.108 * body_w, 0.0, 1.105, 1.05),
                (0.114 * body_w, -torso_front_y(0.114 * body_w, 1.088, 0.008, body_w), 1.088, 1.05),
                (0.112 * body_w, -torso_front_y(0.112 * body_w, 1.005, 0.008, body_w), 1.005, 1.05),
                (0.108 * body_w, -torso_front_y(0.108 * body_w, 0.885, 0.007, body_w), 0.885, 0.90),
            ],
            0.013,
            mat_accent_matte,
            col_body,
        )
    elif ot == "office_casual":
        # Raka NPC: dark office trousers + slate sweater + white inner collar + lanyard
        make_lower_shell("NPC_Pants", 0.750, mat_secondary, 0.005, 0.002, True)
        make_armor_band("NPC_Belt", 0.742, 0.770, 0, 2 * math.pi, 0.008, 0.008, 0.006, mat_ink, 36, 2, True, True)
        make_armor_band("NPC_Collar", 1.032, 1.076, 0, 2 * math.pi, 0.006, 0.005, 0.006, mat_white_cloth, 36, 2, True, True)
        make_armor_band("NPC_Hem", 0.768, 0.808, 0, 2 * math.pi, 0.007, 0.007, 0.005, mat_primary_matte, 36, 2, True, True)
        for s, sx in [("L", -1), ("R", 1)]:
            make_curve_obj(f"NPC_Lanyard_{s}", [(sx * 0.068, torso_front_y(sx * 0.068, 1.062, 0.009, body_w), 1.062, 0.85), (sx * 0.032, torso_front_y(sx * 0.032, 0.945, 0.010, body_w), 0.945, 0.85), (0, torso_front_y(0, 0.865, 0.011, body_w), 0.865, 0.80)], 0.0055, mat_accent, col_body)
        add_prim("box", "NPC_ID", mat_white_cloth, col_body, (0, torso_front_y(0, 0.835, 0.012, body_w), 0.835), scale=(0.038, 0.007, 0.052))

    # --- 5F. HAND & BACK PROPS ---
    hp, bp = cfg["handprop"], cfg["backprop"]
    if hp == "kost_notebook":
        mat_nb = make_crisp_cel_mat(pfx + "Mat_NB", "#2E5B88", hex_shadow="#1B3654")
        mat_pen = make_crisp_cel_mat(pfx + "Mat_Pen", "#EAB308", hex_shadow="#A16207")
        hx, hy, hz = pose["handR"]
        npv = bpy.data.objects.new(pfx + "NB_Pivot", None)
        npv.location = (hx + 0.020, hy - 0.040, hz + 0.045)
        npv.rotation_euler = (0.28, -0.58, 0.35)
        link_part(npv, col_limbs)
        add_prim("box", "NB_Cover", mat_nb, col_limbs, (0, 0, 0), scale=(0.032, 0.165, 0.215), outline=(0.009, 0.7), parent_obj=npv)
        add_prim("box", "NB_Pages", mat_white_cloth, col_limbs, (0.004, -0.006, 0.002), scale=(0.022, 0.155, 0.205), parent_obj=npv)
        add_prim("cyl", "NB_Pen", mat_pen, col_limbs, (-0.022, -0.025, 0.025), (0.35, 0, 0), outline=(0.005, 0.7), parent_obj=npv, r=0.009, d=0.195, seg=10)
    elif hp == "folder_stack":
        mat_f1 = make_crisp_cel_mat(pfx + "Mat_F1", "#D97706", hex_shadow="#92400E")
        mat_f2 = make_crisp_cel_mat(pfx + "Mat_F2", "#DC2626", hex_shadow="#991B1B")
        mat_f3 = make_crisp_cel_mat(pfx + "Mat_F3", "#2563EB", hex_shadow="#1E3A8A")
        hx, hy, hz = pose["handR"]
        fpv = bpy.data.objects.new(pfx + "Folders_Pivot", None)
        fpv.location = (hx - 0.025, hy - 0.035, hz + 0.045)
        fpv.rotation_euler = (0.12, -0.06, -0.20)
        link_part(fpv, col_limbs)
        for idx, (fmat, dz, rotz) in enumerate([(mat_f1, -0.028, 0.06), (mat_f3, 0.0, -0.08), (mat_f2, 0.028, 0.05), (mat_f1, 0.056, -0.04)]):
            add_prim("box", f"RevFolder_{idx}", fmat, col_limbs, (0, 0, dz), (0, 0, rotz), scale=(0.185, 0.235, 0.024), outline=(0.007, 0.7), parent_obj=fpv)
            add_prim("box", f"RevPaper_{idx}", mat_white_cloth, col_limbs, (0.008, -0.008, dz + 0.002), (0, 0, rotz), scale=(0.175, 0.225, 0.014), parent_obj=fpv)
    elif hp == "coffee_tumbler":
        mat_cup = make_crisp_cel_mat(pfx + "Mat_Tumbler", "#8AE0C8", hex_shadow="#4AA88F")
        mat_sleeve = make_crisp_cel_mat(pfx + "Mat_Sleeve", "#C49A6C", hex_shadow="#85623E")
        hx, hy, hz = pose["handR"]
        tpv = bpy.data.objects.new(pfx + "Tumbler_Pivot", None)
        tpv.location = (hx, hy - 0.025, hz + 0.042)
        tpv.rotation_euler = (0.12, -0.08, 0.0)
        link_part(tpv, col_limbs)
        add_prim("cone", "Tumbler_Cup", mat_cup, col_limbs, (0, 0, 0), outline=(0.009, 0.68), parent_obj=tpv, r1=0.032, r2=0.046, d=0.140, seg=18)
        add_prim("cone", "Tumbler_Sleeve", mat_sleeve, col_limbs, (0, 0, -0.005), parent_obj=tpv, r1=0.038, r2=0.043, d=0.056, seg=18)
        add_prim("sphere", "Tumbler_Dome", mat_white_cloth, col_limbs, (0, 0, 0.072), scale=(0.047, 0.047, 0.028), outline=(0.007, 0.7), parent_obj=tpv)
        add_prim("cyl", "Tumbler_Straw", mat_primary, col_limbs, (0.008, 0, 0.118), (0, 0.16, 0), outline=(0.005, 0.7), parent_obj=tpv, r=0.007, d=0.095, seg=10)
    elif hp == "kopi_gelas":
        mat_glass_rib = make_crisp_cel_mat(pfx + "Mat_GlassRib", "#C8DCE2", hex_shadow="#7F98A3")
        mat_coffee = make_flat_mat(pfx + "Mat_BlackCoffee", "#22110A")
        hx, hy, hz = pose["handR"]
        kpv = bpy.data.objects.new(pfx + "Kopi_Pivot", None)
        kpv.location = (hx, hy - 0.032, hz + 0.028)
        kpv.rotation_euler = (0.20, 0.0, 0.0)
        link_part(kpv, col_limbs)
        add_prim("cyl", "Kopi_Saucer", mat_white_cloth, col_limbs, (0, 0, -0.046), outline=(0.007, 0.7), parent_obj=kpv, r=0.064, d=0.012, seg=18)
        add_prim("cyl", "Kopi_Glass", mat_glass_rib, col_limbs, (0, 0, -0.004), outline=(0.008, 0.68), parent_obj=kpv, r=0.038, d=0.078, seg=10)
        add_prim("cyl", "Kopi_Liquid", mat_coffee, col_limbs, (0, 0, 0.026), outline=(0.005, 0.7), parent_obj=kpv, r=0.036, d=0.030, seg=16)
    elif hp == "paper_coffee":
        mat_kraft = make_crisp_cel_mat(pfx + "Mat_Kraft", "#D6B792", hex_shadow="#967551")
        hx, hy, hz = pose["handR"]
        cpv = bpy.data.objects.new(pfx + "PaperCup_Pivot", None)
        cpv.location = (hx, hy - 0.025, hz + 0.025)
        cpv.rotation_euler = (0.15, 0, 0)
        link_part(cpv, col_limbs)
        add_prim("cone", "PaperCup_Body", mat_kraft, col_limbs, (0, 0, 0), outline=(0.008, 0.68), parent_obj=cpv, r1=0.028, r2=0.042, d=0.110, seg=16)
        add_prim("cyl", "PaperCup_Lid", mat_ink, col_limbs, (0, 0, 0.060), outline=(0.006, 0.7), parent_obj=cpv, r=0.044, d=0.016, seg=16)

    if bp == "backpack_full":
        dy = (body_w - 1.0) * TORSO_RY
        mat_bp = make_crisp_cel_mat(pfx + "Mat_BPFull", "#1E222B", hex_shadow="#0D0F14", shadow_cut=0.32)
        mat_bp_trim = make_crisp_cel_mat(pfx + "Mat_BPTrim", "#475063", hex_shadow="#252B36", shadow_cut=0.32)
        add_prim("sphere", "BPFull_Main", mat_bp, col_back, (0, 0.365 + dy, 0.855), scale=(0.186, 0.125, 0.215), outline=(0.017, 0.65))
        add_prim("sphere", "BPFull_Upper", mat_bp, col_back, (0, 0.382 + dy, 0.960), scale=(0.152, 0.095, 0.105), outline=(0.013, 0.65))
        add_prim("box", "BPFull_Pocket", mat_bp_trim, col_back, (0, 0.462 + dy, 0.785), scale=(0.205, 0.088, 0.125), outline=(0.012, 0.7))
        add_prim("box", "BPFull_Zipper", mat_metal, col_back, (0, 0.508 + dy, 0.822), scale=(0.175, 0.014, 0.014))
        add_prim("torus", "BPFull_Handle", mat_bp_trim, col_back, (0, 0.355 + dy, 1.078), (0.35, 0, 0), outline=(0.006, 0.7), maj=0.042, min=0.012)
    elif bp == "backpack":
        dy = (body_w - 1.0) * TORSO_RY
        add_prim("sphere", "Backpack_Main", mat_primary_matte, col_back, (0, 0.354 + dy, 0.855), scale=(0.162, 0.098, 0.188), outline=(0.016, 0.65))
        add_prim("box", "Backpack_Pocket", mat_secondary, col_back, (0, 0.425 + dy, 0.785), scale=(0.185, 0.075, 0.105), outline=(0.012, 0.7))
        add_prim("box", "Backpack_Trim", mat_accent, col_back, (0, 0.435 + dy, 0.915), scale=(0.200, 0.028, 0.028), outline=(0.007, 0.7))

    return root

# ====================================================================
# 6. STUDIO SCENE, 4-LAYER COMPOSITOR & RENDER RUNNER
# ====================================================================
def setup_4layer_3d_compositor(scene, env_collections=None, composite_env_pass=False):
    """
    Siapkan 4-View-Layer 2.5D Compositor identik dengan character_generator.html:
      VL_Body -> VL_Torso_Outline -> VL_Limbs_And_Back -> VL_Head
    Menjamin outline kepala selalu berada di atas outline torso & outfit, serta
    properti/lapisan outfit di VL_Body tertutup oleh outline torso saat berada di siluet.
    `env_collections` dirender pada VL_Body dan di-holdout pada 3 layer atas.
    Jika `composite_env_pass=True`, World Sky (`Env` pass dari `VL_Body`) dikompositkan di
    belakang `VL_Body` agar langit terbuka/jendela 3D tetap solid di atas `film_transparent=True`.
    """
    cols = ensure_collections(scene)
    scene.render.film_transparent = True
    env_names = [c.name if hasattr(c, "name") else str(c) for c in (env_collections or [])]

    def _get_or_create_vl(name, use_first=False):
        vl = scene.view_layers.get(name)
        if vl:
            return vl
        if use_first and len(scene.view_layers) > 0:
            scene.view_layers[0].name = name
            return scene.view_layers[0]
        return scene.view_layers.new(name=name)

    vl_body = _get_or_create_vl("VL_Body", use_first=True)
    vl_out = _get_or_create_vl("VL_Torso_Outline")
    vl_limbs = _get_or_create_vl("VL_Limbs_And_Back")
    vl_head = _get_or_create_vl("VL_Head")
    keep_names = {"VL_Body", "VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"}
    for vl in list(scene.view_layers):
        if vl.name not in keep_names:
            scene.view_layers.remove(vl)

    def set_flags(vl, cname, ex=False, ho=False):
        def _apply(lc):
            lc.exclude = ex
            if hasattr(lc, "holdout"):
                lc.holdout = ho
            for child in lc.children:
                _apply(child)
        for lc in vl.layer_collection.children:
            if lc.name == cname:
                _apply(lc)

    # 1. VL_Body: hanya interior torso + outfit + environment/lantai
    vl_body.use_pass_environment = bool(composite_env_pass)
    for c in ["Col_Rig_And_Lights", "Col_Body_And_Floor"] + env_names:
        set_flags(vl_body, c, False, False)
    for c in ["Col_Torso_Outline", "Col_Torso_Holdout", "Col_Torso_Outline_Holdout", "Col_Back_Props", "Col_Limbs_And_Props", "Col_Head"]:
        set_flags(vl_body, c, True, False)

    # 2. VL_Torso_Outline: cangkang outline torso di atas outfit, ter-holdout oleh torso & env depan
    for c in ["Col_Rig_And_Lights", "Col_Torso_Outline"]:
        set_flags(vl_out, c, False, False)
    set_flags(vl_out, "Col_Torso_Holdout", False, True)
    for c in env_names:
        set_flags(vl_out, c, False, True)
    for c in ["Col_Body_And_Floor", "Col_Torso_Outline_Holdout", "Col_Back_Props", "Col_Limbs_And_Props", "Col_Head"]:
        set_flags(vl_out, c, True, False)

    # 3. VL_Limbs_And_Back: back props + tangan/kaki + hand props, ter-holdout oleh torso + outline + env
    for c in ["Col_Rig_And_Lights", "Col_Back_Props", "Col_Limbs_And_Props"]:
        set_flags(vl_limbs, c, False, False)
    set_flags(vl_limbs, "Col_Torso_Holdout", False, True)
    set_flags(vl_limbs, "Col_Torso_Outline_Holdout", False, True)
    for c in env_names:
        set_flags(vl_limbs, c, False, True)
    for c in ["Col_Body_And_Floor", "Col_Torso_Outline", "Col_Head"]:
        set_flags(vl_limbs, c, True, False)

    # 4. VL_Head: kepala + outline dagu/pipi + rambut + ekspresi (ZERO torso/torso-outline holdout!)
    for c in ["Col_Rig_And_Lights", "Col_Head"]:
        set_flags(vl_head, c, False, False)
    set_flags(vl_head, "Col_Limbs_And_Props", False, True)
    set_flags(vl_head, "Col_Back_Props", False, True)
    for c in env_names:
        set_flags(vl_head, c, False, True)
    for c in ["Col_Body_And_Floor", "Col_Torso_Outline", "Col_Torso_Holdout", "Col_Torso_Outline_Holdout"]:
        set_flags(vl_head, c, True, False)

    scene.use_nodes = True
    cn, cl = scene.node_tree.nodes, scene.node_tree.links
    cn.clear()
    r1 = cn.new("CompositorNodeRLayers"); r1.scene = scene; r1.layer = vl_body.name
    r2 = cn.new("CompositorNodeRLayers"); r2.scene = scene; r2.layer = vl_out.name
    r3 = cn.new("CompositorNodeRLayers"); r3.scene = scene; r3.layer = vl_limbs.name
    r4 = cn.new("CompositorNodeRLayers"); r4.scene = scene; r4.layer = vl_head.name
    a1 = cn.new("CompositorNodeAlphaOver")
    a2 = cn.new("CompositorNodeAlphaOver")
    a3 = cn.new("CompositorNodeAlphaOver")
    co = cn.new("CompositorNodeComposite")
    if composite_env_pass:
        a0 = cn.new("CompositorNodeAlphaOver")
        cl.new(r1.outputs["Env"], a0.inputs[1]); cl.new(r1.outputs["Image"], a0.inputs[2])
        cl.new(a0.outputs["Image"], a1.inputs[1])
    else:
        cl.new(r1.outputs["Image"], a1.inputs[1])
    cl.new(r2.outputs["Image"], a1.inputs[2])
    cl.new(a1.outputs["Image"], a2.inputs[1]); cl.new(r3.outputs["Image"], a2.inputs[2])
    cl.new(a2.outputs["Image"], a3.inputs[1]); cl.new(r4.outputs["Image"], a3.inputs[2])
    cl.new(a3.outputs["Image"], co.inputs["Image"])
    return cols

def reset_studio_scene(res_x=720, res_y=960, bg_hex="#B3B8C2", floor_radius=6.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 8

    world = bpy.data.worlds.new("StudioWorld_Senin1Pct")
    scene.world = world
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    wn.clear()
    w_out = wn.new("ShaderNodeOutputWorld")
    w_bg = wn.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    w_bg.inputs["Strength"].default_value = 0.0
    wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    cols = ensure_collections(scene)
    col_body = cols["Col_Body_And_Floor"]
    col_rig = cols["Col_Rig_And_Lights"]

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=28.0, location=(0, 0, 1.0))
    dome = bpy.context.active_object
    dome.name = "Studio_Backdrop"
    dome.data.materials.append(make_flat_mat("Mat_BG", bg_hex))
    dome.visible_shadow = False
    dome.visible_diffuse = False
    dome.visible_glossy = False
    move_to_col(dome, col_body)

    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=floor_radius, depth=0.05, location=(0, 0, -0.025))
    fl = bpy.context.active_object
    fl.name = "Studio_Floor"
    fl.data.materials.append(make_crisp_cel_mat("Mat_Floor", "#3E434D", hex_shadow="#252830", no_hi=True, isolated_2d=False))
    move_to_col(fl, col_body)

    cols = setup_4layer_3d_compositor(scene)
    return scene, cols, col_rig

def add_camera_and_sun(scene, col_rig, pivot_loc=(0, 0, 0.90), cam_dist=3.30, lens=50.0, light_angle=-34):
    pivot = bpy.data.objects.new("Turnaround_Pivot", None)
    pivot.location = pivot_loc
    col_rig.objects.link(pivot)
    bpy.ops.object.camera_add(location=(pivot_loc[0], pivot_loc[1] - cam_dist, pivot_loc[2]), rotation=(math.radians(90), 0, 0))
    cam = bpy.context.active_object
    cam.data.lens = lens
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36.0
    cam.parent = pivot
    cam.matrix_parent_inverse = pivot.matrix_world.inverted()
    move_to_col(cam, col_rig)
    scene.camera = cam

    bpy.ops.object.light_add(type="SUN", location=(-2.0, -2.5, 3.0), rotation=(math.radians(52), math.radians(6), math.radians(light_angle)))
    sun = bpy.context.active_object
    sun.data.energy = 3.1416
    sun.data.angle = math.radians(0.6)
    sun.parent = pivot
    sun.matrix_parent_inverse = pivot.matrix_world.inverted()
    move_to_col(sun, col_rig)
    return pivot, sun

def convert_materials_for_cycles_cel(scene):
    """Konversi material EEVEE ShaderToRGB & backface_culling agar render identik di Cycles CPU."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.transparent_max_bounces = 16
    scene.render.film_transparent = True

    sun_nodes = []
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        n, l = mat.node_tree.nodes, mat.node_tree.links

        if mat.use_backface_culling and not mat.get("_cycles_bf_wrapped"):
            out_node = next((nd for nd in n if nd.type == "OUTPUT_MATERIAL"), None)
            if out_node and out_node.inputs["Surface"].is_linked:
                orig_sock = out_node.inputs["Surface"].links[0].from_socket
                geo = n.new("ShaderNodeNewGeometry")
                lp = n.new("ShaderNodeLightPath")
                inv_bf = n.new("ShaderNodeMath"); inv_bf.operation = "SUBTRACT"
                inv_bf.inputs[0].default_value = 1.0
                l.new(geo.outputs["Backfacing"], inv_bf.inputs[1])
                ink_mask = n.new("ShaderNodeMath"); ink_mask.operation = "MULTIPLY"
                l.new(lp.outputs["Is Camera Ray"], ink_mask.inputs[0])
                l.new(inv_bf.outputs["Value"], ink_mask.inputs[1])
                ink_bin = n.new("ShaderNodeMath"); ink_bin.operation = "GREATER_THAN"
                ink_bin.inputs[1].default_value = 0.5
                l.new(ink_mask.outputs["Value"], ink_bin.inputs[0])
                transp = n.new("ShaderNodeBsdfTransparent")
                mix_sh = n.new("ShaderNodeMixShader")
                l.new(ink_bin.outputs["Value"], mix_sh.inputs["Fac"])
                l.new(transp.outputs["BSDF"], mix_sh.inputs[1])
                l.new(orig_sock, mix_sh.inputs[2])
                l.new(mix_sh.outputs["Shader"], out_node.inputs["Surface"])
                mat["_cycles_bf_wrapped"] = True

        if mat.get("char_cel_25d", False):
            continue

        s2rgb_nodes = [nd for nd in n if nd.type == "SHADERTORGB"]
        if not s2rgb_nodes:
            continue

        geo = n.new("ShaderNodeNewGeometry")
        sun_vec = n.new("ShaderNodeCombineXYZ")
        sun_vec.name = "Cycles_SunDir"
        sun_vec.inputs["X"].default_value = 0.45
        sun_vec.inputs["Y"].default_value = -0.65
        sun_vec.inputs["Z"].default_value = 0.61
        sun_nodes.append(sun_vec)

        dot_n = n.new("ShaderNodeVectorMath")
        dot_n.operation = "DOT_PRODUCT"
        l.new(geo.outputs["Normal"], dot_n.inputs[0])
        l.new(sun_vec.outputs["Vector"], dot_n.inputs[1])
        ndl = n.new("ShaderNodeMath")
        ndl.operation = "MAXIMUM"
        ndl.inputs[1].default_value = 0.0
        l.new(dot_n.outputs["Value"], ndl.inputs[0])

        for s2r in s2rgb_nodes:
            if not s2r.inputs["Shader"].is_linked:
                continue
            src_shader = s2r.inputs["Shader"].links[0].from_node
            bw_targets = []
            for lk in list(s2r.outputs["Color"].links):
                if lk.to_node.type == "RGBTOBW":
                    for lk2 in list(lk.to_node.outputs["Val"].links):
                        bw_targets.append(lk2.to_socket)
                else:
                    bw_targets.append(lk.to_socket)

            if src_shader.type == "BSDF_GLOSSY":
                rough = float(src_shader.inputs["Roughness"].default_value)
                add_v = n.new("ShaderNodeVectorMath"); add_v.operation = "ADD"
                l.new(sun_vec.outputs["Vector"], add_v.inputs[0])
                l.new(geo.outputs["Incoming"], add_v.inputs[1])
                h_norm = n.new("ShaderNodeVectorMath"); h_norm.operation = "NORMALIZE"
                l.new(add_v.outputs["Vector"], h_norm.inputs[0])
                ndh_dot = n.new("ShaderNodeVectorMath"); ndh_dot.operation = "DOT_PRODUCT"
                l.new(geo.outputs["Normal"], ndh_dot.inputs[0])
                l.new(h_norm.outputs["Vector"], ndh_dot.inputs[1])
                ndh = n.new("ShaderNodeMath"); ndh.operation = "MAXIMUM"; ndh.inputs[1].default_value = 0.0
                l.new(ndh_dot.outputs["Value"], ndh.inputs[0])
                pwr = n.new("ShaderNodeMath"); pwr.operation = "POWER"
                pwr.inputs[1].default_value = 8.0 + 56.0 * max(0.0, min(1.0, 1.0 - rough))
                l.new(ndh.outputs["Value"], pwr.inputs[0])
                gate = n.new("ShaderNodeMath"); gate.operation = "GREATER_THAN"; gate.inputs[1].default_value = 0.12
                l.new(ndl.outputs["Value"], gate.inputs[0])
                spec_g = n.new("ShaderNodeMath"); spec_g.operation = "MULTIPLY"
                l.new(pwr.outputs["Value"], spec_g.inputs[0])
                l.new(gate.outputs["Value"], spec_g.inputs[1])
                for ts in bw_targets:
                    l.new(spec_g.outputs["Value"], ts)
            else:
                for ts in bw_targets:
                    l.new(ndl.outputs["Value"], ts)

    return sun_nodes

def update_cycles_sun_dir(sun_obj, sun_nodes):
    bpy.context.view_layer.update()
    ldir = (sun_obj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    for sn in sun_nodes:
        sn.inputs["X"].default_value = ldir.x
        sn.inputs["Y"].default_value = ldir.y
        sn.inputs["Z"].default_value = ldir.z

def save_concat_png(paths, out_path, axis=1):
    imgs = []
    for p in paths:
        im = bpy.data.images.load(p)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        imgs.append(arr.reshape((h, w, 4)))
        bpy.data.images.remove(im)
    combined = np.concatenate(imgs, axis=axis)
    ch, cw, _ = combined.shape
    si = bpy.data.images.new("Combined_Out", width=cw, height=ch, alpha=True)
    si.colorspace_settings.name = "Non-Color"
    si.pixels.foreach_set(combined.ravel())
    si.filepath_raw = out_path
    si.file_format = "PNG"
    si.save()
    bpy.data.images.remove(si)

def export_json_presets(base_dir):
    preset_dir = os.path.join(base_dir, "presets")
    os.makedirs(preset_dir, exist_ok=True)
    all_out = {}
    for key in CAST_ORDER:
        cfg = dict(CHARACTER_PRESETS[key])
        cfg["activeCastId"] = key
        all_out[key] = cfg
        with open(os.path.join(preset_dir, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    with open(os.path.join(preset_dir, "senin_1pct_cast.json"), "w", encoding="utf-8") as f:
        json.dump(all_out, f, indent=2)
    print("Exported JSON presets to:", preset_dir)

def render_individual_turnarounds(base_dir, engine="cycles_cpu"):
    blend_dir = os.path.join(base_dir, "blend")
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(blend_dir, exist_ok=True)
    os.makedirs(render_dir, exist_ok=True)

    front_paths = []
    for key in CAST_ORDER:
        scene, cols, col_rig = reset_studio_scene(res_x=720, res_y=960)
        cfg = CHARACTER_PRESETS[key]
        h_scale = cfg["heightCm"] / 165.0
        build_character(key, collections=cols)
        pivot, sun = add_camera_and_sun(scene, col_rig, pivot_loc=(0, 0, 0.90 * h_scale), cam_dist=3.30 * (0.25 + 0.75 * h_scale), light_angle=cfg["lightAngle"])

        blend_path = os.path.join(blend_dir, f"char_{key}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print("Saved blend:", blend_path)

        sun_nodes = convert_materials_for_cycles_cel(scene) if engine == "cycles_cpu" else []

        view_paths = []
        for f_idx, deg, tag in [(1, 0.0, "front"), (2, 90.0, "side"), (3, 180.0, "back")]:
            scene.frame_set(f_idx)
            pivot.rotation_euler = (0, 0, math.radians(deg))
            if sun_nodes:
                update_cycles_sun_dir(sun, sun_nodes)
            fp = os.path.join(render_dir, f"_tmp_{key}_{tag}.png")
            scene.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            view_paths.append(fp)
            if tag == "front":
                front_fp = os.path.join(render_dir, f"front_{key}.png")
                if os.path.exists(front_fp):
                    os.remove(front_fp)
                os.replace(fp, front_fp)
                view_paths[-1] = front_fp
                front_paths.append(front_fp)

        sheet_path = os.path.join(render_dir, f"turnaround_{key}.png")
        save_concat_png(view_paths, sheet_path, axis=1)
        print("Rendered turnaround:", sheet_path)
        for vp in view_paths[1:]:
            if os.path.exists(vp):
                os.remove(vp)

    # Build 2x3 Evaluation Grid (Top row: Bima, Bu Ratna, Pak Hendra; Bottom row: Dina, Mas Agung, Raka NPC)
    top_row = os.path.join(render_dir, "_tmp_row_top.png")
    bot_row = os.path.join(render_dir, "_tmp_row_bot.png")
    save_concat_png(front_paths[0:3], top_row, axis=1)
    save_concat_png(front_paths[3:6], bot_row, axis=1)
    grid_path = os.path.join(render_dir, "cast_evaluation_grid.png")
    save_concat_png([bot_row, top_row], grid_path, axis=0)
    print("Saved evaluation grid:", grid_path)
    for tmp in [top_row, bot_row] + front_paths:
        if os.path.exists(tmp):
            os.remove(tmp)

def render_scale_lineup(base_dir, engine="cycles_cpu"):
    blend_dir = os.path.join(base_dir, "blend")
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(blend_dir, exist_ok=True)
    os.makedirs(render_dir, exist_ok=True)

    scene, cols, col_rig = reset_studio_scene(res_x=1920, res_y=1080, floor_radius=9.0)
    col_body = cols["Col_Body_And_Floor"]

    x_positions = [-2.25, -1.35, -0.45, 0.45, 1.35, 2.25]
    for key, x_pos in zip(CAST_ORDER, x_positions):
        build_character(key, location=(x_pos, 0.0, 0.0), collections=cols)

    mat_guide = make_flat_mat("Mat_Height_Guide", "#64748B")
    guide_bars = []
    for label, cm in [("154", 154.0), ("168", 168.0), ("178", 178.0)]:
        z_g = 1.696 * (cm / 165.0)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 1.25, z_g))
        bar = bpy.context.active_object
        bar.name = f"HeightGuide_{label}cm"
        bar.scale = (5.8, 0.006, 0.008)
        bpy.ops.object.transform_apply(scale=True)
        bar.data.materials.append(mat_guide)
        move_to_col(bar, col_body)
        guide_bars.append(bar)

    pivot, sun = add_camera_and_sun(scene, col_rig, pivot_loc=(0.0, 0.0, 0.92), cam_dist=6.8, lens=44.0, light_angle=-34)

    blend_path = os.path.join(blend_dir, "cast_lineup.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print("Saved lineup blend:", blend_path)

    sun_nodes = convert_materials_for_cycles_cel(scene) if engine == "cycles_cpu" else []

    for f_idx, deg, fname in [(1, 0.0, "cast_lineup_front.png"), (2, 180.0, "cast_lineup_back.png")]:
        scene.frame_set(f_idx)
        pivot.rotation_euler = (0, 0, math.radians(deg))
        if sun_nodes:
            update_cycles_sun_dir(sun, sun_nodes)
        for b in guide_bars:
            b.hide_render = (deg != 0.0)
        fp = os.path.join(render_dir, fname)
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        print("Rendered lineup:", fp)

def render_outline_stress_test(base_dir, engine="cycles_cpu"):
    """
    4-View-Layer 3D Environment scene stress test:
    Menguji hierarki outline 4-layer (outline kepala selalu di atas outline torso & outfit,
    outfit terkunci di dalam outline torso) pada sudut 3/4 (±38°) di depan latar 3D terang.
    """
    render_dir = os.path.join(base_dir, "renders")
    os.makedirs(render_dir, exist_ok=True)

    panel_paths = []
    panels = [
        ("left", [("bima", -0.38, 0.0, math.radians(-38.0)), ("bu_ratna", 0.38, 0.0, math.radians(38.0))]),
        ("right", [("dina", -0.38, 0.0, math.radians(-38.0)), ("pak_hendra", 0.38, 0.0, math.radians(38.0))]),
    ]

    for tag, pair in panels:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        except Exception:
            scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x = 720
        scene.render.resolution_y = 960
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.film_transparent = True
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"

        world = bpy.data.worlds.new("StressWorld_3D")
        scene.world = world
        world.use_nodes = True
        wn, wl = world.node_tree.nodes, world.node_tree.links
        wn.clear()
        w_out = wn.new("ShaderNodeOutputWorld")
        w_bg = wn.new("ShaderNodeBackground")
        w_bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        w_bg.inputs["Strength"].default_value = 0.0
        wl.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

        cols = ensure_collections(scene)
        col_rig = cols["Col_Rig_And_Lights"]
        col_env = bpy.data.collections.new("Col_Env")
        scene.collection.children.link(col_env)

        # Sky dome + bright corridor wall + floor in Col_Env
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=28.0, location=(0.0, 0.0, 1.0))
        dome = bpy.context.active_object
        dome.name = "Stress_SkyDome"
        dome.data.materials.append(make_flat_mat("Mat_StressDome", "#F4EEDB"))
        dome.visible_shadow = False
        dome.visible_diffuse = False
        dome.visible_glossy = False
        move_to_col(dome, col_env)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.2, 1.5))
        wall = bpy.context.active_object
        wall.name = "Stress_Wall"
        wall.scale = (10.0, 0.2, 5.0)
        bpy.ops.object.transform_apply(scale=True)
        wall.data.materials.append(make_flat_mat("Mat_StressWall", "#F5EED8"))
        wall.visible_shadow = False
        move_to_col(wall, col_env)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 2.1, 1.05))
        stripe = bpy.context.active_object
        stripe.name = "Stress_WallStripe"
        stripe.scale = (10.0, 0.22, 0.14)
        bpy.ops.object.transform_apply(scale=True)
        stripe.data.materials.append(make_flat_mat("Mat_StressStripe", "#F5B82E"))
        stripe.visible_shadow = False
        move_to_col(stripe, col_env)

        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=8.0, depth=0.05, location=(0.0, 0.0, -0.025))
        fl = bpy.context.active_object
        fl.name = "Stress_Floor"
        fl.data.materials.append(make_crisp_cel_mat("Mat_StressFloor", "#9CA3AF", hex_shadow="#6B7280", no_hi=True, isolated_2d=False))
        move_to_col(fl, col_env)

        for key, px, py, rz in pair:
            build_character(key, location=(px, py, 0.0), rot_z=rz, collections=cols, single_layer_3d=False)

        setup_4layer_3d_compositor(scene, env_collections=[col_env])

        bpy.ops.object.camera_add(location=(0.0, -2.75, 1.08), rotation=(math.radians(88.5), 0.0, 0.0))
        cam = bpy.context.active_object
        cam.data.lens = 45.0
        cam.data.sensor_fit = "VERTICAL"
        cam.data.sensor_height = 36.0
        move_to_col(cam, col_rig)
        scene.camera = cam

        bpy.ops.object.light_add(type="SUN", location=(-2.0, -2.5, 3.0), rotation=(math.radians(52), math.radians(6), math.radians(-34)))
        sun = bpy.context.active_object
        sun.data.energy = 3.1416
        sun.data.angle = math.radians(0.6)
        move_to_col(sun, col_rig)

        if engine == "cycles_cpu":
            sun_nodes = convert_materials_for_cycles_cel(scene)
            update_cycles_sun_dir(sun, sun_nodes)

        fp = os.path.join(render_dir, f"_tmp_stress_{tag}.png")
        scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        panel_paths.append(fp)

    out_path = os.path.join(render_dir, "outline_stress_test_34.png")
    save_concat_png(panel_paths, out_path, axis=1)
    print("Saved 3/4 single-layer outline stress test:", out_path)
    for tmp in panel_paths:
        if os.path.exists(tmp):
            os.remove(tmp)

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Senin 1% Character Builder & Renderer")
    parser.add_argument("--mode", choices=["all", "turnarounds", "lineup", "stress_test"], default="all")
    parser.add_argument("--engine", choices=["cycles_cpu", "eevee"], default="cycles_cpu")
    args = parser.parse_args(argv)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    export_json_presets(base_dir)
    if args.mode in ("all", "turnarounds"):
        render_individual_turnarounds(base_dir, engine=args.engine)
    if args.mode in ("all", "lineup"):
        render_scale_lineup(base_dir, engine=args.engine)
    if args.mode in ("all", "stress_test"):
        render_outline_stress_test(base_dir, engine=args.engine)

if __name__ == "__main__":
    main()
