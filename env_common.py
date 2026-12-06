"""
Shared 3D Stylized Cel-Shaded Environment & Set Dressing Helpers for "Senin 1%"
(Blender 4.2+ bpy, 1.0 BU = 1.0 m).

Mendukung:
  - Hirarki 10-30-60 (`Arch_Shell`, `L1_Hero`, `L2_Storytelling`, `L3_MicroClutter`, `Dynamic_Animated`)
  - Hirarki ketebalan outline (`OUTLINE_HERO = 0.009`, `OUTLINE_CTX = 0.005`, `OUTLINE_MICRO = 0.0`)
  - Shader cel-shaded bertekstur prosedural ilustratif (wood, plaster_peel, ceramic_tile,
    concrete_office, asphalt_wet, tarpaulin_weave, fabric_crumpled, metal_brushed,
    paper_grid, foliage, plain_noise) dengan opsi `wet_puddle` untuk pantulan aspal basah
  - Konversi EEVEE Next -> Cycles CPU Toon + OpenImageDenoise agar render headless akurat
  - Primitif chunky ber-bevel, kurva kabel, sheet kain berlipat, teks 3D, dan grid 2x2 evaluator
"""

import math
import os
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Euler, Matrix


# ====================================================================
# 1. CONSTANTS & SCENE UTILITIES
# ====================================================================
OUTLINE_HERO = 0.009
OUTLINE_CTX = 0.005
OUTLINE_MICRO = 0.0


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
    return "#{:02x}{:02x}{:02x}".format(cl(r + (1.0 - r) * mix_w), cl(g + (1.0 - g) * mix_w), cl(b + (1.0 - b) * mix_w))


def reset_env_scene(res_x=720, res_y=540):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    if not scene.world:
        scene.world = bpy.data.worlds.new("Env_World")
    return scene


def ensure_col(name, parent=None, scene=None):
    scene = scene or bpy.context.scene
    col = bpy.data.collections.get(name)
    if not col:
        col = bpy.data.collections.new(name)
        if parent is None:
            scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def ensure_env_hierarchy(root_name="Col_Env", scene=None):
    """Buat root collection environment beserta sub-collection 10-30-60."""
    scene = scene or bpy.context.scene
    root = ensure_col(root_name, parent=None, scene=scene)
    sub_names = ["Arch_Shell", "L1_Hero", "L2_Storytelling", "L3_MicroClutter", "Dynamic_Animated"]
    subs = {}
    for sn in sub_names:
        subs[sn] = ensure_col(f"{root_name}_{sn}", parent=root, scene=scene)
    return root, subs


def move_to_col(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def set_smooth(obj):
    if obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True


# ====================================================================
# 2. STYLIZED CEL MATERIALS, PROCEDURAL TEXTURES & WORLD SKY
# ====================================================================
def make_outline_mat(name="Mat_Env_Outline_Ink", hex_color="#111319"):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*hex_to_linear(hex_color), 1.0)
    emit.inputs["Strength"].default_value = 1.0
    l.new(emit.outputs["Emission"], out.inputs["Surface"])
    mat.use_backface_culling = True
    if hasattr(mat, "use_backface_culling_shadow"):
        mat.use_backface_culling_shadow = True
    return mat


def make_emissive_mat(name, hex_color, strength=3.5):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*hex_to_linear(hex_color), 1.0)
    emit.inputs["Strength"].default_value = float(strength)
    l.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_glass_mat(name="Mat_Glass_Clear", hex_tint="#CFEBF2", alpha=0.22):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    transp = n.new("ShaderNodeBsdfTransparent")
    transp.inputs["Color"].default_value = (*hex_to_linear(lift_hex(hex_tint, 0.45)), 1.0)
    gloss = n.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Color"].default_value = (*hex_to_linear(hex_tint), 1.0)
    gloss.inputs["Roughness"].default_value = 0.08
    mix1 = n.new("ShaderNodeMixShader")
    mix1.inputs["Fac"].default_value = float(alpha)
    lp = n.new("ShaderNodeLightPath")
    mix_sh = n.new("ShaderNodeMixShader")
    l.new(transp.outputs["BSDF"], mix1.inputs[1])
    l.new(gloss.outputs["BSDF"], mix1.inputs[2])
    l.new(lp.outputs["Is Shadow Ray"], mix_sh.inputs["Fac"])
    l.new(mix1.outputs["Shader"], mix_sh.inputs[1])
    l.new(transp.outputs["BSDF"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def make_translucent_fx_mat(name, hex_color="#F8FAFC", alpha=0.28, emission_strength=1.2):
    """Material transparan non-shadow untuk uap kopi, rintik hujan, dan god-ray sunbeam."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    transp = n.new("ShaderNodeBsdfTransparent")
    transp.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    emit = n.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*hex_to_linear(hex_color), 1.0)
    emit.inputs["Strength"].default_value = float(emission_strength)

    lp = n.new("ShaderNodeLightPath")
    cam_gate = n.new("ShaderNodeMath")
    cam_gate.operation = "MULTIPLY"
    cam_gate.inputs[1].default_value = float(alpha)
    l.new(lp.outputs["Is Camera Ray"], cam_gate.inputs[0])

    mix_sh = n.new("ShaderNodeMixShader")
    l.new(cam_gate.outputs["Value"], mix_sh.inputs["Fac"])
    l.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    l.new(emit.outputs["Emission"], mix_sh.inputs[2])
    l.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def _build_procedural_tex_fac(n, l, tc_out, tex_kind, tex_scale):
    """Bangun node tekstur prosedural ilustratif -> socket Fac [0..1]."""
    mp = n.new("ShaderNodeMapping")
    l.new(tc_out, mp.inputs["Vector"])

    if tex_kind == "wood":
        mp.inputs["Scale"].default_value = (tex_scale * 0.65, tex_scale * 4.2, tex_scale * 0.65)
        wv = n.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 3.4
        wv.inputs["Distortion"].default_value = 5.8
        wv.inputs["Detail"].default_value = 4.5
        l.new(mp.outputs["Vector"], wv.inputs["Vector"])
        return wv.outputs["Fac"]

    if tex_kind == "plaster_peel":
        ns = n.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = tex_scale
        ns.inputs["Detail"].default_value = 6.5
        ns.inputs["Roughness"].default_value = 0.68
        cr = n.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.41
        cr.color_ramp.elements[1].position = 0.56
        l.new(mp.outputs["Vector"], ns.inputs["Vector"])
        l.new(ns.outputs["Fac"], cr.inputs["Fac"])
        return cr.outputs["Color"]

    if tex_kind == "ceramic_tile":
        brk = n.new("ShaderNodeTexBrick")
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = tex_scale
        brk.inputs["Brick Width"].default_value = 0.5
        brk.inputs["Row Height"].default_value = 0.5
        brk.inputs["Mortar Size"].default_value = 0.032
        brk.inputs["Mortar Smooth"].default_value = 0.08
        brk.inputs["Color1"].default_value = (0.94, 0.94, 0.94, 1.0)
        brk.inputs["Color2"].default_value = (0.84, 0.85, 0.86, 1.0)
        brk.inputs["Mortar"].default_value = (0.14, 0.14, 0.16, 1.0)
        l.new(mp.outputs["Vector"], brk.inputs["Vector"])
        return brk.outputs["Color"]

    if tex_kind == "concrete_office":
        brk = n.new("ShaderNodeTexBrick")
        brk.offset = 0.5
        brk.inputs["Scale"].default_value = tex_scale
        brk.inputs["Brick Width"].default_value = 0.6
        brk.inputs["Row Height"].default_value = 0.6
        brk.inputs["Mortar Size"].default_value = 0.018
        brk.inputs["Color1"].default_value = (0.92, 0.92, 0.92, 1.0)
        brk.inputs["Color2"].default_value = (0.76, 0.78, 0.82, 1.0)
        brk.inputs["Mortar"].default_value = (0.25, 0.27, 0.32, 1.0)
        l.new(mp.outputs["Vector"], brk.inputs["Vector"])
        return brk.outputs["Color"]

    if tex_kind == "asphalt_wet":
        vr = n.new("ShaderNodeTexVoronoi")
        vr.inputs["Scale"].default_value = tex_scale * 5.2
        l.new(mp.outputs["Vector"], vr.inputs["Vector"])
        ns = n.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = tex_scale * 0.75
        ns.inputs["Detail"].default_value = 5.5
        l.new(mp.outputs["Vector"], ns.inputs["Vector"])
        mx = n.new("ShaderNodeMath")
        mx.operation = "MULTIPLY_ADD"
        mx.inputs[1].default_value = 0.42
        l.new(vr.outputs["Distance"], mx.inputs[0])
        l.new(ns.outputs["Fac"], mx.inputs[2])
        return mx.outputs["Value"]

    if tex_kind in ("tarpaulin_weave", "fabric_crumpled"):
        wv = n.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "DIAGONAL" if tex_kind == "tarpaulin_weave" else "X"
        wv.inputs["Scale"].default_value = tex_scale * (1.2 if tex_kind == "tarpaulin_weave" else 0.75)
        wv.inputs["Distortion"].default_value = 1.2 if tex_kind == "tarpaulin_weave" else 3.4
        l.new(mp.outputs["Vector"], wv.inputs["Vector"])
        return wv.outputs["Fac"]

    if tex_kind == "metal_brushed":
        mp.inputs["Scale"].default_value = (tex_scale * 4.5, tex_scale * 0.5, tex_scale * 0.5)
        ns = n.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 3.5
        ns.inputs["Detail"].default_value = 3.0
        l.new(mp.outputs["Vector"], ns.inputs["Vector"])
        return ns.outputs["Fac"]

    if tex_kind == "paper_grid":
        brk = n.new("ShaderNodeTexBrick")
        brk.offset = 0.0
        brk.inputs["Scale"].default_value = tex_scale * 2.0
        brk.inputs["Mortar Size"].default_value = 0.04
        brk.inputs["Color1"].default_value = (0.96, 0.96, 0.96, 1.0)
        brk.inputs["Color2"].default_value = (0.86, 0.88, 0.92, 1.0)
        brk.inputs["Mortar"].default_value = (0.45, 0.55, 0.70, 1.0)
        l.new(mp.outputs["Vector"], brk.inputs["Vector"])
        return brk.outputs["Color"]

    if tex_kind == "foliage":
        vr = n.new("ShaderNodeTexVoronoi")
        vr.inputs["Scale"].default_value = tex_scale * 1.5
        l.new(mp.outputs["Vector"], vr.inputs["Vector"])
        return vr.outputs["Distance"]

    ns = n.new("ShaderNodeTexNoise")
    ns.inputs["Scale"].default_value = tex_scale
    ns.inputs["Detail"].default_value = 4.2
    l.new(mp.outputs["Vector"], ns.inputs["Vector"])
    return ns.outputs["Fac"]


def make_stylized_mat(
    name,
    hex_base,
    tex_kind="plain_noise",
    hex_alt=None,
    tex_scale=4.0,
    tex_mix=0.28,
    glossy=False,
    gloss_strength=0.22,
    wet_puddle=False,
    wet_strength=0.58,
    shadow_cut=0.38,
    hi_cut=0.74,
):
    """Shader 3-level cel-shaded dengan tekstur prosedural ilustratif + metadata Cycles Toon."""
    existing = bpy.data.materials.get(name)
    if existing:
        return existing

    if hex_alt is None:
        hex_alt = shift_hex(hex_base, 0.78, 0.25)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["env_stylized"] = True
    mat["env_glossy"] = bool(glossy)
    mat["env_gloss_strength"] = float(gloss_strength)
    mat["env_wet_puddle"] = bool(wet_puddle)
    mat["env_wet_strength"] = float(wet_strength)

    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")

    # 1. Tekstur prosedural ilustratif -> Tex_BaseColor
    tc = n.new("ShaderNodeTexCoord")
    fac_sock = _build_procedural_tex_fac(n, l, tc.outputs["Object"], tex_kind, tex_scale)

    tex_mix_node = n.new("ShaderNodeMix")
    tex_mix_node.name = "Tex_BaseColor"
    tex_mix_node.data_type = "RGBA"
    tex_mix_node.clamp_factor = True
    t_cols = [s for s in tex_mix_node.inputs if s.type == "RGBA"]
    t_out = [s for s in tex_mix_node.outputs if s.type == "RGBA"][0]
    t_cols[0].default_value = (*hex_to_linear(hex_base), 1.0)
    t_cols[1].default_value = (*hex_to_linear(hex_alt), 1.0)

    fac_mul = n.new("ShaderNodeMath")
    fac_mul.operation = "MULTIPLY"
    fac_mul.inputs[1].default_value = float(tex_mix)
    l.new(fac_sock, fac_mul.inputs[0])
    l.new(fac_mul.outputs["Value"], tex_mix_node.inputs[0])

    # 2. EEVEE Next 3-tone Cel Shader (Cool shadow / Mid / Highlight)
    diff = n.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = n.new("ShaderNodeShaderToRGB")
    bw = n.new("ShaderNodeRGBToBW")
    ramp = n.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = max(0.02, shadow_cut - 0.025)
    cr.elements[0].color = (*hex_to_linear("#687496"), 1.0)
    cr.elements[1].position = min(0.96, shadow_cut + 0.025)
    cr.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    e1 = cr.elements.new(max(shadow_cut + 0.05, hi_cut - 0.025))
    e1.color = (1.0, 1.0, 1.0, 1.0)
    e2 = cr.elements.new(min(0.99, hi_cut + 0.025))
    e2.color = (1.24, 1.22, 1.16, 1.0)

    l.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    l.new(s2r.outputs["Color"], bw.inputs["Color"])
    l.new(bw.outputs["Val"], ramp.inputs["Fac"])

    cel_mul = n.new("ShaderNodeMix")
    cel_mul.data_type = "RGBA"
    cel_mul.blend_type = "MULTIPLY"
    cel_mul.inputs[0].default_value = 1.0
    m_cols = [s for s in cel_mul.inputs if s.type == "RGBA"]
    m_out = [s for s in cel_mul.outputs if s.type == "RGBA"][0]
    l.new(t_out, m_cols[0])
    l.new(ramp.outputs["Color"], m_cols[1])

    emit = n.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0

    if glossy or wet_puddle:
        gloss = n.new("ShaderNodeBsdfGlossy")
        gloss.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        gloss.inputs["Roughness"].default_value = 0.08 if wet_puddle else 0.24
        gs2r, gbw = n.new("ShaderNodeShaderToRGB"), n.new("ShaderNodeRGBToBW")
        gramp = n.new("ShaderNodeValToRGB")
        g_val = wet_strength if wet_puddle else gloss_strength
        gramp.color_ramp.elements[0].position, gramp.color_ramp.elements[0].color = 0.16, (0, 0, 0, 1)
        gramp.color_ramp.elements[1].position, gramp.color_ramp.elements[1].color = 0.28, (g_val, g_val, g_val, 1)
        gadd = n.new("ShaderNodeMix")
        gadd.data_type = "RGBA"
        gadd.blend_type = "ADD"
        gadd.inputs[0].default_value = 1.0
        ga_cols = [s for s in gadd.inputs if s.type == "RGBA"]
        ga_out = [s for s in gadd.outputs if s.type == "RGBA"][0]
        l.new(gloss.outputs["BSDF"], gs2r.inputs["Shader"])
        l.new(gs2r.outputs["Color"], gbw.inputs["Color"])
        l.new(gbw.outputs["Val"], gramp.inputs["Fac"])
        l.new(m_out, ga_cols[0])
        l.new(gramp.outputs["Color"], ga_cols[1])
        l.new(ga_out, emit.inputs["Color"])
    else:
        l.new(m_out, emit.inputs["Color"])

    l.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_painterly_sky_world(
    scene,
    zenith_hex,
    horizon_hex,
    nadir_hex,
    sun_hex=None,
    sun_dir=(0.45, 0.70, 0.28),
    strength=1.0,
    clouds=True,
    cloud_hex="#FFF8EC",
    cloud_shadow_hex="#BAC3D8",
    cloud_scale=2.2,
    cloud_coverage=0.48,
):
    """Langit gradasi painterly + awan stylized prosedural + cakram matahari hangat."""
    if not scene.world:
        scene.world = bpy.data.worlds.new("Env_World")
    w = scene.world
    w.use_nodes = True
    wn, wl = w.node_tree.nodes, w.node_tree.links
    wn.clear()

    out = wn.new("ShaderNodeOutputWorld")
    bg = wn.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(strength)

    tc = wn.new("ShaderNodeTexCoord")
    sep = wn.new("ShaderNodeSeparateXYZ")
    wl.new(tc.outputs["Generated"], sep.inputs["Vector"])

    grad = wn.new("ShaderNodeValToRGB")
    cr = grad.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (*hex_to_linear(nadir_hex), 1.0)
    cr.elements[1].position = 0.48
    cr.elements[1].color = (*hex_to_linear(horizon_hex), 1.0)
    ehi = cr.elements.new(0.84)
    ehi.color = (*hex_to_linear(zenith_hex), 1.0)

    map_z = wn.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = -0.35
    map_z.inputs["From Max"].default_value = 0.85
    wl.new(sep.outputs["Z"], map_z.inputs["Value"])
    wl.new(map_z.outputs["Result"], grad.inputs["Fac"])

    sky_col_sock = grad.outputs["Color"]

    if sun_hex:
        sdir = Vector(sun_dir).normalized()
        dot_s = wn.new("ShaderNodeVectorMath")
        dot_s.operation = "DOT_PRODUCT"
        dot_s.inputs[1].default_value = (sdir.x, sdir.y, sdir.z)
        wl.new(tc.outputs["Generated"], dot_s.inputs[0])

        sramp = wn.new("ShaderNodeValToRGB")
        sramp.color_ramp.elements[0].position, sramp.color_ramp.elements[0].color = 0.80, (0, 0, 0, 1)
        sramp.color_ramp.elements[1].position, sramp.color_ramp.elements[1].color = 0.97, (*hex_to_linear(sun_hex), 1.0)
        wl.new(dot_s.outputs["Value"], sramp.inputs["Fac"])

        sadd = wn.new("ShaderNodeMix")
        sadd.data_type = "RGBA"
        sadd.blend_type = "ADD"
        sadd.inputs[0].default_value = 0.72
        s_cols = [s for s in sadd.inputs if s.type == "RGBA"]
        s_out = [s for s in sadd.outputs if s.type == "RGBA"][0]
        wl.new(sky_col_sock, s_cols[0])
        wl.new(sramp.outputs["Color"], s_cols[1])
        sky_col_sock = s_out

    if clouds:
        z_clamp = wn.new("ShaderNodeMath"); z_clamp.operation = "MAXIMUM"
        z_clamp.inputs[1].default_value = 0.03
        wl.new(sep.outputs["Z"], z_clamp.inputs[0])

        denom = wn.new("ShaderNodeMath"); denom.operation = "ADD"
        denom.inputs[1].default_value = 0.16
        wl.new(z_clamp.outputs["Value"], denom.inputs[0])

        ux = wn.new("ShaderNodeMath"); ux.operation = "DIVIDE"
        wl.new(sep.outputs["X"], ux.inputs[0]); wl.new(denom.outputs["Value"], ux.inputs[1])
        uy = wn.new("ShaderNodeMath"); uy.operation = "DIVIDE"
        wl.new(sep.outputs["Y"], uy.inputs[0]); wl.new(denom.outputs["Value"], uy.inputs[1])

        uv_comb = wn.new("ShaderNodeCombineXYZ")
        wl.new(ux.outputs["Value"], uv_comb.inputs["X"])
        wl.new(uy.outputs["Value"], uv_comb.inputs["Y"])

        c_noise = wn.new("ShaderNodeTexNoise")
        c_noise.inputs["Scale"].default_value = float(cloud_scale)
        c_noise.inputs["Detail"].default_value = 7.0
        c_noise.inputs["Roughness"].default_value = 0.56
        c_noise.inputs["Distortion"].default_value = 0.25
        wl.new(uv_comb.outputs["Vector"], c_noise.inputs["Vector"])

        cov = max(0.25, min(0.75, float(cloud_coverage)))
        edge_lo = max(0.32, 0.94 - cov * 0.68)
        edge_hi = min(0.95, edge_lo + 0.14)
        c_ramp = wn.new("ShaderNodeValToRGB")
        c_ramp.color_ramp.elements[0].position, c_ramp.color_ramp.elements[0].color = edge_lo, (0, 0, 0, 1)
        c_ramp.color_ramp.elements[1].position, c_ramp.color_ramp.elements[1].color = edge_hi, (0.94, 0.94, 0.94, 1)
        wl.new(c_noise.outputs["Fac"], c_ramp.inputs["Fac"])

        h_fade = wn.new("ShaderNodeMapRange")
        h_fade.clamp = True
        h_fade.inputs["From Min"].default_value = 0.015
        h_fade.inputs["From Max"].default_value = 0.15
        h_fade.inputs["To Min"].default_value = 0.0
        h_fade.inputs["To Max"].default_value = 1.0
        wl.new(sep.outputs["Z"], h_fade.inputs["Value"])

        c_alpha = wn.new("ShaderNodeMath"); c_alpha.operation = "MULTIPLY"
        wl.new(c_ramp.outputs["Color"], c_alpha.inputs[0])
        wl.new(h_fade.outputs["Result"], c_alpha.inputs[1])

        c_shade = wn.new("ShaderNodeValToRGB")
        c_shade.color_ramp.elements[0].position, c_shade.color_ramp.elements[0].color = edge_lo, (*hex_to_linear(cloud_shadow_hex), 1.0)
        c_shade.color_ramp.elements[1].position, c_shade.color_ramp.elements[1].color = min(0.98, edge_hi + 0.12), (*hex_to_linear(cloud_hex), 1.0)
        wl.new(c_noise.outputs["Fac"], c_shade.inputs["Fac"])

        cmix = wn.new("ShaderNodeMix")
        cmix.data_type = "RGBA"
        c_cols = [s for s in cmix.inputs if s.type == "RGBA"]
        c_out = [s for s in cmix.outputs if s.type == "RGBA"][0]
        wl.new(c_alpha.outputs["Value"], cmix.inputs[0])
        wl.new(sky_col_sock, c_cols[0])
        wl.new(c_shade.outputs["Color"], c_cols[1])
        sky_col_sock = c_out

    mix_sky = wn.new("ShaderNodeMixShader")
    lp = wn.new("ShaderNodeLightPath")
    bg_amb = wn.new("ShaderNodeBackground")
    bg_amb.inputs["Strength"].default_value = max(0.18, float(strength) * 0.24)
    wl.new(sky_col_sock, bg.inputs["Color"])
    wl.new(sky_col_sock, bg_amb.inputs["Color"])
    wl.new(lp.outputs["Is Camera Ray"], mix_sky.inputs["Fac"])
    wl.new(bg_amb.outputs["Background"], mix_sky.inputs[1])
    wl.new(bg.outputs["Background"], mix_sky.inputs[2])
    wl.new(mix_sky.outputs["Shader"], out.inputs["Surface"])


def build_sky_clouds_3d(name_pfx, col, cloud_specs, top_hex="#FFF8EA", bot_hex="#CAD3E6", strength=1.10):
    m_name = f"Mat_Cloud3D_{top_hex.lstrip('#')}_{bot_hex.lstrip('#')}"
    mat = bpy.data.materials.get(m_name)
    if not mat:
        mat = bpy.data.materials.new(m_name)
        mat.use_nodes = True
        n, l = mat.node_tree.nodes, mat.node_tree.links
        n.clear()
        out = n.new("ShaderNodeOutputMaterial")
        tc = n.new("ShaderNodeTexCoord")
        sep = n.new("ShaderNodeSeparateXYZ")
        l.new(tc.outputs["Generated"], sep.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.18, (*hex_to_linear(bot_hex), 1.0)
        ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.78, (*hex_to_linear(top_hex), 1.0)
        l.new(sep.outputs["Z"], ramp.inputs["Fac"])
        emit = n.new("ShaderNodeEmission")
        emit.inputs["Strength"].default_value = float(strength)
        l.new(ramp.outputs["Color"], emit.inputs["Color"])
        l.new(emit.outputs["Emission"], out.inputs["Surface"])

    roots = []
    for idx, (cx, cy, cz, sx, sy, sz) in enumerate(cloud_specs):
        piv = bpy.data.objects.new(f"{name_pfx}Cloud_{idx}", None)
        piv.location = (cx, cy, cz)
        move_to_col(piv, col)
        puffs = [
            (0.0, 0.0, 0.28 * sz, 0.95 * sx, 0.72 * sy, 0.78 * sz),
            (-0.78 * sx, 0.05 * sy, 0.0, 0.74 * sx, 0.62 * sy, 0.56 * sz),
            (0.82 * sx, -0.05 * sy, 0.04 * sz, 0.78 * sx, 0.64 * sy, 0.60 * sz),
        ]
        for pi, (px, py, pz, rx, ry, rz) in enumerate(puffs):
            obj = add_sphere(f"{name_pfx}Cloud_{idx}_{pi}", mat, col, (px, py, pz), r=1.0, seg=12, rings=8, scale=(rx, ry, rz), parent=piv)
            obj.visible_shadow = False
        roots.append(piv)
    return roots


def convert_env_for_cycles_toon(scene, samples=20, keep_transparent=False):
    """Konversi shader cel environment EEVEE Next ke Cycles CPU Toon + Wet Puddle Glossy + OIDN."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.008
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 16
    scene.render.film_transparent = bool(keep_transparent)

    # Nonaktifkan OIDN denoiser pada layer 2.5D karakter murni agar garis outline ink tetap tajam
    pure_2d_layers = {"VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"}
    for vl in scene.view_layers:
        if hasattr(vl, "cycles") and hasattr(vl.cycles, "use_denoising"):
            vl.cycles.use_denoising = vl.name not in pure_2d_layers

    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        n, l = mat.node_tree.nodes, mat.node_tree.links
        out_node = next((nd for nd in n if nd.type == "OUTPUT_MATERIAL"), None)
        if not out_node:
            continue

        if mat.use_backface_culling and out_node.inputs["Surface"].is_linked:
            if not mat.get("_cycles_bf_wrapped"):
                orig_sock = out_node.inputs["Surface"].links[0].from_socket
                geo = n.new("ShaderNodeNewGeometry")
                lp = n.new("ShaderNodeLightPath")
                inv_bf = n.new("ShaderNodeMath"); inv_bf.operation = "SUBTRACT"
                inv_bf.inputs[0].default_value = 1.0
                l.new(geo.outputs["Backfacing"], inv_bf.inputs[1])
                ink_mask = n.new("ShaderNodeMath"); ink_mask.operation = "MULTIPLY"
                l.new(lp.outputs["Is Camera Ray"], ink_mask.inputs[0])
                l.new(inv_bf.outputs["Value"], ink_mask.inputs[1])
                transp = n.new("ShaderNodeBsdfTransparent")
                mix_sh = n.new("ShaderNodeMixShader")
                l.new(ink_mask.outputs["Value"], mix_sh.inputs["Fac"])
                l.new(transp.outputs["BSDF"], mix_sh.inputs[1])
                l.new(orig_sock, mix_sh.inputs[2])
                l.new(mix_sh.outputs["Shader"], out_node.inputs["Surface"])
                mat["_cycles_bf_wrapped"] = True
            continue

        tex_mix = n.get("Tex_BaseColor")
        if mat.get("env_stylized", False) and tex_mix and not mat.get("_cycles_env_converted"):
            # Hapus ShaderToRGB agar convert_materials_for_cycles_cel karakter tidak menimpa shader env
            for s2r in [nd for nd in list(n) if nd.type == "SHADERTORGB"]:
                n.remove(s2r)

            t_out = [s for s in tex_mix.outputs if s.type == "RGBA"][0]
            toon_diff = n.new("ShaderNodeBsdfToon")
            toon_diff.component = "DIFFUSE"
            toon_diff.inputs["Size"].default_value = 0.78
            toon_diff.inputs["Smooth"].default_value = 0.06
            l.new(t_out, toon_diff.inputs["Color"])

            if mat.get("env_wet_puddle", False):
                tc = next((nd for nd in n if nd.type == "TEX_COORD"), None) or n.new("ShaderNodeTexCoord")
                pns = n.new("ShaderNodeTexNoise")
                pns.inputs["Scale"].default_value = 1.4
                pns.inputs["Detail"].default_value = 5.0
                pns.inputs["Roughness"].default_value = 0.55
                l.new(tc.outputs["Object"], pns.inputs["Vector"])

                pramp = n.new("ShaderNodeValToRGB")
                pramp.color_ramp.elements[0].position = 0.45
                pramp.color_ramp.elements[0].color = (0.12, 0.12, 0.12, 1.0)
                pramp.color_ramp.elements[1].position = 0.56
                pramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
                l.new(pns.outputs["Fac"], pramp.inputs["Fac"])

                pmul = n.new("ShaderNodeMath"); pmul.operation = "MULTIPLY"
                pmul.inputs[1].default_value = float(mat.get("env_wet_strength", 0.58))
                l.new(pramp.outputs["Color"], pmul.inputs[0])

                wet_gloss = n.new("ShaderNodeBsdfGlossy")
                wet_gloss.inputs["Color"].default_value = (0.90, 0.94, 1.0, 1.0)
                wet_gloss.inputs["Roughness"].default_value = 0.065

                mix_w = n.new("ShaderNodeMixShader")
                l.new(pmul.outputs["Value"], mix_w.inputs["Fac"])
                l.new(toon_diff.outputs["BSDF"], mix_w.inputs[1])
                l.new(wet_gloss.outputs["BSDF"], mix_w.inputs[2])
                l.new(mix_w.outputs["Shader"], out_node.inputs["Surface"])
            elif mat.get("env_glossy", False):
                toon_gloss = n.new("ShaderNodeBsdfToon")
                toon_gloss.component = "GLOSSY"
                toon_gloss.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
                toon_gloss.inputs["Size"].default_value = 0.24
                toon_gloss.inputs["Smooth"].default_value = 0.04
                mix_g = n.new("ShaderNodeMixShader")
                mix_g.inputs["Fac"].default_value = float(mat.get("env_gloss_strength", 0.20))
                l.new(toon_diff.outputs["BSDF"], mix_g.inputs[1])
                l.new(toon_gloss.outputs["BSDF"], mix_g.inputs[2])
                l.new(mix_g.outputs["Shader"], out_node.inputs["Surface"])
            else:
                l.new(toon_diff.outputs["BSDF"], out_node.inputs["Surface"])

            mat["_cycles_env_converted"] = True
        elif not mat.get("char_cel_25d", False) and not mat.get("_cycles_env_converted"):
            has_s2r = any(nd.type == "SHADERTORGB" for nd in n)
            tex_img = next((nd for nd in n if nd.type == "TEX_IMAGE"), None)
            if has_s2r and tex_img is not None:
                has_gloss = any(nd.type == "BSDF_GLOSSY" for nd in n)
                for s2r in [nd for nd in list(n) if nd.type == "SHADERTORGB"]:
                    n.remove(s2r)

                toon_diff = n.new("ShaderNodeBsdfToon")
                toon_diff.component = "DIFFUSE"
                toon_diff.inputs["Size"].default_value = 0.82
                toon_diff.inputs["Smooth"].default_value = 0.06
                l.new(tex_img.outputs["Color"], toon_diff.inputs["Color"])

                amb_mul = n.new("ShaderNodeMix")
                amb_mul.data_type = "RGBA"
                amb_mul.blend_type = "MULTIPLY"
                amb_mul.inputs[0].default_value = 1.0
                amb_in = [s for s in amb_mul.inputs if s.type == "RGBA"]
                amb_out = [s for s in amb_mul.outputs if s.type == "RGBA"]
                l.new(tex_img.outputs["Color"], amb_in[0])
                amb_in[1].default_value = (0.52, 0.46, 0.40, 1.0)

                amb_emit = n.new("ShaderNodeEmission")
                amb_emit.inputs["Strength"].default_value = 0.72
                l.new(amb_out[0], amb_emit.inputs["Color"])

                mix_base = n.new("ShaderNodeMixShader")
                mix_base.inputs["Fac"].default_value = 0.35
                l.new(toon_diff.outputs["BSDF"], mix_base.inputs[1])
                l.new(amb_emit.outputs["Emission"], mix_base.inputs[2])
                cur_sock = mix_base.outputs["Shader"]

                if has_gloss:
                    toon_gloss = n.new("ShaderNodeBsdfToon")
                    toon_gloss.component = "GLOSSY"
                    toon_gloss.inputs["Color"].default_value = (1.0, 0.96, 0.90, 1.0)
                    toon_gloss.inputs["Size"].default_value = 0.22
                    toon_gloss.inputs["Smooth"].default_value = 0.05
                    mix_g = n.new("ShaderNodeMixShader")
                    mix_g.inputs["Fac"].default_value = 0.10
                    l.new(cur_sock, mix_g.inputs[1])
                    l.new(toon_gloss.outputs["BSDF"], mix_g.inputs[2])
                    cur_sock = mix_g.outputs["Shader"]

                l.new(cur_sock, out_node.inputs["Surface"])
                mat["_cycles_env_converted"] = True


def prepare_cycles_render(scene, samples=20, keep_transparent=False, sun_obj=None, has_characters=False):
    """Konversi aman untuk scene murni environment ataupun gabungan + karakter 2.5D."""
    convert_env_for_cycles_toon(scene, samples=samples, keep_transparent=keep_transparent)
    if has_characters:
        from characters_bpy import convert_materials_for_cycles_cel, update_cycles_sun_dir
        sun_nodes = convert_materials_for_cycles_cel(scene)
        if sun_obj and sun_nodes:
            update_cycles_sun_dir(sun_obj, sun_nodes)
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.008
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 16
    scene.render.film_transparent = bool(keep_transparent)

    # Nonaktifkan OIDN denoiser pada layer 2.5D karakter murni agar garis outline ink tetap tajam
    pure_2d_layers = {"VL_Torso_Outline", "VL_Limbs_And_Back", "VL_Head"}
    for vl in scene.view_layers:
        if hasattr(vl, "cycles") and hasattr(vl.cycles, "use_denoising"):
            vl.cycles.use_denoising = vl.name not in pure_2d_layers


# ====================================================================
# 3. CHUNKY GEOMETRY, OUTLINES, CABLES, TEXT & FX HELPERS
# ====================================================================
def add_ink_outline(obj, thickness, mat_outline=None):
    if not thickness or thickness <= 0.0005:
        return obj
    mat_outline = mat_outline or make_outline_mat()
    if len(obj.data.materials) == 0:
        obj.data.materials.append(make_stylized_mat("Mat_Default_Fallback", "#CCCCCC"))
    obj.data.materials.append(mat_outline)
    mod = obj.modifiers.new("Ink_Outline", "SOLIDIFY")
    mod.thickness = float(thickness)
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = 1
    return obj


def _build_bmesh_obj(name, bm, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), smooth=True, bevel=0.0, outline=0.0, mat_outline=None, parent=None):
    if scale != (1, 1, 1):
        bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m = bpy.data.meshes.new(name + "_M")
    bm.to_mesh(m)
    bm.free()
    if smooth:
        for p in m.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, m)
    obj.location = loc
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    if bevel and bevel > 0.0:
        bv = obj.modifiers.new("Bevel", "BEVEL")
        bv.width = float(bevel)
        bv.segments = 2
        bv.limit_method = "ANGLE"
    if outline and outline > 0:
        add_ink_outline(obj, outline, mat_outline)
    if parent:
        obj.parent = parent
    col.objects.link(obj)
    return obj


def add_box(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), size=(1, 1, 1), bevel=0.0, outline=0.0, mat_outline=None, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    return _build_bmesh_obj(name, bm, mat, col, loc=loc, rot=rot, scale=size, smooth=(bevel > 0), bevel=bevel, outline=outline, mat_outline=mat_outline, parent=parent)


def add_cyl(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), r=0.5, r2=None, d=1.0, seg=20, bevel=0.0, outline=0.0, mat_outline=None, parent=None, smooth=True):
    bm = bmesh.new()
    r2_use = r if r2 is None else r2
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=int(seg), radius1=float(r), radius2=float(r2_use), depth=float(d))
    return _build_bmesh_obj(name, bm, mat, col, loc=loc, rot=rot, smooth=smooth, bevel=bevel, outline=outline, mat_outline=mat_outline, parent=parent)


def add_cone(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), r1=0.5, r2=0.0, d=1.0, seg=18, outline=0.0, mat_outline=None, parent=None):
    return add_cyl(name, mat, col, loc=loc, rot=rot, r=r1, r2=max(0.001, r2), d=d, seg=seg, outline=outline, mat_outline=mat_outline, parent=parent)


def add_sphere(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), r=0.5, scale=(1, 1, 1), seg=18, rings=12, outline=0.0, mat_outline=None, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=int(seg), v_segments=int(rings), radius=float(r))
    return _build_bmesh_obj(name, bm, mat, col, loc=loc, rot=rot, scale=scale, smooth=True, outline=outline, mat_outline=mat_outline, parent=parent)


def add_torus(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), maj=0.5, min_r=0.08, seg=24, mseg=10, outline=0.0, mat_outline=None, parent=None):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=float(maj),
        minor_radius=float(min_r),
        major_segments=int(seg),
        minor_segments=int(mseg),
        location=loc,
        rotation=rot,
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    set_smooth(obj)
    if outline and outline > 0:
        add_ink_outline(obj, outline, mat_outline)
    if parent:
        obj.parent = parent
    move_to_col(obj, col)
    return obj


def add_curve_tube(name, pts, radius, mat, col, closed=False, outline=0.0, mat_outline=None, parent=None, bevel_res=5):
    c = bpy.data.curves.new(name + "_C", type="CURVE")
    c.dimensions = "3D"
    c.bevel_depth = float(radius)
    c.bevel_resolution = int(bevel_res)
    c.use_fill_caps = not closed
    s = c.splines.new("NURBS")
    s.points.add(len(pts) - 1)
    for i, pt in enumerate(pts):
        if len(pt) == 4:
            x, y, z, rm = pt
        else:
            x, y, z = pt
            rm = 1.0
        s.points[i].co = (x, y, z, 1.0)
        s.points[i].radius = float(rm)
    s.use_cyclic_u = closed
    s.use_endpoint_u = not closed
    s.order_u = min(3 if len(pts) < 4 else 4, len(pts))
    obj = bpy.data.objects.new(name, c)
    obj.data.materials.append(mat)
    if outline and outline > 0:
        obj.data.materials.append(mat_outline or make_outline_mat())
        md = obj.modifiers.new("Ink_Outline", "SOLIDIFY")
        md.thickness = float(outline)
        md.offset = 1.0
        md.use_flip_normals = True
        md.material_offset = 1
    if parent:
        obj.parent = parent
    col.objects.link(obj)
    return obj


def add_cable_catenary(name, p0, p1, sag, radius, mat, col, steps=9, outline=0.0, mat_outline=None, parent=None):
    pts = []
    v0, v1 = Vector(p0), Vector(p1)
    for i in range(steps):
        t = i / (steps - 1)
        p = v0.lerp(v1, t)
        p.z -= sag * 4.0 * t * (1.0 - t)
        pts.append((p.x, p.y, p.z, 1.0))
    return add_curve_tube(name, pts, radius, mat, col, closed=False, outline=outline, mat_outline=mat_outline, parent=parent, bevel_res=4)


def add_displaced_sheet(name, mat, col, loc=(0, 0, 0), rot=(0, 0, 0), size=(1.0, 1.0, 0.025), nx=18, ny=18, wave_amp=0.025, wave_freq=5.0, phase=0.0, outline=0.0, mat_outline=None, parent=None):
    """Sheet/kain/terpal/selimut berlipat gelombang alami."""
    bm = bmesh.new()
    sx, sy, thick = size
    grid = []
    for j in range(ny + 1):
        v = j / ny
        y = (v - 0.5) * sy
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * sx
            z = wave_amp * (math.sin(u * wave_freq * math.pi + phase) * 0.65 + math.cos(v * (wave_freq * 0.8) * math.pi - phase * 0.7) * 0.35)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = _build_bmesh_obj(name, bm, mat, col, loc=loc, rot=rot, smooth=True, parent=parent)
    sol = obj.modifiers.new("Thick", "SOLIDIFY")
    sol.thickness = float(thick)
    sol.offset = 0.0
    if outline and outline > 0:
        add_ink_outline(obj, outline, mat_outline)
    return obj


def add_text_3d(name, text, mat, col, loc=(0, 0, 0), rot=(math.pi * 0.5, 0, 0), size=0.14, extrude=0.012, align="CENTER", parent=None):
    cd = bpy.data.curves.new(name + "_Txt", type="FONT")
    cd.body = str(text)
    cd.size = float(size)
    cd.extrude = float(extrude)
    cd.bevel_depth = 0.002
    cd.align_x = align
    cd.align_y = "CENTER"
    obj = bpy.data.objects.new(name, cd)
    obj.location = loc
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    col.objects.link(obj)
    return obj


def add_god_ray_beam(name, col, loc, rot, r1=0.28, r2=0.82, length=3.8, hex_color="#FFE8A3", alpha=0.14):
    mat = make_translucent_fx_mat(f"Mat_GodRay_{hex_color.lstrip('#')}_{int(alpha * 100)}", hex_color, alpha=alpha, emission_strength=1.4)
    obj = add_cyl(name, mat, col, loc=loc, rot=rot, r=r1, r2=r2, d=length, seg=18)
    obj.visible_shadow = False
    obj.visible_diffuse = False
    obj.visible_glossy = False
    return obj


def add_potted_plant(name_pfx, loc, col, mat_pot, mat_leaf1, mat_leaf2=None, mat_flower=None, scale=1.0, seed=0, outline=OUTLINE_CTX, parent=None):
    rng = random.Random(seed)
    piv = bpy.data.objects.new(name_pfx + "Plant_Root", None)
    piv.location = loc
    piv.scale = (scale, scale, scale)
    if parent:
        piv.parent = parent
    move_to_col(piv, col)

    m_soil = make_stylized_mat("Mat_Env_Soil", "#3B281A", tex_kind="plain_noise")
    add_cyl(name_pfx + "Pot", mat_pot, col, (0, 0, 0.14), r=0.11, r2=0.165, d=0.28, seg=14, outline=outline, parent=piv)
    add_torus(name_pfx + "PotRim", mat_pot, col, (0, 0, 0.275), maj=0.166, min_r=0.015, seg=14, parent=piv)
    add_cyl(name_pfx + "Soil", m_soil, col, (0, 0, 0.26), r=0.145, d=0.025, seg=12, parent=piv)

    m_l2 = mat_leaf2 or mat_leaf1
    for i in range(9):
        ang = i * (2 * math.pi / 9.0) + rng.uniform(-0.18, 0.18)
        tilt = rng.uniform(0.32, 0.72)
        h = rng.uniform(0.24, 0.42)
        m_u = mat_leaf1 if i % 2 == 0 else m_l2
        add_box(
            f"{name_pfx}Leaf_{i}",
            m_u,
            col,
            (math.cos(ang) * 0.09, math.sin(ang) * 0.09, 0.28 + h * 0.35),
            (tilt * math.sin(ang), -tilt * math.cos(ang), ang),
            size=(0.065, 0.012, h),
            bevel=0.004,
            parent=piv,
        )
    if mat_flower:
        for fi in range(5):
            ang = fi * (2 * math.pi / 5.0) + 0.3
            rad = rng.uniform(0.08, 0.16)
            add_sphere(f"{name_pfx}Flower_{fi}", mat_flower, col, (math.cos(ang) * rad, math.sin(ang) * rad, rng.uniform(0.46, 0.62)), r=0.036, seg=8, rings=6, parent=piv)
    return piv


# ====================================================================
# 4. CAMERA & 2x2 EVALUATION GRID RENDERER
# ====================================================================
def point_camera_at(cam_obj, cam_loc, target_loc, lens=35.0):
    cam_obj.location = Vector(cam_loc)
    direction = (Vector(target_loc) - Vector(cam_loc)).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.lens = float(lens)
    cam_obj.data.sensor_fit = "HORIZONTAL"
    cam_obj.data.sensor_width = 36.0
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 180.0


def save_grid_2x2(tl_path, tr_path, bl_path, br_path, out_path):
    """Gabungkan 4 PNG ke grid 2x2 (buffer Blender terurut bawah-ke-atas)."""
    def load_arr(p):
        im = bpy.data.images.load(p)
        im.colorspace_settings.name = "Non-Color"
        w, h = im.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        return arr.reshape((h, w, 4))

    tl, tr, bl, br = load_arr(tl_path), load_arr(tr_path), load_arr(bl_path), load_arr(br_path)
    top_row = np.concatenate([tl, tr], axis=1)
    bot_row = np.concatenate([bl, br], axis=1)
    grid = np.concatenate([bot_row, top_row], axis=0)
    gh, gw, _ = grid.shape
    out_im = bpy.data.images.new("Grid_2x2", width=gw, height=gh, alpha=True)
    out_im.colorspace_settings.name = "Non-Color"
    out_im.pixels.foreach_set(grid.ravel())
    out_im.filepath_raw = out_path
    out_im.file_format = "PNG"
    out_im.save()
    bpy.data.images.remove(out_im)
