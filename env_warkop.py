"""
Lokasi 3: Warung Kopi Pinggir Jalan (Malam / Gerimis) — "Senin 1%"
(v3: Fix Procedural PNG Packaging Textures, Clear Fresnel Cel-Glass, Warm Counter Fill & Anti-Clipping)
Kompatibel penuh dengan env_common.py, Blender 4.2+, hierarchy Col_Env_Warkop, dan anchors.
"""

import math
import os
import random
import struct
import tempfile
import zlib
import bpy
import bmesh
import numpy as np
from env_common import (
    OUTLINE_HERO,
    OUTLINE_CTX,
    ensure_col,
    ensure_env_hierarchy,
    move_to_col,
    make_outline_mat,
    make_stylized_mat,
    make_emissive_mat,
    make_translucent_fx_mat,
    make_painterly_sky_world,
    add_box,
    add_cyl,
    add_cone,
    add_sphere,
    add_torus,
    add_curve_tube,
    add_cable_catenary,
    add_displaced_sheet,
    add_text_3d,
)


# ====================================================================
# PROPORTIONAL OUTLINE SCALES
# ====================================================================
OL_ARCH = min(OUTLINE_CTX, 0.0032)           # Tiang bambu, meja kayu, bangku, ruko, kanstin
OL_FURN = min(OUTLINE_HERO * 0.34, 0.0030)   # Kompor, teko, etalase, tabung LPG, mobil/motor
OL_PROP = min(OUTLINE_CTX * 0.40, 0.0019)    # Piring, radio, tempat tisu, pot, tempat sampah
OL_SMALL = min(OUTLINE_CTX * 0.22, 0.0011)   # Sachet, kaleng, botol, mie instan, pisang


# ====================================================================
# PROCEDURAL PACKAGING TEXTURE GENERATOR (Zero-Dep PNG -> bpy.data.images.load)
# ====================================================================

_FONT_5X7 = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "00000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _hex_rgba(h, a=1.0):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, a)


def _draw_rect(buf, x0, y0, x1, y1, rgba):
    h, w, _ = buf.shape
    ix0, ix1 = max(0, int(x0)), min(w, int(x1))
    iy0, iy1 = max(0, int(y0)), min(h, int(y1))
    if ix1 > ix0 and iy1 > iy0:
        buf[iy0:iy1, ix0:ix1] = rgba


def _draw_circle(buf, cx, cy, r, rgba):
    h, w, _ = buf.shape
    yy, xx = np.ogrid[:h, :w]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    buf[mask] = rgba


def _draw_text_centered(buf, text, cy, scale, rgba, shadow_rgba=None):
    h, w, _ = buf.shape
    txt = text.upper()
    char_w = 5 * scale
    gap = max(1, scale)
    total_w = len(txt) * char_w + max(0, len(txt) - 1) * gap
    sx = int((w - total_w) * 0.5)
    sy = int(cy - 3.5 * scale)
    for ci, ch in enumerate(txt):
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        gx = sx + ci * (char_w + gap)
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == "1":
                    if shadow_rgba is not None:
                        _draw_rect(buf, gx + rx * scale + 2, sy + ry * scale + 2, gx + (rx + 1) * scale + 2, sy + (ry + 1) * scale + 2, shadow_rgba)
                    _draw_rect(buf, gx + rx * scale, sy + ry * scale, gx + (rx + 1) * scale, sy + (ry + 1) * scale, rgba)


def _write_png_rgba(filepath, buf_top_down):
    """Tulis array float32 RGBA (H, W, 4) top-down menjadi PNG 8-bit valid (tanpa dependensi eksternal)."""
    h, w, _ = buf_top_down.shape
    rgba_u8 = np.clip(buf_top_down * 255.0 + 0.5, 0, 255).astype(np.uint8)
    raw_rows = b"".join(b"\x00" + rgba_u8[y].tobytes() for y in range(h))

    def _chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows, level=6))
        + _chunk(b"IEND", b"")
    )
    with open(filepath, "wb") as f:
        f.write(png_bytes)


def _load_procedural_image(name, buf_top_down):
    """Simpan PNG ke temp lalu load dengan bpy.data.images.load() agar 100% tampil di Blender 4.2 EEVEE."""
    tex_dir = os.path.join(tempfile.gettempdir(), "warkop_pkg_tex")
    os.makedirs(tex_dir, exist_ok=True)
    fpath = os.path.join(tex_dir, f"{name}.png")
    _write_png_rgba(fpath, buf_top_down)
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    img = bpy.data.images.load(fpath, check_existing=False)
    img.name = name
    img.colorspace_settings.name = "sRGB"
    img.pack()
    return img


def _make_packaged_cel_mat(name, img, glossy=True, gloss_strength=0.10):
    """Shader cel-shaded bertekstur kemasan dengan pencahayaan hangat terukur & warna tajam."""
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)

    uvm = nt.nodes.new("ShaderNodeUVMap")
    uvm.uv_map = "UVMap"
    uvm.location = (-660, 180)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-400, 180)
    tex.image = img
    tex.extension = "EXTEND"
    nt.links.new(uvm.outputs["UV"], tex.inputs["Vector"])

    # Stepped cel-light mask (warm ambient floor agar teks kemasan tetap terbaca jelas di malam hari)
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.location = (-660, -140)
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (-440, -140)
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    bw.location = (-240, -140)
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-40, -140)
    cr.color_ramp.interpolation = "LINEAR"
    cr.color_ramp.elements[0].position = 0.02
    cr.color_ramp.elements[0].color = (0.48, 0.42, 0.38, 1.0)
    cr.color_ramp.elements[1].position = 0.24
    cr.color_ramp.elements[1].color = (0.96, 0.87, 0.76, 1.0)
    e_hi = cr.color_ramp.elements.new(0.65)
    e_hi.color = (1.08, 0.98, 0.88, 1.0)

    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], bw.inputs["Color"])
    nt.links.new(bw.outputs["Val"], cr.inputs["Fac"])

    mix_mul = nt.nodes.new("ShaderNodeMix")
    mix_mul.data_type = "RGBA"
    mix_mul.blend_type = "MULTIPLY"
    mix_mul.inputs[0].default_value = 1.0
    mix_mul.location = (260, 80)
    mul_in = [s for s in mix_mul.inputs if s.type == "RGBA"]
    mul_out = [s for s in mix_mul.outputs if s.type == "RGBA"]
    nt.links.new(tex.outputs["Color"], mul_in[0])
    nt.links.new(cr.outputs["Color"], mul_in[1])

    final_col_sock = mul_out[0]

    if glossy and gloss_strength > 0.0:
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.location = (-440, -380)
        gl.inputs["Roughness"].default_value = 0.30
        gl_s2r = nt.nodes.new("ShaderNodeShaderToRGB")
        gl_s2r.location = (-240, -380)
        gl_bw = nt.nodes.new("ShaderNodeRGBToBW")
        gl_bw.location = (-40, -380)
        gl_cr = nt.nodes.new("ShaderNodeValToRGB")
        gl_cr.location = (120, -380)
        gl_cr.color_ramp.elements[0].position = 0.56
        gl_cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        gl_cr.color_ramp.elements[1].position = 0.68
        gl_cr.color_ramp.elements[1].color = (1.0, 0.94, 0.84, 1.0)

        nt.links.new(gl.outputs["BSDF"], gl_s2r.inputs["Shader"])
        nt.links.new(gl_s2r.outputs["Color"], gl_bw.inputs["Color"])
        nt.links.new(gl_bw.outputs["Val"], gl_cr.inputs["Fac"])

        mix_add = nt.nodes.new("ShaderNodeMix")
        mix_add.data_type = "RGBA"
        mix_add.blend_type = "ADD"
        mix_add.inputs[0].default_value = gloss_strength
        mix_add.location = (430, 40)
        add_in = [s for s in mix_add.inputs if s.type == "RGBA"]
        add_out = [s for s in mix_add.outputs if s.type == "RGBA"]
        nt.links.new(final_col_sock, add_in[0])
        nt.links.new(gl_cr.outputs["Color"], add_in[1])
        final_col_sock = add_out[0]

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (600, 40)
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(final_col_sock, emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def _make_cel_glass_mat(name, tint_hex="#DDF2FA", center_alpha=0.13, rim_ink=True, rim_alpha=0.86):
    """Shader kaca cel-shaded bening dengan garis siluet tinta Fresnel (0% backface hitam solid!)."""
    if name in bpy.data.materials:
        bpy.data.materials.remove(bpy.data.materials[name])
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.28
    lw.location = (-440, 80)

    cr_col = nt.nodes.new("ShaderNodeValToRGB")
    cr_col.location = (-160, 180)
    cr_col.color_ramp.elements[0].position = 0.0
    cr_col.color_ramp.elements[0].color = _hex_rgba(tint_hex)
    cr_col.color_ramp.elements[1].position = 0.64
    cr_col.color_ramp.elements[1].color = (0.98, 0.96, 0.90, 1.0)
    if rim_ink:
        e_ink = cr_col.color_ramp.elements.new(0.80)
        e_ink.color = _hex_rgba("#12151C")
    nt.links.new(lw.outputs["Facing"], cr_col.inputs["Fac"])

    cr_alp = nt.nodes.new("ShaderNodeValToRGB")
    cr_alp.location = (-160, -80)
    cr_alp.color_ramp.elements[0].position = 0.0
    cr_alp.color_ramp.elements[0].color = (center_alpha, center_alpha, center_alpha, 1.0)
    cr_alp.color_ramp.elements[1].position = 0.62
    cr_alp.color_ramp.elements[1].color = (center_alpha + 0.16, center_alpha + 0.16, center_alpha + 0.16, 1.0)
    if rim_ink:
        e_ra = cr_alp.color_ramp.elements.new(0.80)
        e_ra.color = (rim_alpha, rim_alpha, rim_alpha, 1.0)
    nt.links.new(lw.outputs["Facing"], cr_alp.inputs["Fac"])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (140, 180)
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (140, 20)
    emit.inputs["Strength"].default_value = 1.05
    nt.links.new(cr_col.outputs["Color"], emit.inputs["Color"])

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (400, 60)
    nt.links.new(cr_alp.outputs["Color"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    mat.use_backface_culling = True
    return mat


def _build_packaging_mat(name, bg_hex, band_hex, accent_hex, title, subtitle, kind="sachet", w=256, h=256):
    """Bangun tekstur grafis kemasan makanan/minuman beresolusi tajam."""
    buf = np.zeros((h, w, 4), dtype=np.float32)
    buf[:, :] = _hex_rgba(bg_hex)
    c_band = _hex_rgba(band_hex)
    c_acc = _hex_rgba(accent_hex)
    c_white = _hex_rgba("#FBF8F1")
    c_dark = _hex_rgba("#161412")
    c_gold = _hex_rgba("#F6C744")

    if kind == "sachet":
        _draw_rect(buf, 0, 0, w, 24, _hex_rgba("#C8CFD9"))
        _draw_rect(buf, 0, h - 24, w, h, _hex_rgba("#C8CFD9"))
        for gx in range(0, w, 8):
            _draw_rect(buf, gx, 0, gx + 4, 24, _hex_rgba("#9AA3B0"))
            _draw_rect(buf, gx, h - 24, gx + 4, h, _hex_rgba("#9AA3B0"))
        _draw_rect(buf, 0, 26, w, 34, c_gold)
        _draw_rect(buf, 12, 46, w - 12, 130, c_band)
        _draw_rect(buf, 16, 50, w - 16, 126, c_white)
        _draw_rect(buf, 20, 54, w - 20, 122, c_band)
        _draw_circle(buf, w * 0.5, 178, 38, c_acc)
        _draw_circle(buf, w * 0.5, 178, 30, c_white)
        _draw_circle(buf, w * 0.5, 178, 22, _hex_rgba("#3B1F11"))
        _draw_rect(buf, 16, h - 42, w - 16, h - 26, c_dark)
        _draw_text_centered(buf, title, 82, 5 if len(title) <= 5 else 4, c_white, c_dark)
        _draw_text_centered(buf, subtitle, 110, 3, c_gold, c_dark)
        _draw_text_centered(buf, "NET 25G", h - 34, 2, c_white)

    elif kind == "can":
        _draw_rect(buf, 0, 0, w, 18, c_gold)
        _draw_rect(buf, 0, h - 18, w, h, c_gold)
        _draw_rect(buf, 0, 22, w, 102, c_band)
        _draw_rect(buf, 0, 102, w, 112, c_gold)
        _draw_circle(buf, w * 0.5, 172, 46, c_white)
        _draw_circle(buf, w * 0.5, 172, 38, c_acc)
        _draw_text_centered(buf, title, 56, 5, c_white, c_dark)
        _draw_text_centered(buf, subtitle, 86, 3, c_gold, c_dark)
        _draw_text_centered(buf, "370G", 172, 3, c_white, c_dark)
        _draw_rect(buf, 10, 128, 60, 200, c_white)
        for bx in range(16, 56, 5):
            _draw_rect(buf, bx, 134, bx + (2 if bx % 2 == 0 else 3), 192, c_dark)

    elif kind == "noodle":
        _draw_rect(buf, 0, 0, 16, h, _hex_rgba("#CBD5E1"))
        _draw_rect(buf, w - 16, 0, w, h, _hex_rgba("#CBD5E1"))
        _draw_rect(buf, 16, 0, w - 16, 72, c_band)
        _draw_rect(buf, 16, 72, w - 16, 82, c_gold)
        _draw_circle(buf, w * 0.70, 136, 44, c_white)
        _draw_circle(buf, w * 0.70, 136, 35, _hex_rgba("#E09F24"))
        _draw_circle(buf, w * 0.65, 128, 12, _hex_rgba("#DC2626"))
        _draw_circle(buf, w * 0.76, 140, 11, _hex_rgba("#16A34A"))
        _draw_rect(buf, 26, 98, 118, 166, c_acc)
        _draw_rect(buf, 30, 102, 114, 162, c_white)
        _draw_rect(buf, 36, 116, 108, 148, c_band)
        _draw_text_centered(buf, title, 32, 5, c_white, c_dark)
        _draw_text_centered(buf, subtitle, 58, 3, c_gold, c_dark)

    elif kind == "bottle":
        _draw_rect(buf, 0, 0, w, 16, c_gold)
        _draw_rect(buf, 0, h - 16, w, h, c_gold)
        _draw_rect(buf, 22, 24, w - 22, h - 24, c_band)
        _draw_rect(buf, 28, 30, w - 28, h - 30, c_white)
        _draw_rect(buf, 32, 34, w - 32, 120, c_band)
        _draw_circle(buf, w * 0.5, 178, 36, c_acc)
        _draw_text_centered(buf, title, 64, 4, c_white, c_dark)
        _draw_text_centered(buf, subtitle, 98, 3, c_gold, c_dark)

    elif kind == "sticker":
        _draw_rect(buf, 0, 0, w, h, c_band)
        _draw_rect(buf, 8, 8, w - 8, h - 8, c_white)
        _draw_rect(buf, 14, 14, w - 14, h - 14, c_acc)
        _draw_rect(buf, 20, 20, w - 20, h - 20, c_white)
        _draw_text_centered(buf, title, h * 0.38, 4 if len(title) <= 6 else 3, c_band)
        _draw_text_centered(buf, subtitle, h * 0.72, 3, c_dark)

    elif kind == "menu":
        # Papan daftar menu warkop klasik
        _draw_rect(buf, 0, 0, w, h, c_band)
        _draw_rect(buf, 10, 10, w - 10, h - 10, _hex_rgba("#1E2923"))
        _draw_rect(buf, 10, 10, w - 10, 56, c_acc)
        _draw_text_centered(buf, "DAFTAR MENU", 33, 3, c_white, c_dark)
        _draw_text_centered(buf, "KOPI HITAM   4K", 86, 2, c_gold)
        _draw_text_centered(buf, "KOPI SUSU    5K", 118, 2, c_white)
        _draw_text_centered(buf, "MIE GORENG   8K", 150, 2, c_gold)
        _draw_text_centered(buf, "PISANG GRG   2K", 182, 2, c_white)
        _draw_text_centered(buf, "KERUPUK      2K", 214, 2, c_gold)

    img = _load_procedural_image("Img_" + name, buf)
    return _make_packaged_cel_mat("Mat_" + name, img, glossy=(kind not in ("sticker", "menu")), gloss_strength=0.10 if kind not in ("sticker", "menu") else 0.0)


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
    extra_mats=None,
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
    if extra_mats:
        for em in extra_mats:
            obj.data.materials.append(em)
    move_to_col(obj, col)
    if parent is not None:
        obj.parent = parent

    if outline > 0.0 and mat_outline is not None:
        mat_idx = len(obj.data.materials)
        obj.data.materials.append(mat_outline)
        mod = obj.modifiers.new("Outline_Solidify", type="SOLIDIFY")
        mod.thickness = outline
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.material_offset = mat_idx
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
    r_bot=0.10,
    r_top=0.12,
    height=0.20,
    wall=0.006,
    rim_flare=0.005,
    seg=24,
    outline=0.0,
    mat_outline=None,
    parent=None,
):
    """Wadah berongga untuk objek opak (pot, tong sampah, asbak) atau kaca bening (outline=0)."""
    bm = bmesh.new()
    safe_wall = max(wall, outline * 2.4 + 0.0018)
    rim_h = min(0.016, height * 0.14)
    r_in_top = max(0.006, r_top - safe_wall)
    r_in_bot = max(0.006, r_bot - safe_wall)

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
    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_outline, parent, outer_vert_indices=outer_ids)


def _add_clear_jar_shell(name, mat_glass, col, loc, r_bot=0.104, r_top=0.108, height=0.252, seg=28):
    """Cangkang luar stoples kaca bening (single-walled + Fresnel cel-ink rim agar isi 100% jernih!)."""
    bm = bmesh.new()
    prof = [
        (r_bot - 0.006, 0.0),
        (r_bot, 0.010),
        (r_top, height - 0.018),
        (r_top - 0.005, height),
    ]
    rings = []
    for r, z in prof:
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            ring.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, z)))
        rings.append(ring)
    for ri in range(len(rings) - 1):
        ra, rb = rings[ri], rings[ri + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    obj = _make_mesh_obj(name, bm, mat_glass, col, loc, smooth=True, outline=0.0)
    obj.visible_shadow = False
    return obj


def _add_fluted_belimbing_glass(name, mat_glass, col, loc):
    """Gelas belimbing 10-rusuk bening dengan Fresnel ink rim (isi kopi & crema terlihat jernih!)."""
    bm = bmesh.new()
    seg = 40
    flutes = 10
    prof = [
        (0.031, 0.000, 0.0010),
        (0.036, 0.014, 0.0032),
        (0.039, 0.046, 0.0034),
        (0.043, 0.078, 0.0022),
        (0.046, 0.104, 0.0003),
        (0.047, 0.110, 0.0000),
        (0.043, 0.110, 0.0000),
    ]
    rings = []
    for r_base, z, f_amp in prof:
        ring = []
        for i in range(seg):
            ang = 2.0 * math.pi * i / seg
            r = r_base + f_amp * math.cos(flutes * ang)
            ring.append(bm.verts.new((math.cos(ang) * r, math.sin(ang) * r, z)))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        ra, rb = rings[ri], rings[ri + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    obj = _make_mesh_obj(name, bm, mat_glass, col, loc, smooth=True, outline=0.0)
    obj.visible_shadow = False
    return obj


def _add_enamel_plate(name, mat, col, loc, r_bot=0.092, r_rim=0.142, h=0.026, outline=0.0, mat_out=None):
    """Piring kaleng/enamel cekung berbibir lebar."""
    bm = bmesh.new()
    seg = 28
    prof = [
        (r_bot, 0.000),
        (r_bot + 0.016, 0.006),
        (r_rim - 0.016, h - 0.006),
        (r_rim, h - 0.002),
        (r_rim + 0.004, h + 0.001),
        (r_rim - 0.014, h),
        (r_bot + 0.010, 0.009),
        (r_bot - 0.005, 0.006),
    ]
    rings = []
    for r, z in prof:
        ring = []
        for i in range(seg):
            ang = 2.0 * math.pi * i / seg
            ring.append(bm.verts.new((math.cos(ang) * r, math.sin(ang) * r, z)))
        rings.append(ring)
    for ri in range(len(rings) - 1):
        ra, rb = rings[ri], rings[ri + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bm.verts.index_update()
    outer_ids = [v.index for ri in range(5) for v in rings[ri]]
    return _make_mesh_obj(name, bm, mat, col, loc, smooth=True, outline=outline, mat_outline=mat_out, outer_vert_indices=outer_ids)


def _add_pisang_goreng(name, mat, col, loc, rot, outline, mat_out, seed=1):
    """Pisang goreng melengkung dengan permukaan tepung krispi bergelombang alami."""
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=4, use_grid_fill=True)

    p1 = rng.uniform(0.0, 6.28)
    for v in bm.verts:
        u = v.co.x * 2.0
        w = v.co.y * 2.0
        t = v.co.z * 2.0
        taper = max(0.35, 1.0 - 0.45 * (u * u))
        curve_y = 0.014 * (u * u)
        crispy = 0.0040 * math.sin(u * 9.0 + p1) * math.cos(w * 7.0) + 0.0024 * math.sin(u * 15.0 + t * 5.0)
        v.co.x = u * 0.062
        v.co.y = w * 0.026 * taper + curve_y + crispy
        v.co.z = t * 0.015 * taper + crispy * 0.8

    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_out)


def _add_kerupuk_disc(name, mat, col, loc, rot, seed=1):
    """Kerupuk putih mawar / uyel bergelombang tipis di dalam stoples."""
    rng = random.Random(seed)
    bm = bmesh.new()
    seg = 24
    rings_r = [0.014, 0.032, 0.048]
    c_v = bm.verts.new((0.0, 0.0, 0.004))
    rings = []
    ph = rng.uniform(0.0, 6.28)
    for ri, rad in enumerate(rings_r):
        ring = []
        for i in range(seg):
            a = 2.0 * math.pi * i / seg
            r_mod = rad * (1.0 + 0.14 * math.sin(6.0 * a + ph))
            z_mod = (0.0065 if ri > 0 else 0.002) * math.sin(5.0 * a + ph + ri)
            ring.append(bm.verts.new((math.cos(a) * r_mod, math.sin(a) * r_mod, z_mod)))
        rings.append(ring)
    for i in range(seg):
        ni = (i + 1) % seg
        bm.faces.new((c_v, rings[0][i], rings[0][ni]))
    for ri in range(len(rings) - 1):
        ra, rb = rings[ri], rings[ri + 1]
        for i in range(seg):
            ni = (i + 1) % seg
            bm.faces.new((ra[i], ra[ni], rb[ni], rb[i]))
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.006)
    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline=0.0)


def _add_uv_pillow_pouch(name, mat, col, loc, rot, sx=0.104, sy=0.024, sz=0.122, outline=0.0, mat_out=None, parent=None):
    """Kemasan pillow pouch (sachet kopi / mie instan) dengan tepi crimp & UV map presisi."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    nx, nz = 8, 10
    grid_f = []
    grid_b = []

    for k in range(nz + 1):
        v = k / nz
        z = (v - 0.5) * sz
        z_env = math.sin(max(0.0, min(1.0, (v - 0.10) / 0.80)) * math.pi)
        row_f = []
        row_b = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * sx
            x_env = math.sin(u * math.pi) ** 0.7
            bulge = (sy * 0.5) * z_env * x_env + 0.0016
            row_f.append(bm.verts.new((x, -bulge, z)))
            row_b.append(bm.verts.new((x, bulge, z)))
        grid_f.append(row_f)
        grid_b.append(row_b)

    def _make_uv_face(vs, uvs):
        f = bm.faces.new(vs)
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv

    for k in range(nz):
        v0, v1 = k / nz, (k + 1) / nz
        for i in range(nx):
            u0, u1 = i / nx, (i + 1) / nx
            _make_uv_face((grid_f[k][i], grid_f[k][i + 1], grid_f[k + 1][i + 1], grid_f[k + 1][i]), [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            _make_uv_face((grid_b[k][i + 1], grid_b[k][i], grid_b[k + 1][i], grid_b[k + 1][i + 1]), [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        _make_uv_face((grid_b[k][0], grid_f[k][0], grid_f[k + 1][0], grid_b[k + 1][0]), [(0, v0), (0, v0), (0, v1), (0, v1)])
        _make_uv_face((grid_f[k][nx], grid_b[k][nx], grid_b[k + 1][nx], grid_f[k + 1][nx]), [(1, v0), (1, v0), (1, v1), (1, v1)])
    for i in range(nx):
        u0, u1 = i / nx, (i + 1) / nx
        _make_uv_face((grid_b[0][i], grid_b[0][i + 1], grid_f[0][i + 1], grid_f[0][i]), [(u0, 0), (u1, 0), (u1, 0), (u0, 0)])
        _make_uv_face((grid_f[nz][i], grid_f[nz][i + 1], grid_b[nz][i + 1], grid_b[nz][i]), [(u0, 1), (u1, 1), (u1, 1), (u0, 1)])

    return _make_mesh_obj(name, bm, mat, col, loc, rot, True, outline, mat_out, parent)


def _add_uv_card(name, mat, col, loc, rot, sx, sz, parent=None):
    """Bidang kartu datar ber-UV menghadap -Y (untuk papan menu / poster)."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    v0 = bm.verts.new((-sx * 0.5, 0.0, -sz * 0.5))
    v1 = bm.verts.new((sx * 0.5, 0.0, -sz * 0.5))
    v2 = bm.verts.new((sx * 0.5, 0.0, sz * 0.5))
    v3 = bm.verts.new((-sx * 0.5, 0.0, sz * 0.5))
    f = bm.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_layer].uv = uv
    return _make_mesh_obj(name, bm, mat, col, loc, rot, False, outline=0.0, parent=parent)


def _add_uv_label_wrap(name, mat, col, loc, r, height, arc_span=2.0 * math.pi, center_ang=-math.pi * 0.5, seg=24, parent=None):
    """Wrap label ber-UV rapi melingkari kaleng, botol, atau stiker depan stoples."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    a0 = center_ang - arc_span * 0.5
    bot_v = []
    top_v = []
    for i in range(seg + 1):
        u = i / seg
        a = a0 + u * arc_span
        bot_v.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, 0.0)))
        top_v.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, height)))
    for i in range(seg):
        u0, u1 = i / seg, (i + 1) / seg
        f = bm.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
        for loop, uv in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]):
            loop[uv_layer].uv = uv
    return _make_mesh_obj(name, bm, mat, col, loc, smooth=True, outline=0.0, parent=parent)


def _add_milk_can(pfx, loc, col, mat_metal, mat_label, mat_dark, mat_out, outline):
    """Kaleng susu kental manis: bodi logam, bibir gulung atas-bawah, label grafis & 2 lubang tuang."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    move_to_col(piv, col)
    add_cyl(pfx + "_Body", mat_metal, col, (0.0, 0.0, 0.056), r=0.038, d=0.112, seg=22, outline=outline, mat_outline=mat_out, parent=piv)
    add_torus(pfx + "_RimBot", mat_metal, col, (0.0, 0.0, 0.003), maj=0.0385, min_r=0.0025, seg=22, parent=piv)
    add_torus(pfx + "_RimTop", mat_metal, col, (0.0, 0.0, 0.110), maj=0.0385, min_r=0.0025, seg=22, parent=piv)
    _add_uv_label_wrap(pfx + "_Label", mat_label, col, (0.0, 0.0, 0.008), r=0.0390, height=0.096, seg=24, parent=piv)
    add_box(pfx + "_Hole1", mat_dark, col, (0.0, -0.022, 0.1125), (0.0, 0.0, 0.4), size=(0.011, 0.008, 0.002), parent=piv)
    add_box(pfx + "_Hole2", mat_dark, col, (0.0, 0.022, 0.1125), (0.0, 0.0, -0.4), size=(0.009, 0.007, 0.002), parent=piv)
    return piv


def _add_condiment_bottle(pfx, loc, col, mat_glass, mat_cap, mat_label, mat_out, outline):
    """Botol kecap / saus sambal berleher lancip dengan label kemasan."""
    piv = bpy.data.objects.new(pfx + "_Piv", None)
    piv.location = loc
    move_to_col(piv, col)
    add_cyl(pfx + "_Base", mat_glass, col, (0.0, 0.0, 0.058), r=0.028, d=0.116, seg=18, outline=outline, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_Shoulder", mat_glass, col, (0.0, 0.0, 0.136), r=0.028, r2=0.013, d=0.042, seg=18, outline=outline * 0.8, mat_outline=mat_out, parent=piv)
    add_cyl(pfx + "_Neck", mat_glass, col, (0.0, 0.0, 0.174), r=0.013, d=0.036, seg=14, parent=piv)
    add_cyl(pfx + "_Cap", mat_cap, col, (0.0, 0.0, 0.198), r=0.0145, d=0.018, seg=14, parent=piv)
    _add_uv_label_wrap(pfx + "_Label", mat_label, col, (0.0, 0.0, 0.022), r=0.0290, height=0.072, seg=20, parent=piv)
    return piv


def _add_single_striped_tarp(name, mat_blue, mat_orange, col, loc, rot, sx=4.85, sy=3.45, nx=24, ny=16, outline=0.0, mat_out=None):
    """Satu mesh kanopi terpal kontinu bergaris biru-oranye (bebas tumpang tindih)."""
    bm = bmesh.new()
    verts = []
    for j in range(ny + 1):
        v = j / ny
        y = (v - 0.5) * sy
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - 0.5) * sx
            sag = -0.026 * abs(math.sin(u * 3.0 * math.pi)) * math.sin(v * math.pi)
            wave = 0.016 * math.sin(u * 7.5 + v * 4.5)
            row.append(bm.verts.new((x, y, sag + wave)))
        verts.append(row)

    for j in range(ny):
        for i in range(nx):
            f = bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))
            u_mid = (i + 0.5) / nx
            f.material_index = 0 if (0.24 <= u_mid <= 0.76) else 1

    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.014)
    return _make_mesh_obj(name, bm, mat_blue, col, loc, rot, True, outline, mat_out, extra_mats=[mat_orange])


def _add_tropical_potted_plant(pfx, loc, col, mat_pot, mat_soil, mat_leaf1, mat_leaf2, mat_out, outline, seed=33):
    """Pot tanah liat/plastik berongga dengan daun tropis melengkung alami."""
    rng = random.Random(seed)
    piv = bpy.data.objects.new(pfx + "Plant_Pivot", None)
    piv.location = loc
    move_to_col(piv, col)

    _add_hollow_vessel(pfx + "Pot", mat_pot, col, (0.0, 0.0, 0.0), r_bot=0.115, r_top=0.158, height=0.28, wall=0.012, rim_flare=0.012, seg=20, outline=outline, mat_outline=mat_out, parent=piv)
    add_sphere(pfx + "Soil", mat_soil, col, (0.0, 0.0, 0.245), scale=(0.138, 0.138, 0.028), seg=12, rings=8, parent=piv)

    for li in range(9):
        ang = li * (2.0 * math.pi / 9.0) + rng.uniform(-0.20, 0.20)
        h_stem = rng.uniform(0.24, 0.44)
        spread = rng.uniform(0.14, 0.24)
        sx, sy = math.cos(ang) * spread, math.sin(ang) * spread
        lmat = mat_leaf1 if li % 2 == 0 else mat_leaf2
        add_curve_tube(pfx + f"Stem_{li}", [(0.0, 0.0, 0.24), (sx * 0.45, sy * 0.45, 0.24 + h_stem * 0.68), (sx, sy, 0.24 + h_stem)], 0.006, mat_leaf1, col, parent=piv)
        bm = bmesh.new()
        nx_l, ny_l = 4, 6
        l_len, l_wid = rng.uniform(0.15, 0.22), rng.uniform(0.08, 0.115)
        grid = []
        for j in range(ny_l + 1):
            v = j / ny_l
            w_env = math.sin(v * math.pi) ** 0.72
            droop = -0.052 * (v ** 1.8)
            row = []
            for i in range(nx_l + 1):
                u = (i / nx_l) - 0.5
                row.append(bm.verts.new((v * l_len, u * l_wid * w_env, droop + 0.012 * abs(u) * w_env)))
            grid.append(row)
        for j in range(ny_l):
            for i in range(nx_l):
                bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
        bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.004)
        _make_mesh_obj(pfx + f"Leaf_{li}", bm, lmat, col, (sx, sy, 0.24 + h_stem), (rng.uniform(-0.15, 0.15), rng.uniform(0.16, 0.40), ang), True, outline * 0.65, mat_out, piv)
    return piv


def _add_steam_wisps(name_pfx, base_loc, col, count=3):
    """Uap hangat kopi & pisang goreng yang sangat lembut, melengkung organik & tipis."""
    m_steam = make_translucent_fx_mat("Mat_Warkop_Steam", "#FFF4DF", alpha=0.055, emission_strength=0.45)
    bx, by, bz = base_loc
    for i in range(count):
        pts = []
        for k in range(7):
            t = k / 6.0
            sx = bx + 0.020 * math.sin(t * 5.2 + i * 2.1) + (i - (count - 1) * 0.5) * 0.011
            sy = by + 0.014 * math.cos(t * 4.4 + i * 1.4)
            sz = bz + t * 0.165
            rm = (0.35 + 0.85 * math.sin(t * math.pi)) * (1.0 - 0.55 * t)
            pts.append((sx, sy, sz, max(0.10, rm)))
        obj = add_curve_tube(f"{name_pfx}_Steam_{i}", pts, 0.0026, m_steam, col)
        obj.visible_shadow = False


# ====================================================================
# MAIN ENVIRONMENT BUILDER
# ====================================================================

def build_env_warkop(scene=None):
    scene = scene or bpy.context.scene
    root_col, cols = ensure_env_hierarchy("Col_Env_Warkop", scene=scene)
    col_arch = cols["Arch_Shell"]
    col_l1 = cols["L1_Hero"]
    col_l2 = cols["L2_Storytelling"]
    col_l3 = cols["L3_MicroClutter"]
    col_dyn = cols["Dynamic_Animated"]
    col_rig = ensure_col("Col_Rig_And_Lights", scene=scene)

    mat_out = make_outline_mat("Mat_Env_Outline_Ink", "#0D0E12")

    # Rainy Night Painterly Sky
    make_painterly_sky_world(
        scene,
        zenith_hex="#090F22",
        horizon_hex="#1B2847",
        nadir_hex="#0B101D",
        sun_hex=None,
        strength=0.55,
        clouds=True,
        cloud_hex="#253459",
        cloud_shadow_hex="#10182E",
        cloud_scale=2.4,
        cloud_coverage=0.60,
    )

    # Lighting: Cool Rainy Moonlight + Warm 2700K Tungsten Inside Warkop & Counter
    moon_ld = bpy.data.lights.new("Warkop_Night_Moon", type="SUN")
    moon_ld.energy = 0.85
    moon_ld.color = (0.38, 0.54, 0.90)
    moon_ld.angle = math.radians(2.0)
    moon_obj = bpy.data.objects.new("Warkop_Night_Moon", moon_ld)
    moon_obj.rotation_euler = (math.radians(48.0), math.radians(-18.0), math.radians(-130.0))
    move_to_col(moon_obj, col_rig)

    bulb_ld = bpy.data.lights.new("Warkop_Tungsten_Bulb", type="POINT")
    bulb_ld.energy = 110.0
    bulb_ld.color = (1.0, 0.68, 0.30)
    bulb_ld.shadow_soft_size = 0.22
    bulb_light_obj = bpy.data.objects.new("Warkop_Tungsten_Bulb", bulb_ld)
    bulb_light_obj.location = (0.0, 1.55, 1.94)
    move_to_col(bulb_light_obj, col_rig)

    # Warm Fill khusus area meja racik, rentengan sachet & etalase mie instan
    cnt_fill_ld = bpy.data.lights.new("Warkop_Counter_WarmFill", type="POINT")
    cnt_fill_ld.energy = 58.0
    cnt_fill_ld.color = (1.0, 0.78, 0.46)
    cnt_fill_ld.shadow_soft_size = 0.38
    cnt_fill_obj = bpy.data.objects.new("Warkop_Counter_WarmFill", cnt_fill_ld)
    cnt_fill_obj.location = (0.05, 1.98, 1.76)
    move_to_col(cnt_fill_obj, col_rig)

    # Soft Table Fill (diperbesar & diturunkan energinya agar tidak membuat lingkaran putih tajam di trotoar)
    tbl_fill_ld = bpy.data.lights.new("Warkop_Warm_TableGlow", type="AREA")
    tbl_fill_ld.energy = 26.0
    tbl_fill_ld.color = (1.0, 0.74, 0.38)
    tbl_fill_ld.size = 2.6
    tbl_fill_obj = bpy.data.objects.new("Warkop_Warm_TableGlow", tbl_fill_ld)
    tbl_fill_obj.location = (-0.05, 1.35, 2.15)
    move_to_col(tbl_fill_obj, col_rig)

    st_ld = bpy.data.lights.new("Warkop_Streetlamp_Light", type="POINT")
    st_ld.energy = 180.0
    st_ld.color = (1.0, 0.74, 0.32)
    st_ld.shadow_soft_size = 0.28
    st_obj = bpy.data.objects.new("Warkop_Streetlamp_Light", st_ld)
    st_obj.location = (-3.45, -0.55, 3.65)
    move_to_col(st_obj, col_rig)

    # Core Materials
    m_asphalt_wet = make_stylized_mat("Mat_Warkop_AsphaltWet", "#222733", tex_kind="asphalt_wet", hex_alt="#12151C", tex_scale=4.5, tex_mix=0.35, wet_puddle=True, wet_strength=0.68)
    m_sidewalk = make_stylized_mat("Mat_Warkop_Sidewalk", "#6A707C", tex_kind="concrete_office", hex_alt="#4E5460", tex_scale=4.2, tex_mix=0.32, wet_puddle=True, wet_strength=0.32)
    m_curb_w = make_stylized_mat("Mat_Warkop_CurbW", "#E2E8F0", tex_kind="plain_noise")
    m_curb_b = make_stylized_mat("Mat_Warkop_CurbB", "#1E293B", tex_kind="plain_noise")
    m_road_stripe = make_stylized_mat("Mat_Warkop_RoadStripe", "#FBBF24", tex_kind="plain_noise")
    m_bamboo = make_stylized_mat("Mat_Warkop_Bamboo", "#9E7B42", tex_kind="wood", hex_alt="#6E5225", tex_scale=6.0)
    m_bamboo_node = make_stylized_mat("Mat_Warkop_BambooNode", "#5E431B", tex_kind="wood", hex_alt="#3F2B0F")
    m_twine = make_stylized_mat("Mat_Warkop_Twine", "#1F2937", tex_kind="fabric_crumpled")
    m_tarp_blue = make_stylized_mat("Mat_Warkop_TarpBlue", "#1D4ED8", tex_kind="tarpaulin_weave", hex_alt="#1E3A8A", tex_scale=6.5, glossy=True, gloss_strength=0.20)
    m_tarp_orange = make_stylized_mat("Mat_Warkop_TarpOrange", "#EA580C", tex_kind="tarpaulin_weave", hex_alt="#9A3412", tex_scale=6.5, glossy=True, gloss_strength=0.20)
    m_wood_table = make_stylized_mat("Mat_Warkop_WoodTable", "#8C5932", tex_kind="wood", hex_alt="#59351A", tex_scale=4.8, tex_mix=0.36, glossy=True, gloss_strength=0.14)
    m_wood_dark = make_stylized_mat("Mat_Warkop_WoodDark", "#54331A", tex_kind="wood", hex_alt="#361E0D", tex_scale=5.0)
    m_alum = make_stylized_mat("Mat_Warkop_Aluminum", "#D4DCE6", tex_kind="metal_brushed", hex_alt="#8A96A6", glossy=True, gloss_strength=0.38)
    m_brass = make_stylized_mat("Mat_Warkop_Brass", "#C89D3C", tex_kind="metal_brushed", glossy=True, gloss_strength=0.34)
    m_iron_dark = make_stylized_mat("Mat_Warkop_IronDark", "#1F242D", tex_kind="metal_brushed", hex_alt="#111419", glossy=True, gloss_strength=0.20)

    # Kaca Cel-Shaded Fresnel (Jernih di tengah, tinta tipis di siluet — bebas hitam solid!)
    m_glass_cel = _make_cel_glass_mat("Mat_Warkop_GlassCel", "#DCF3FA", center_alpha=0.12, rim_ink=True, rim_alpha=0.84)
    m_glass_flat = _make_cel_glass_mat("Mat_Warkop_GlassFlat", "#E6F7FC", center_alpha=0.09, rim_ink=False, rim_alpha=0.18)

    m_enamel_plate = make_stylized_mat("Mat_Warkop_EnamelPlate", "#F3EFE0", tex_kind="ceramic_tile", hex_alt="#2B7A5B", tex_scale=2.0, tex_mix=0.12, glossy=True, gloss_strength=0.26)
    m_enamel_rim = make_stylized_mat("Mat_Warkop_EnamelRim", "#1D5E44", tex_kind="plain_noise")
    m_oil_paper = make_stylized_mat("Mat_Warkop_OilPaper", "#C79C63", tex_kind="paper_grid", hex_alt="#A67B43")
    m_fried_banana = make_stylized_mat("Mat_Warkop_Pisang", "#E59D1C", tex_kind="asphalt_wet", hex_alt="#9A480E", tex_scale=10.0, tex_mix=0.45)
    m_kerupuk = make_stylized_mat("Mat_Warkop_Kerupuk", "#F5E7C6", tex_kind="fabric_crumpled", hex_alt="#D6BC8B", tex_scale=8.0)
    m_red_plastic = make_stylized_mat("Mat_Warkop_RedPlastic", "#DC2626", tex_kind="plain_noise", hex_alt="#991B1B", glossy=True, gloss_strength=0.20)
    m_lpg_green = make_stylized_mat("Mat_Warkop_LPGGreen", "#65A30D", tex_kind="metal_brushed", hex_alt="#3F6212", glossy=True, gloss_strength=0.22)
    m_coffee_black = make_stylized_mat("Mat_Warkop_BlackCoffee", "#1E0F08", tex_kind="plain_noise", glossy=True, gloss_strength=0.35)
    m_crema = make_stylized_mat("Mat_Warkop_Crema", "#7A4B2A", tex_kind="plain_noise")
    m_sugar = make_stylized_mat("Mat_Warkop_Sugar", "#F5F2E8", tex_kind="plaster_peel", hex_alt="#DFD9C8")
    m_kecap_glass = make_stylized_mat("Mat_Warkop_KecapGlass", "#1C120E", tex_kind="plain_noise", glossy=True, gloss_strength=0.40)
    m_saus_glass = make_stylized_mat("Mat_Warkop_SausGlass", "#B91C1C", tex_kind="plain_noise", glossy=True, gloss_strength=0.35)
    m_shophouse = make_stylized_mat("Mat_Warkop_Ruko", "#2E3546", tex_kind="concrete_office", hex_alt="#1E2430", tex_scale=2.5)
    m_shophouse_b = make_stylized_mat("Mat_Warkop_RukoB", "#3B3548", tex_kind="plaster_peel", hex_alt="#262130", tex_scale=3.0)
    m_rolling_door = make_stylized_mat("Mat_Warkop_RollingDoor", "#475569", tex_kind="metal_brushed", hex_alt="#334155", tex_scale=8.0)
    m_soil = make_stylized_mat("Mat_Warkop_Soil", "#3E2C1E", tex_kind="plaster_peel", hex_alt="#241910")

    m_bulb_glow = make_emissive_mat("Mat_Warkop_BulbGlow", "#FFD08A", strength=7.5)
    m_flame_blue = make_emissive_mat("Mat_Warkop_FlameBlue", "#38BDF8", strength=3.6)
    m_text_sign = make_emissive_mat("Mat_Warkop_SignTxt", "#FFF7DC", strength=1.25)
    m_ruko_win_warm = make_emissive_mat("Mat_Warkop_RukoWinWarm", "#F59E0B", strength=1.5)
    m_ruko_win_cool = make_emissive_mat("Mat_Warkop_RukoWinCool", "#64748B", strength=0.35)
    m_neon_cyan = make_emissive_mat("Mat_Warkop_NeonCyan", "#22D3EE", strength=3.4)
    m_neon_pink = make_emissive_mat("Mat_Warkop_NeonPink", "#F43F5E", strength=3.2)
    m_headlight = make_emissive_mat("Mat_Warkop_Headlight", "#FFE89E", strength=5.5)
    m_taillight = make_emissive_mat("Mat_Warkop_Taillight", "#FF2929", strength=6.0)

    # Packaging Texture Materials (Real PNG files -> 100% visible in Blender 4.2!)
    m_sachet_mats = [
        _build_packaging_mat("Pkg_KopiHitam", "#C81E1E", "#7F1D1D", "#F59E0B", "KOPI", "HITAM", "sachet"),
        _build_packaging_mat("Pkg_KopiSusu", "#D97706", "#78350F", "#FEF3C7", "KOPI", "SUSU", "sachet"),
        _build_packaging_mat("Pkg_Cokelat", "#6B3A1B", "#3B1E0C", "#EA580C", "CHOCO", "MANIS", "sachet"),
        _build_packaging_mat("Pkg_Jahe", "#16803C", "#14532D", "#FACC15", "JAHE", "HANGAT", "sachet"),
        _build_packaging_mat("Pkg_Jeruk", "#1D4ED8", "#1E3A8A", "#F97316", "JERUK", "SEGAR", "sachet"),
    ]
    m_pkg_milk_white = _build_packaging_mat("Pkg_MilkWhite", "#F4EFE1", "#1D4ED8", "#D97706", "SUSU", "KENTAL", "can")
    m_pkg_milk_choco = _build_packaging_mat("Pkg_MilkChoco", "#5A2D14", "#991B1B", "#D97706", "SUSU", "COKLAT", "can")
    m_pkg_mie_goreng = _build_packaging_mat("Pkg_MieGoreng", "#F8FAFC", "#DC2626", "#FACC15", "MIE", "GORENG", "noodle", w=256, h=192)
    m_pkg_mie_soto = _build_packaging_mat("Pkg_MieSoto", "#ECFDF5", "#15803D", "#FACC15", "SOTO", "MIE", "noodle", w=256, h=192)
    m_pkg_kecap = _build_packaging_mat("Pkg_Kecap", "#FDE68A", "#1C1917", "#DC2626", "KECAP", "MANIS", "bottle")
    m_pkg_saus = _build_packaging_mat("Pkg_Saus", "#FEE2E2", "#B91C1C", "#FACC15", "SAUS", "PEDAS", "bottle")
    m_pkg_kerupuk_lbl = _build_packaging_mat("Pkg_KerupukLbl", "#FEF3C7", "#B91C1C", "#D97706", "KERUPUK", "ASLI", "sticker", w=256, h=128)
    m_pkg_kopi_lbl = _build_packaging_mat("Pkg_KopiLbl", "#F5E6D3", "#3E2111", "#B45309", "KOPI", "BUBUK", "sticker", w=256, h=128)
    m_pkg_gula_lbl = _build_packaging_mat("Pkg_GulaLbl", "#EFF6FF", "#1E40AF", "#60A5FA", "GULA", "PASIR", "sticker", w=256, h=128)
    m_pkg_menu = _build_packaging_mat("Pkg_MenuBoard", "#1E2923", "#78350F", "#B91C1C", "MENU", "", "menu", w=256, h=256)

    # ================================================================
    # 1. ARCH_SHELL — Jalan Aspal Basah, Trotoar, Ruko Detail, Tenda & Furnitur Kayu
    # ================================================================
    add_box("Warkop_WetRoad", m_asphalt_wet, col_arch, (0.0, -4.4, -0.05), size=(26.0, 8.2, 0.10))
    for si in range(7):
        add_box(f"Warkop_RoadDash_{si}", m_road_stripe, col_arch, (-8.5 + si * 2.8, -2.55, 0.003), size=(1.35, 0.14, 0.005))

    add_box("Warkop_Sidewalk", m_sidewalk, col_arch, (0.0, 1.92, 0.07), size=(26.0, 4.55, 0.14))
    for ci in range(18):
        cx = -8.5 + ci * 1.0
        add_box(f"Warkop_Curb_{ci}", m_curb_w if ci % 2 == 0 else m_curb_b, col_arch, (cx, -0.35, 0.0725), size=(0.98, 0.16, 0.145), bevel=0.008)

    # Background Ruko / Shophouses dengan rolling door, jendela lantai 2, unit AC & neon
    for ri, (rx, rw, rh, rmat) in enumerate([(-6.2, 4.4, 5.2, m_shophouse), (-1.4, 5.2, 4.5, m_shophouse_b), (3.8, 4.6, 5.6, m_shophouse), (8.4, 4.2, 4.8, m_shophouse_b)]):
        add_box(f"Warkop_Ruko_{ri}", rmat, col_arch, (rx, 5.85, rh * 0.5), size=(rw, 3.2, rh), outline=OL_ARCH, mat_outline=mat_out)
        add_box(f"Warkop_RukoAwning_{ri}", m_tarp_blue if ri % 2 == 0 else m_tarp_orange, col_arch, (rx, 4.05, 2.75), (0.28, 0.0, 0.0), size=(rw * 0.88, 0.88, 0.07))
        add_box(f"Warkop_RollingDoor_{ri}", m_rolling_door, col_arch, (rx, 4.24, 1.25), size=(rw * 0.68, 0.04, 2.25))
        for sl in range(6):
            add_box(f"Warkop_RollSlat_{ri}_{sl}", m_iron_dark, col_arch, (rx, 4.215, 0.45 + sl * 0.34), size=(rw * 0.66, 0.015, 0.022))
        for wx_off in [-0.95, 0.95]:
            lit = (ri + (1 if wx_off > 0 else 0)) % 2 == 0
            add_box(f"Warkop_RukoWinF_{ri}_{wx_off:+.2f}", m_iron_dark, col_arch, (rx + wx_off, 4.24, 3.65), size=(0.92, 0.06, 0.96))
            add_box(f"Warkop_RukoWinG_{ri}_{wx_off:+.2f}", m_ruko_win_warm if lit else m_ruko_win_cool, col_arch, (rx + wx_off, 4.205, 3.65), size=(0.82, 0.02, 0.84))
        add_box(f"Warkop_RukoAC_{ri}", m_alum, col_arch, (rx + rw * 0.32, 4.10, 3.15), size=(0.62, 0.26, 0.46), bevel=0.008)
        add_cyl(f"Warkop_RukoACFan_{ri}", m_iron_dark, col_arch, (rx + rw * 0.32 - 0.08, 3.965, 3.15), (math.pi * 0.5, 0.0, 0.0), r=0.16, d=0.015, seg=14)

    add_box("Warkop_NeonBar_1", m_neon_cyan, col_arch, (-5.8, 4.20, 3.10), size=(1.65, 0.05, 0.10))
    add_box("Warkop_NeonBar_2", m_neon_pink, col_arch, (3.8, 4.20, 3.30), size=(1.40, 0.05, 0.10))
    add_text_3d("Warkop_NeonTxt", "24 JAM", m_neon_cyan, col_arch, (3.8, 4.15, 4.25), (math.pi * 0.5, 0.0, 0.0), size=0.22, extrude=0.01)

    # Bamboo Frame Posts (ujung atas tiang berhenti tepat di bawah terpal agar tidak menyembul keluar!)
    posts = [
        (-2.25, 0.25, 2.13), (2.25, 0.25, 2.13),
        (-2.25, 3.35, 2.46), (0.0, 3.35, 2.48), (2.25, 3.35, 2.46),
    ]
    for pi, (px, py, ph) in enumerate(posts):
        add_cyl(f"Warkop_BambooPost_{pi}", m_bamboo, col_arch, (px, py, 0.14 + ph * 0.5), r=0.040, d=ph, seg=14, outline=OL_ARCH, mat_outline=mat_out)
        for nz in [0.60, 1.15, 1.70, 2.16]:
            if nz < 0.14 + ph - 0.12:
                add_torus(f"Warkop_BambooNode_{pi}_{int(nz * 100)}", m_bamboo_node, col_arch, (px, py, nz), maj=0.041, min_r=0.005, seg=12)
    for sx in [-1.0, 1.0]:
        add_cyl(f"Warkop_KneeBrace_{sx:+.0f}", m_bamboo, col_arch, (sx * 1.98, 0.25, 2.00), (0.0, sx * math.radians(45.0), 0.0), r=0.025, d=0.66, seg=10)
        add_torus(f"Warkop_LashF_{sx:+.0f}", m_twine, col_arch, (sx * 2.25, 0.25, 2.25), (math.pi * 0.5, 0.0, 0.0), maj=0.046, min_r=0.009, seg=10)
        add_torus(f"Warkop_LashB_{sx:+.0f}", m_twine, col_arch, (sx * 2.25, 3.35, 2.58), (math.pi * 0.5, 0.0, 0.0), maj=0.046, min_r=0.009, seg=10)

    add_cyl("Warkop_BeamFront", m_bamboo, col_arch, (0.0, 0.25, 2.27), (0.0, math.pi * 0.5, 0.0), r=0.034, d=4.74, seg=12)
    add_cyl("Warkop_BeamMid", m_bamboo, col_arch, (0.0, 1.80, 2.43), (0.0, math.pi * 0.5, 0.0), r=0.034, d=4.74, seg=12)
    add_cyl("Warkop_BeamBack", m_bamboo, col_arch, (0.0, 3.35, 2.59), (0.0, math.pi * 0.5, 0.0), r=0.034, d=4.74, seg=12)
    for rx in [-2.25, -0.75, 0.75, 2.25]:
        add_cyl(f"Warkop_Rafter_{rx:+.2f}", m_bamboo, col_arch, (rx, 1.80, 2.45), (math.radians(84.0), 0.0, 0.0), r=0.027, d=3.26, seg=10)

    # Single Continuous Striped Tarpaulin Canopy (duduk rapi di atas kaso)
    _add_single_striped_tarp("Warkop_Tarp_Canopy", m_tarp_blue, m_tarp_orange, col_arch, (0.0, 1.80, 2.525), (math.radians(5.8), 0.0, 0.0), sx=4.86, sy=3.48, outline=OL_ARCH, mat_out=mat_out)

    # Front Valance Banner + Side Curtain rapi di antara tiang kiri (Y=0.38..3.22, tidak melewati tiang depan!)
    add_displaced_sheet("Warkop_FrontValance", m_tarp_orange, col_dyn, (0.0, 0.20, 2.10), (math.pi * 0.5, 0.0, 0.0), size=(4.62, 0.34, 0.014), nx=18, ny=6, wave_amp=0.010, wave_freq=4.5, outline=OL_ARCH, mat_outline=mat_out)
    add_text_3d("Warkop_Sign_Title", "WARKOP MAS AGUNG", m_text_sign, col_arch, (0.0, 0.175, 2.10), (math.pi * 0.5, 0.0, 0.0), size=0.172, extrude=0.008)
    add_displaced_sheet("Warkop_SideCurtain_L", m_tarp_blue, col_dyn, (-2.305, 1.82, 1.48), (0.0, math.pi * 0.5, 0.0), size=(1.86, 2.82, 0.015), nx=10, ny=12, wave_amp=0.022, wave_freq=4.0, outline=OL_ARCH, mat_outline=mat_out)

    # Customer Long Wooden Table (top Z=0.860)
    for pi, py_off in enumerate([-0.19, 0.0, 0.19]):
        add_box(f"Warkop_TablePlank_{pi}", m_wood_table, col_arch, (0.0, 1.28 + py_off, 0.842), size=(2.68, 0.184, 0.036), bevel=0.005, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Warkop_TableApronF", m_wood_dark, col_arch, (0.0, 1.05, 0.798), size=(2.46, 0.028, 0.052))
    add_box("Warkop_TableApronB", m_wood_dark, col_arch, (0.0, 1.51, 0.798), size=(2.46, 0.028, 0.052))
    add_box("Warkop_TableLongBar", m_wood_dark, col_arch, (0.0, 1.28, 0.28), size=(2.40, 0.044, 0.044))
    for tx in [-1.18, 0.0, 1.18]:
        for ty in [-0.22, 0.22]:
            add_box(f"Warkop_TableLeg_{tx:+.2f}_{ty:+.2f}", m_wood_table, col_arch, (tx, 1.28 + ty, 0.482), size=(0.062, 0.062, 0.684), bevel=0.005)
        add_box(f"Warkop_TableBrace_{tx:+.2f}", m_wood_dark, col_arch, (tx, 1.28, 0.28), size=(0.048, 0.46, 0.048))

    # Simple Wooden Bench (top Z=0.540)
    for bi, by_off in enumerate([-0.082, 0.082]):
        add_box(f"Warkop_BenchPlank_{bi}", m_wood_table, col_arch, (0.0, 0.62 + by_off, 0.522), size=(2.48, 0.156, 0.036), bevel=0.005, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Warkop_BenchStretch", m_wood_dark, col_arch, (0.0, 0.62, 0.28), size=(2.14, 0.042, 0.042))
    for bx in [-1.05, 0.0, 1.05]:
        add_box(f"Warkop_BenchLegA_{bx:+.2f}", m_wood_table, col_arch, (bx, 0.50, 0.322), size=(0.052, 0.052, 0.364), bevel=0.004)
        add_box(f"Warkop_BenchLegB_{bx:+.2f}", m_wood_table, col_arch, (bx, 0.74, 0.322), size=(0.052, 0.052, 0.364), bevel=0.004)
        add_box(f"Warkop_BenchFoot_{bx:+.2f}", m_wood_dark, col_arch, (bx, 0.62, 0.165), size=(0.058, 0.30, 0.048))

    # Mas Agung's Prep Counter (top Z=0.944)
    add_box("Warkop_PrepCounter_Top", m_wood_table, col_arch, (0.0, 2.62, 0.922), size=(2.90, 0.62, 0.044), bevel=0.007, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Warkop_PrepCounter_Body", m_bamboo, col_arch, (0.0, 2.62, 0.52), size=(2.76, 0.52, 0.76), bevel=0.006, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Warkop_PrepCounter_TrimTop", m_wood_dark, col_arch, (0.0, 2.352, 0.875), size=(2.78, 0.022, 0.055))
    add_box("Warkop_PrepCounter_TrimBot", m_wood_dark, col_arch, (0.0, 2.352, 0.175), size=(2.78, 0.022, 0.068))
    for si in range(13):
        sx = -1.26 + si * 0.21
        add_box(f"Warkop_CounterSlat_{si}", m_wood_dark, col_arch, (sx, 2.355, 0.525), size=(0.014, 0.012, 0.65))

    # ================================================================
    # 2. L1_HERO — Gelas Belimbing Bening, Pisang Goreng, Stoples Kerupuk Jernih, Kompor, Teko, Sachet, Radio
    # ================================================================
    # 2A. Customer Table Serving Set (tepat di Z = 0.860)
    _add_enamel_plate("Hero_KopiSaucer", m_enamel_plate, col_l1, (-0.38, 1.24, 0.860), r_bot=0.052, r_rim=0.084, h=0.015, outline=OL_SMALL, mat_out=mat_out)
    add_torus("Hero_SaucerTrim", m_enamel_rim, col_l1, (-0.38, 1.24, 0.875), maj=0.084, min_r=0.0022, seg=24)
    # Gelas belimbing jernih (Fresnel cel-glass) + kopi hitam & crema di dalamnya
    _add_fluted_belimbing_glass("Hero_GelasBelimbing", m_glass_cel, col_l1, (-0.38, 1.24, 0.868))
    add_cyl("Hero_KopiLiquid", m_coffee_black, col_l1, (-0.38, 1.24, 0.918), r=0.030, r2=0.036, d=0.062, seg=20)
    add_cyl("Hero_KopiCrema", m_crema, col_l1, (-0.38, 1.24, 0.950), r=0.0355, d=0.003, seg=20)
    # Sendok teh bersandar rapi di tepi lepek (tidak menembus piring!)
    add_sphere("Hero_SpoonBowl", m_alum, col_l1, (-0.320, 1.202, 0.876), (0.14, 0.0, 0.60), scale=(0.013, 0.008, 0.003), seg=10, rings=6)
    add_cyl("Hero_TeaSpoon", m_alum, col_l1, (-0.285, 1.182, 0.881), (math.pi * 0.5 - 0.14, 0.0, 0.60), r=0.0022, d=0.072, seg=8)
    _add_steam_wisps("Kopi", (-0.38, 1.24, 0.962), col_dyn, count=3)

    # Piring kaleng cekung + kertas minyak + 4 Pisang Goreng melengkung + kremesan renyah
    _add_enamel_plate("Hero_TinPlate", m_enamel_plate, col_l1, (0.04, 1.26, 0.860), r_bot=0.096, r_rim=0.144, h=0.025, outline=OL_PROP, mat_out=mat_out)
    add_torus("Hero_PlateRim", m_enamel_rim, col_l1, (0.04, 1.26, 0.885), maj=0.144, min_r=0.003, seg=28)
    add_cyl("Hero_OilPaper", m_oil_paper, col_l1, (0.04, 1.26, 0.868), r=0.098, d=0.002, seg=16)
    pisang_specs = [
        (-0.01, 1.23, 0.884, (0.04, 0.06, 0.35), 11),
        (0.08, 1.23, 0.885, (-0.05, 0.04, -0.48), 12),
        (0.03, 1.30, 0.886, (0.06, -0.05, 1.10), 13),
        (0.04, 1.25, 0.917, (0.08, -0.10, -0.15), 14),
    ]
    for gi, (gx, gy, gz, grot, gseed) in enumerate(pisang_specs):
        _add_pisang_goreng(f"Hero_PisangGoreng_{gi}", m_fried_banana, col_l1, (gx, gy, gz), grot, OL_SMALL, mat_out, seed=gseed)
    for ci, (cx, cy) in enumerate([(-0.04, 1.29), (0.09, 1.29), (0.01, 1.19), (0.06, 1.20)]):
        add_sphere(f"Hero_Crumb_{ci}", m_fried_banana, col_l1, (cx, cy, 0.871), scale=(0.007, 0.005, 0.003), seg=6, rings=4)
    _add_steam_wisps("Gorengan", (0.04, 1.26, 0.940), col_dyn, count=3)

    # Stoples Kerupuk Jernih (Fresnel glass) + tutup merah + stiker "KERUPUK ASLI" + 8 kerupuk mawar terlihat jelas!
    _add_clear_jar_shell("Hero_StoplesBody", m_glass_cel, col_l1, (0.58, 1.32, 0.860), r_bot=0.104, r_top=0.108, height=0.252, seg=28)
    add_cyl("Hero_StoplesLid", m_red_plastic, col_l1, (0.58, 1.32, 1.124), r=0.114, d=0.032, seg=26, outline=OL_SMALL, mat_outline=mat_out)
    add_torus("Hero_StoplesLidGrip", m_red_plastic, col_l1, (0.58, 1.32, 1.138), maj=0.102, min_r=0.005, seg=22)
    _add_uv_label_wrap("Hero_StoplesLabel", m_pkg_kerupuk_lbl, col_l1, (0.58, 1.32, 0.995), r=0.1095, height=0.068, arc_span=1.35, seg=14)
    kerupuk_pos = [
        (-0.028, -0.020, 0.882, (0.18, 0.12, 0.3)),
        (0.032, -0.015, 0.885, (-0.15, 0.22, 1.4)),
        (0.002, 0.032, 0.888, (0.20, -0.18, 2.2)),
        (-0.022, 0.012, 0.922, (-0.28, 0.14, 0.8)),
        (0.026, 0.008, 0.928, (0.24, 0.25, 2.7)),
        (-0.006, -0.018, 0.962, (0.32, -0.16, 1.1)),
        (0.014, 0.016, 0.998, (-0.22, 0.28, 0.4)),
        (-0.018, 0.006, 1.032, (0.16, 0.20, 1.9)),
    ]
    for ki, (kx, ky, kz, krot) in enumerate(kerupuk_pos):
        _add_kerupuk_disc(f"Hero_Kerupuk_{ki}", m_kerupuk, col_l1, (0.58 + kx, 1.32 + ky, kz), krot, seed=20 + ki)

    # 2B. Mas Agung's Cooking Station on Prep Counter (Z = 0.944)
    stove_piv = bpy.data.objects.new("Hero_Stove_Pivot", None)
    stove_piv.location = (-0.62, 2.58, 0.944)
    move_to_col(stove_piv, col_l1)
    for fx in [-0.17, 0.17]:
        for fy in [-0.14, 0.14]:
            add_cyl(f"Stove_Foot_{fx:+.2f}_{fy:+.2f}", m_iron_dark, col_l1, (fx, fy, 0.007), r=0.014, d=0.014, seg=10, parent=stove_piv)
    add_box("Hero_StoveBody", m_alum, col_l1, (0.0, 0.0, 0.056), size=(0.40, 0.34, 0.088), bevel=0.010, outline=OL_FURN, mat_outline=mat_out, parent=stove_piv)
    add_box("Hero_StoveFrontFace", m_iron_dark, col_l1, (0.0, -0.171, 0.056), size=(0.35, 0.006, 0.056), parent=stove_piv)
    add_cyl("Hero_StoveKnobBase", m_alum, col_l1, (0.11, -0.175, 0.056), (math.pi * 0.5, 0.0, 0.0), r=0.022, d=0.008, seg=14, parent=stove_piv)
    add_box("Hero_StoveKnob", m_red_plastic, col_l1, (0.11, -0.186, 0.056), (0.0, 0.35, 0.0), size=(0.012, 0.022, 0.036), bevel=0.003, outline=OL_SMALL, mat_outline=mat_out, parent=stove_piv)
    add_cyl("Hero_StoveWell", m_iron_dark, col_l1, (0.0, 0.0, 0.102), r=0.108, d=0.008, seg=22, parent=stove_piv)
    add_cyl("Hero_StoveBurner", m_brass, col_l1, (0.0, 0.0, 0.108), r=0.052, d=0.014, seg=18, parent=stove_piv)
    add_torus("Hero_StoveFlame", m_flame_blue, col_dyn, (0.0, 0.0, 0.114), maj=0.056, min_r=0.0075, seg=18, parent=stove_piv)
    add_torus("Hero_StoveGrate", m_iron_dark, col_l1, (0.0, 0.0, 0.116), maj=0.102, min_r=0.007, seg=20, outline=OL_SMALL, mat_outline=mat_out, parent=stove_piv)
    for k in range(5):
        ka = k * (2.0 * math.pi / 5.0)
        add_box(f"Hero_StoveProng_{k}", m_iron_dark, col_l1, (math.cos(ka) * 0.088, math.sin(ka) * 0.088, 0.119), (0.0, 0.0, ka), size=(0.062, 0.010, 0.014), parent=stove_piv)

    # Teko Air Panas Aluminium
    teko_piv = bpy.data.objects.new("Hero_Teko_Pivot", None)
    teko_piv.location = (-0.62, 2.58, 1.068)
    move_to_col(teko_piv, col_l1)
    add_cyl("Hero_TekoBot", m_alum, col_l1, (0.0, 0.0, 0.046), r=0.104, r2=0.112, d=0.092, seg=24, outline=OL_PROP, mat_outline=mat_out, parent=teko_piv)
    add_cyl("Hero_TekoTop", m_alum, col_l1, (0.0, 0.0, 0.132), r=0.112, r2=0.080, d=0.082, seg=24, outline=OL_PROP, mat_outline=mat_out, parent=teko_piv)
    add_torus("Hero_TekoMidBead", m_alum, col_l1, (0.0, 0.0, 0.092), maj=0.112, min_r=0.004, seg=24, parent=teko_piv)
    add_cyl("Hero_TekoLid", m_alum, col_l1, (0.0, 0.0, 0.179), r=0.068, r2=0.056, d=0.018, seg=20, parent=teko_piv)
    add_sphere("Hero_TekoKnob", m_iron_dark, col_l1, (0.0, 0.0, 0.198), scale=(0.018, 0.018, 0.014), parent=teko_piv)
    add_curve_tube("Hero_TekoSpout", [(0.095, 0.0, 0.068, 1.15), (0.148, 0.0, 0.120, 0.85), (0.178, 0.0, 0.184, 0.62)], 0.015, m_alum, col_l1, outline=OL_SMALL, mat_outline=mat_out, parent=teko_piv)
    add_curve_tube("Hero_TekoHandleArch", [(-0.088, 0.0, 0.155), (-0.092, 0.0, 0.245), (0.0, 0.0, 0.268), (0.092, 0.0, 0.245), (0.088, 0.0, 0.155)], 0.0065, m_alum, col_l1, parent=teko_piv)
    add_cyl("Hero_TekoGrip", m_iron_dark, col_l1, (0.0, 0.0, 0.268), (0.0, math.pi * 0.5, 0.0), r=0.012, d=0.11, seg=12, outline=OL_SMALL, mat_outline=mat_out, parent=teko_piv)
    _add_steam_wisps("Teko", (-0.44, 2.58, 1.26), col_dyn, count=2)

    # Tabung LPG 3kg (Melon) + Selang melengkung AMAN di luar tepi meja (-1.53)
    lpg_piv = bpy.data.objects.new("Hero_LPG_Pivot", None)
    lpg_piv.location = (-1.68, 2.58, 0.14)
    move_to_col(lpg_piv, col_l1)
    add_cyl("Hero_LPG_FootRing", m_lpg_green, col_l1, (0.0, 0.0, 0.018), r=0.102, d=0.036, seg=20, parent=lpg_piv)
    add_cyl("Hero_LPG_Tank", m_lpg_green, col_l1, (0.0, 0.0, 0.185), r=0.128, d=0.22, seg=22, outline=OL_FURN, mat_outline=mat_out, parent=lpg_piv)
    add_sphere("Hero_LPG_BotDome", m_lpg_green, col_l1, (0.0, 0.0, 0.085), scale=(0.127, 0.127, 0.055), seg=20, rings=8, parent=lpg_piv)
    add_sphere("Hero_LPG_TopDome", m_lpg_green, col_l1, (0.0, 0.0, 0.295), scale=(0.127, 0.127, 0.062), seg=20, rings=8, parent=lpg_piv)
    add_torus("Hero_LPG_Collar", m_lpg_green, col_l1, (0.0, 0.0, 0.375), maj=0.082, min_r=0.012, seg=18, outline=OL_PROP, mat_outline=mat_out, parent=lpg_piv)
    add_cyl("Hero_LPG_Valve", m_brass, col_l1, (0.0, 0.0, 0.375), r=0.018, d=0.045, seg=12, parent=lpg_piv)
    add_box("Hero_LPG_Regulator", m_iron_dark, col_l1, (0.032, 0.0, 0.402), size=(0.085, 0.056, 0.042), bevel=0.006, parent=lpg_piv)
    m_hose = make_stylized_mat("Mat_HoseOrange", "#F97316", tex_kind="plain_noise")
    add_curve_tube(
        "Hero_GasHose",
        [(-1.61, 2.58, 0.542), (-1.56, 2.74, 0.66), (-1.53, 2.86, 0.965), (-1.36, 2.84, 0.968), (-1.05, 2.74, 0.962), (-0.82, 2.64, 0.985)],
        0.0085,
        m_hose,
        col_l1,
        outline=OL_SMALL * 0.7,
        mat_outline=mat_out,
    )

    # 5 Rentengan Kopi & Minuman Sachet (Tekstur Kemasan PNG Penuh Warna & Teks!)
    add_cyl("Hero_SachetBar", m_bamboo, col_l1, (0.0, 2.34, 2.14), (0.0, math.pi * 0.5, 0.0), r=0.016, d=2.55, seg=10)
    for hx in [-1.14, 1.14]:
        add_cyl(f"Hero_SachetRope_{hx:+.2f}", m_twine, col_l1, (hx, 2.34, 2.33), r=0.004, d=0.38, seg=6)
    for col_i, (sx, smat) in enumerate(zip([-0.84, -0.42, 0.0, 0.42, 0.84], m_sachet_mats)):
        add_torus(f"Hero_SachetHook_{col_i}", m_twine, col_l1, (sx, 2.34, 2.135), (0.0, math.pi * 0.5, 0.0), maj=0.022, min_r=0.003, seg=10)
        for row in range(4):
            sz_pos = 2.045 - row * 0.123
            _add_uv_pillow_pouch(
                f"Hero_Sachet_{col_i}_{row}",
                smat,
                col_l1,
                (sx, 2.34, sz_pos),
                (0.0, math.radians((row % 2 - 0.5) * 3.0), math.radians((col_i - 2) * 1.5)),
                sx=0.106,
                sy=0.024,
                sz=0.122,
                outline=OL_SMALL,
                mat_out=mat_out,
            )

    # Papan Daftar Menu Warkop menggantung rapi di kanan rentengan sachet
    menu_piv = bpy.data.objects.new("Hero_MenuBoard_Pivot", None)
    menu_piv.location = (1.58, 2.34, 1.88)
    menu_piv.rotation_euler = (0.0, 0.0, math.radians(-8.0))
    move_to_col(menu_piv, col_l2)
    add_box("MenuBoard_Frame", m_wood_dark, col_l2, (0.0, 0.008, 0.0), size=(0.44, 0.018, 0.44), bevel=0.004, outline=OL_PROP, mat_outline=mat_out, parent=menu_piv)
    _add_uv_card("MenuBoard_Face", m_pkg_menu, col_l2, (0.0, -0.002, 0.0), (0.0, 0.0, 0.0), 0.42, 0.42, parent=menu_piv)
    for mx_r in [-0.15, 0.15]:
        add_cyl(f"MenuBoard_Rope_{mx_r:+.2f}", m_twine, col_l2, (mx_r, 0.008, 0.36), r=0.0035, d=0.30, seg=6, parent=menu_piv)

    # Radio Tua Kecil di pojok kanan meja racik (Z=0.944)
    rad_piv = bpy.data.objects.new("Hero_Radio_Pivot", None)
    rad_piv.location = (1.14, 2.56, 0.944)
    rad_piv.rotation_euler = (0.0, 0.0, math.radians(-22.0))
    move_to_col(rad_piv, col_l1)
    add_box("Radio_Body", m_wood_table, col_l1, (0.0, 0.0, 0.086), size=(0.245, 0.102, 0.168), bevel=0.010, outline=OL_PROP, mat_outline=mat_out, parent=rad_piv)
    add_box("Radio_FrontTrim", m_wood_dark, col_l1, (0.0, -0.050, 0.086), size=(0.228, 0.008, 0.150), parent=rad_piv)
    add_box("Radio_GrilleBg", m_iron_dark, col_l1, (-0.048, -0.054, 0.086), size=(0.112, 0.006, 0.118), parent=rad_piv)
    for sl in range(5):
        add_box(f"Radio_GrilleBar_{sl}", m_alum, col_l1, (-0.048, -0.058, 0.042 + sl * 0.022), size=(0.106, 0.003, 0.004), parent=rad_piv)
    add_box("Radio_Tuner", make_emissive_mat("Mat_RadioDial", "#FCD34D", strength=1.5), col_l1, (0.062, -0.054, 0.112), size=(0.078, 0.005, 0.036), parent=rad_piv)
    add_box("Radio_Needle", m_red_plastic, col_l1, (0.054, -0.057, 0.112), size=(0.004, 0.003, 0.032), parent=rad_piv)
    for ki, kx in enumerate([0.042, 0.082]):
        add_cyl(f"Radio_Knob_{ki}", m_alum, col_l1, (kx, -0.058, 0.058), (math.pi * 0.5, 0.0, 0.0), r=0.013, d=0.015, seg=12, parent=rad_piv)
    add_curve_tube("Radio_Handle", [(-0.095, 0.0, 0.170), (-0.095, 0.0, 0.215), (0.095, 0.0, 0.215), (0.095, 0.0, 0.170)], 0.0055, m_alum, col_l1, parent=rad_piv)
    add_cyl("Radio_Antenna", m_alum, col_l1, (0.092, 0.032, 0.295), (0.0, 0.24, 0.0), r=0.0035, d=0.28, seg=8, parent=rad_piv)

    # ================================================================
    # 3. L2_STORYTELLING — Etalase Mie Instan, Kaleng Susu, Botol Kecap/Saus, Stoples Kopi/Gula, Lampu & Jalan
    # ================================================================
    add_box("Warkop_TissueBox", make_stylized_mat("Mat_Warkop_TissueBox", "#2563EB", tex_kind="plain_noise", hex_alt="#1D4ED8"), col_l2, (0.98, 1.22, 0.906), (0.0, 0.0, 0.20), size=(0.155, 0.112, 0.092), bevel=0.008, outline=OL_PROP, mat_outline=mat_out)
    add_box("Warkop_TissueSlot", m_iron_dark, col_l2, (0.98, 1.22, 0.953), (0.0, 0.0, 0.20), size=(0.085, 0.022, 0.004))
    add_displaced_sheet("Warkop_TissueWave", make_stylized_mat("Mat_Warkop_Tissue", "#F8FAFC"), col_l2, (0.98, 1.22, 0.976), (math.pi * 0.5, 0.0, 0.20), size=(0.072, 0.056, 0.004), nx=6, ny=6, wave_amp=0.012)

    _add_hollow_vessel("Warkop_Ashtray", m_alum, col_l2, (-0.84, 1.24, 0.860), r_bot=0.048, r_top=0.056, height=0.025, wall=0.006, rim_flare=0.003, seg=18, outline=OL_SMALL, mat_outline=mat_out)
    add_cyl("Warkop_CigButt", m_oil_paper, col_l2, (-0.83, 1.24, 0.870), (math.pi * 0.5, 0.0, 0.7), r=0.004, d=0.034, seg=8)

    # Botol Kecap Manis & Saus Sambal berlabel
    _add_condiment_bottle("Warkop_Kecap", (-1.12, 1.38, 0.860), col_l2, m_kecap_glass, m_red_plastic, m_pkg_kecap, mat_out, OL_SMALL)
    _add_condiment_bottle("Warkop_Saus", (-1.01, 1.41, 0.860), col_l2, m_saus_glass, m_red_plastic, m_pkg_saus, mat_out, OL_SMALL)

    # Kaleng Susu Kental Manis berlabel
    _add_milk_can("Warkop_MilkCan_1", (0.14, 2.54, 0.944), col_l2, m_alum, m_pkg_milk_white, m_iron_dark, mat_out, OL_SMALL)
    _add_milk_can("Warkop_MilkCan_2", (0.26, 2.60, 0.944), col_l2, m_alum, m_pkg_milk_choco, m_iron_dark, mat_out, OL_SMALL)

    # Stoples Kopi Bubuk & Gula Pasir Bening (Fresnel glass + isi bubuk kopi & gula putih jelas terlihat!)
    _add_clear_jar_shell("Warkop_JarKopi", m_glass_cel, col_l2, (-0.20, 2.64, 0.944), r_bot=0.052, r_top=0.054, height=0.145, seg=20)
    add_cyl("Warkop_JarKopiFill", m_coffee_black, col_l2, (-0.20, 2.64, 0.998), r=0.048, d=0.096, seg=18)
    add_cyl("Warkop_JarKopiLid", m_red_plastic, col_l2, (-0.20, 2.64, 1.096), r=0.058, d=0.020, seg=20, outline=OL_SMALL, mat_outline=mat_out)
    _add_uv_label_wrap("Warkop_JarKopiLbl", m_pkg_kopi_lbl, col_l2, (-0.20, 2.64, 0.996), r=0.0552, height=0.052, arc_span=1.5, seg=12)

    _add_clear_jar_shell("Warkop_JarGula", m_glass_cel, col_l2, (-0.04, 2.66, 0.944), r_bot=0.052, r_top=0.054, height=0.145, seg=20)
    add_cyl("Warkop_JarGulaFill", m_sugar, col_l2, (-0.04, 2.66, 1.004), r=0.048, d=0.106, seg=18)
    add_cyl("Warkop_JarGulaLid", m_red_plastic, col_l2, (-0.04, 2.66, 1.096), r=0.058, d=0.020, seg=20, outline=OL_SMALL, mat_outline=mat_out)
    _add_uv_label_wrap("Warkop_JarGulaLbl", m_pkg_gula_lbl, col_l2, (-0.04, 2.66, 0.996), r=0.0552, height=0.052, arc_span=1.5, seg=12)

    # Etalase Kaca Mini (kaca super bening + tumpukan MIE GORENG & SOTO MIE bertekstur kemasan!)
    et_piv = bpy.data.objects.new("Warkop_Etalase_Pivot", None)
    et_piv.location = (0.66, 2.66, 0.944)
    move_to_col(et_piv, col_l2)
    add_box("Etalase_Bot", m_wood_dark, col_l2, (0.0, 0.0, 0.010), size=(0.56, 0.34, 0.020), bevel=0.003, outline=OL_PROP, mat_outline=mat_out, parent=et_piv)
    add_box("Etalase_MidShelf", m_wood_table, col_l2, (0.0, 0.0, 0.195), size=(0.52, 0.30, 0.014), parent=et_piv)
    add_box("Etalase_Top", m_wood_dark, col_l2, (0.0, 0.0, 0.385), size=(0.56, 0.34, 0.020), bevel=0.003, outline=OL_PROP, mat_outline=mat_out, parent=et_piv)
    for ex in [-0.268, 0.268]:
        for ey in [-0.158, 0.158]:
            add_box(f"Etalase_Post_{ex:+.3f}_{ey:+.3f}", m_wood_dark, col_l2, (ex, ey, 0.198), size=(0.022, 0.022, 0.375), parent=et_piv)
    for gname, gloc, gsize in [
        ("Etalase_GlassF", (0.0, -0.158, 0.198), (0.51, 0.004, 0.35)),
        ("Etalase_GlassL", (-0.268, 0.0, 0.198), (0.004, 0.29, 0.35)),
        ("Etalase_GlassR", (0.268, 0.0, 0.198), (0.004, 0.29, 0.35)),
    ]:
        gobj = add_box(gname, m_glass_flat, col_l2, gloc, size=gsize, parent=et_piv)
        gobj.visible_shadow = False

    for mi, (mx, mz, mmat) in enumerate([
        (-0.15, 0.082, m_pkg_mie_goreng), (-0.15, 0.082, m_pkg_mie_goreng),
        (0.01, 0.082, m_pkg_mie_goreng), (0.16, 0.082, m_pkg_mie_soto),
        (-0.15, 0.265, m_pkg_mie_soto), (0.01, 0.265, m_pkg_mie_goreng), (0.16, 0.265, m_pkg_mie_soto),
    ]):
        my_off = -0.05 if mi != 1 else 0.04
        _add_uv_pillow_pouch(f"Etalase_Mie_{mi}", mmat, col_l2, (mx, my_off, mz), (0.08, 0.0, 0.0), sx=0.135, sy=0.036, sz=0.110, outline=OL_SMALL, mat_out=mat_out, parent=et_piv)

    # Hanging Enamel Lampshade + Warm Tungsten Bulb
    add_cable_catenary("Warkop_BulbWire", (0.0, 1.55, 2.46), (0.0, 1.55, 2.09), 0.0, 0.005, m_iron_dark, col_l2, steps=4)
    add_cyl("Warkop_BulbSocket", m_iron_dark, col_l2, (0.0, 1.55, 2.09), r=0.022, d=0.042, seg=12)
    m_shade_g = make_stylized_mat("Mat_Warkop_LampShade", "#166534", tex_kind="metal_brushed", glossy=True, gloss_strength=0.26)
    add_cone("Warkop_LampShade", m_shade_g, col_l2, (0.0, 1.55, 2.04), r1=0.175, r2=0.035, d=0.10, seg=22, outline=OL_PROP, mat_outline=mat_out)
    add_sphere("Warkop_BulbMesh", m_bulb_glow, col_l2, (0.0, 1.55, 1.97), r=0.036, seg=14)

    # Cluster B: Streetlamp, Utility Pole, Hollow Trash Bin & Tropical Potted Plant
    add_cyl("Warkop_StreetlampPost", m_iron_dark, col_l2, (-3.45, -0.15, 2.10), r=0.052, d=3.95, seg=14, outline=OL_ARCH, mat_outline=mat_out)
    add_box("Warkop_StreetlampArm", m_iron_dark, col_l2, (-3.45, -0.35, 3.85), (-0.18, 0.0, 0.0), size=(0.068, 0.68, 0.068))
    add_box("Warkop_StreetlampGlow", m_headlight, col_l2, (-3.45, -0.62, 3.75), size=(0.18, 0.28, 0.05))
    add_cyl("Warkop_UtilityPole", m_iron_dark, col_l2, (3.45, -0.10, 2.55), r=0.082, d=4.90, seg=14, outline=OL_ARCH, mat_outline=mat_out)
    for wi in range(2):
        add_cable_catenary(f"Warkop_PowerLine_{wi}", (-6.0, -0.10 + wi * 0.14, 4.4), (6.0, -0.10 + wi * 0.14, 4.4), 0.35, 0.011, m_iron_dark, col_l2)

    _add_hollow_vessel(
        "Warkop_TrashBin",
        make_stylized_mat("Mat_Warkop_BinGreen", "#15803D", tex_kind="plain_noise", hex_alt="#14532D"),
        col_l2,
        (-2.85, 0.65, 0.14),
        r_bot=0.17,
        r_top=0.215,
        height=0.52,
        wall=0.010,
        rim_flare=0.012,
        seg=20,
        outline=OL_PROP,
        mat_outline=mat_out,
    )
    _add_tropical_potted_plant(
        "Warkop_Shrub_",
        (2.85, 0.45, 0.14),
        col_l2,
        m_red_plastic,
        m_soil,
        make_stylized_mat("Mat_Warkop_LeafA", "#166534", tex_kind="foliage", hex_alt="#14532D"),
        make_stylized_mat("Mat_Warkop_LeafB", "#22C55E", tex_kind="foliage", hex_alt="#16A34A"),
        mat_out,
        OL_PROP,
        seed=33,
    )

    # Cluster C: Passing Traffic Silhouettes + Distant Night City Bokeh Orbs
    car_piv = bpy.data.objects.new("Traffic_Sedan_Pivot", None)
    car_piv.location = (-5.8, -2.65, 0.0)
    move_to_col(car_piv, col_dyn)
    add_box("Sedan_Body", m_iron_dark, col_dyn, (0.0, 0.0, 0.46), size=(3.05, 1.38, 0.54), bevel=0.08, outline=OL_FURN, mat_outline=mat_out, parent=car_piv)
    add_box("Sedan_Cabin", m_iron_dark, col_dyn, (0.16, 0.0, 0.90), size=(1.55, 1.18, 0.44), bevel=0.08, parent=car_piv)
    add_box("Sedan_Glass", m_glass_flat, col_dyn, (0.16, 0.0, 0.91), size=(1.42, 1.20, 0.30), parent=car_piv)
    for wx in [-0.96, 0.96]:
        for wy in [-0.68, 0.68]:
            add_cyl(f"Sedan_Wheel_{wx:+.2f}_{wy:+.2f}", m_iron_dark, col_dyn, (wx, wy, 0.24), (math.pi * 0.5, 0.0, 0.0), r=0.24, d=0.14, seg=16, parent=car_piv)
            add_cyl(f"Sedan_Rim_{wx:+.2f}_{wy:+.2f}", m_alum, col_dyn, (wx, wy + (0.015 if wy > 0 else -0.015), 0.24), (math.pi * 0.5, 0.0, 0.0), r=0.13, d=0.12, seg=12, parent=car_piv)
    for ty in [-0.48, 0.48]:
        add_box(f"Sedan_TailLight_{ty:+.2f}", m_taillight, col_dyn, (1.53, ty, 0.54), size=(0.04, 0.24, 0.11), parent=car_piv)
        add_box(f"Sedan_HeadLight_{ty:+.2f}", m_headlight, col_dyn, (-1.53, ty, 0.48), size=(0.04, 0.24, 0.11), parent=car_piv)

    moto_piv = bpy.data.objects.new("Traffic_Motorbike_Pivot", None)
    moto_piv.location = (3.55, -1.75, 0.0)
    move_to_col(moto_piv, col_dyn)
    add_box("Moto_Frame", m_iron_dark, col_dyn, (0.0, 0.0, 0.52), size=(1.32, 0.26, 0.30), bevel=0.05, outline=OL_FURN, mat_outline=mat_out, parent=moto_piv)
    add_box("Moto_FrontShield", m_iron_dark, col_dyn, (-0.48, 0.0, 0.66), (0.0, -0.25, 0.0), size=(0.24, 0.28, 0.46), bevel=0.04, parent=moto_piv)
    add_cyl("Moto_Handlebar", m_alum, col_dyn, (-0.45, 0.0, 0.90), (math.pi * 0.5, 0.0, 0.0), r=0.014, d=0.58, seg=10, parent=moto_piv)
    add_box("Moto_Seat", m_wood_dark, col_dyn, (0.18, 0.0, 0.70), size=(0.64, 0.24, 0.08), bevel=0.025, parent=moto_piv)
    add_cyl("Moto_WheelF", m_iron_dark, col_dyn, (-0.56, 0.0, 0.26), (math.pi * 0.5, 0.0, 0.0), r=0.26, d=0.085, seg=16, parent=moto_piv)
    add_cyl("Moto_WheelB", m_iron_dark, col_dyn, (0.56, 0.0, 0.26), (math.pi * 0.5, 0.0, 0.0), r=0.26, d=0.085, seg=16, parent=moto_piv)
    add_sphere("Moto_TailLight", m_taillight, col_dyn, (0.68, 0.0, 0.62), r=0.055, parent=moto_piv)
    add_sphere("Moto_HeadLight", m_headlight, col_dyn, (-0.60, 0.0, 0.78), r=0.065, parent=moto_piv)

    m_bokeh_r = make_translucent_fx_mat("Mat_Bokeh_Red", "#FF3B3B", alpha=0.32, emission_strength=3.0)
    m_bokeh_y = make_translucent_fx_mat("Mat_Bokeh_Amber", "#FBBF24", alpha=0.30, emission_strength=3.0)
    for bi, (bx, by, bz, br, bmat) in enumerate([
        (-8.6, -2.8, 1.5, 0.16, m_bokeh_r), (-10.2, -3.5, 2.2, 0.22, m_bokeh_y), (-7.8, 2.6, 2.6, 0.15, m_bokeh_y),
        (8.2, -2.4, 1.4, 0.16, m_bokeh_y), (9.8, -3.4, 2.3, 0.20, m_bokeh_r), (7.6, 2.8, 2.7, 0.14, m_bokeh_r),
    ]):
        bobj = add_sphere(f"Warkop_BokehOrb_{bi}", bmat, col_dyn, (bx, by, bz), r=br, seg=12, rings=8)
        bobj.visible_shadow = False

    # Rich Opposite Streetscape & Night Jakarta Skyline (menghilangkan area latar kosong gelap!)
    m_ruko_wall_a = make_stylized_mat("Mat_Warkop_RukoA", "#334155", tex_kind="plaster_peel", hex_alt="#1E293B")
    m_ruko_wall_b = make_stylized_mat("Mat_Warkop_RukoB", "#3F3733", tex_kind="concrete_office", hex_alt="#292524")
    m_ruko_shutter = make_stylized_mat("Mat_Warkop_Shutter", "#475569", tex_kind="metal_brushed", hex_alt="#334155")
    m_sign_amber = make_emissive_mat("Mat_Warkop_SignAmber", "#F59E0B", strength=2.8)
    m_sign_cyan = make_emissive_mat("Mat_Warkop_SignCyan", "#38BDF8", strength=2.6)
    m_sign_red = make_emissive_mat("Mat_Warkop_SignRed", "#F87171", strength=2.8)
    m_sign_green = make_emissive_mat("Mat_Warkop_SignGreen", "#34D399", strength=2.5)
    m_win_warm = make_emissive_mat("Mat_Warkop_BgWinWarm", "#FDE68A", strength=1.8)
    m_sky_bldg = make_stylized_mat("Mat_Warkop_BgSky", "#0F172A", tex_kind="concrete_office", hex_alt="#020617")
    m_bg_bark = make_stylized_mat("Mat_Warkop_BgBark", "#3B281E", tex_kind="wood_plank")
    m_bg_leaf = make_stylized_mat("Mat_Warkop_BgLeaf", "#14532D", tex_kind="foliage", hex_alt="#052E16")

    # Trotoar seberang jalan (Y=-5.2..-6.4) & 6 Ruko 2 lantai Indonesia (Y=-7.8)
    add_box("Warkop_OppCurb", m_ruko_shutter, col_l3, (0.0, -5.6, 0.08), size=(30.0, 2.2, 0.16))
    ruko_signs = [m_sign_amber, m_sign_cyan, m_sign_red, m_sign_green, m_sign_amber, m_sign_cyan]
    for ri in range(6):
        rx = -10.5 + ri * 4.2
        ry = -8.2
        rh = 5.6 + (ri % 2) * 0.9
        rmat = m_ruko_wall_a if ri % 2 == 0 else m_ruko_wall_b
        add_box(f"BgRuko_Body_{ri}", rmat, col_l3, (rx, ry, rh * 0.5), size=(3.95, 3.2, rh), outline=OL_ARCH * 0.7, mat_outline=mat_out)
        add_box(f"BgRuko_Shutter_{ri}", m_ruko_shutter, col_l3, (rx, ry + 1.56, 1.35), size=(3.2, 0.10, 2.4))
        add_box(f"BgRuko_Awning_{ri}", m_ruko_wall_b, col_l3, (rx, ry + 1.95, 2.75), (-0.22, 0.0, 0.0), size=(3.85, 0.85, 0.10))
        add_box(f"BgRuko_Sign_{ri}", ruko_signs[ri], col_l3, (rx, ry + 1.72, 3.22), size=(2.6, 0.14, 0.54))
        for wx_off in [-0.95, 0.95]:
            add_box(f"BgRuko_Win_{ri}_{wx_off:+.2f}", m_win_warm if (ri + int(wx_off > 0)) % 2 == 0 else m_sign_cyan, col_l3, (rx + wx_off, ry + 1.61, 4.35), size=(0.95, 0.06, 0.85))
        if ri < 5:
            tx = rx + 2.1
            add_cyl(f"BgRoadTree_Trunk_{ri}", m_bg_bark, col_l3, (tx, -5.1, 1.3), r=0.11, d=2.6, seg=7)
            add_sphere(f"BgRoadTree_Leaf_{ri}", m_bg_leaf, col_l3, (tx, -5.1, 2.9), scale=(0.82, 0.82, 1.05), seg=9, rings=6)

    # 3 Lampu jalan trotoar seberang (Y=-4.7)
    for sx in [-6.2, 0.0, 6.2]:
        add_cyl(f"OppLamp_Post_{sx:+.1f}", m_iron_dark, col_l3, (sx, -4.75, 2.2), r=0.055, d=4.4, seg=8)
        add_box(f"OppLamp_Arm_{sx:+.1f}", m_iron_dark, col_l3, (sx, -4.45, 4.3), (0.15, 0.0, 0.0), size=(0.06, 0.72, 0.06))
        add_box(f"OppLamp_Glow_{sx:+.1f}", m_headlight, col_l3, (sx, -4.15, 4.22), size=(0.18, 0.28, 0.05))

    # 12 Gedung pencakar langit malam jauh (Y=-16..-26) dengan jendela menyala + suar merah atap
    rng_bg = random.Random(404)
    for gi in range(12):
        gx = -16.5 + gi * 3.0 + rng_bg.uniform(-0.3, 0.3)
        gy = -16.5 - (gi % 3) * 4.0
        gh = rng_bg.uniform(11.0, 22.0)
        gw = rng_bg.uniform(2.2, 3.4)
        add_box(f"BgSky_Tower_{gi}", m_sky_bldg, col_l3, (gx, gy, gh * 0.5), size=(gw, gw * 0.9, gh))
        add_sphere(f"BgSky_Beacon_{gi}", m_sign_red, col_l3, (gx, gy, gh + 0.4), r=0.10, seg=6, rings=5)
        for wf in range(3, int(gh) - 1, 2):
            if rng_bg.random() < 0.65:
                add_box(f"BgSky_Win_{gi}_{wf}", m_win_warm if rng_bg.random() < 0.7 else m_sign_cyan, col_l3, (gx + rng_bg.uniform(-0.4, 0.4), gy + gw * 0.455, float(wf)), size=(gw * 0.55, 0.05, 0.35))

    # Dinding kios/ruko pengapit kiri & kanan tenda Warkop (X=-5.4 & X=+5.4) agar tidak hitam kosong di pinggir frame
    for side_tag, sx in [("L", -5.2), ("R", 5.2)]:
        add_box(f"SideKiosk_Wall_{side_tag}", m_ruko_wall_b, col_l2, (sx, 2.2, 1.9), size=(2.6, 3.6, 3.8), outline=OL_ARCH * 0.7, mat_outline=mat_out)
        add_box(f"SideKiosk_Shutter_{side_tag}", m_ruko_shutter, col_l2, (sx, 0.36, 1.35), size=(2.1, 0.08, 2.3))
        add_box(f"SideKiosk_Sign_{side_tag}", m_sign_amber if side_tag == "L" else m_sign_cyan, col_l2, (sx, 0.34, 2.85), size=(1.7, 0.10, 0.42))

    # ================================================================
    # 4. L3_MICROCLUTTER — Gerimis Halus, Riak Genangan Tipis, Daun Basah
    # ================================================================
    m_rain = make_translucent_fx_mat("Mat_Warkop_Rain", "#CFE8FF", alpha=0.11, emission_strength=0.75)
    rng = random.Random(2026)
    for ri in range(44):
        rx = rng.uniform(-3.8, 3.8)
        ry = rng.uniform(-3.4, 0.08)
        rz = rng.uniform(0.35, 2.65)
        rlen = rng.uniform(0.22, 0.38)
        robj = add_cyl(f"Warkop_RainStreak_{ri}", m_rain, col_dyn, (rx, ry, rz), (0.06, 0.11, 0.0), r=0.0012, d=rlen, seg=5)
        robj.visible_shadow = False

    m_ripple = make_translucent_fx_mat("Mat_Warkop_Ripple", "#A5C9EA", alpha=0.14, emission_strength=0.45)
    for pi, (px, py, pr) in enumerate([(-1.2, -1.45, 0.24), (1.35, -1.75, 0.28), (-2.4, -2.10, 0.20), (0.25, -1.15, 0.18)]):
        rip_a = add_torus(f"Warkop_PuddleRippleA_{pi}", m_ripple, col_l3, (px, py, 0.003), maj=pr, min_r=0.0022, seg=24, mseg=6)
        rip_b = add_torus(f"Warkop_PuddleRippleB_{pi}", m_ripple, col_l3, (px, py, 0.003), maj=pr * 0.56, min_r=0.0018, seg=20, mseg=6)
        rip_a.visible_shadow = False
        rip_b.visible_shadow = False

    m_leaf_wet = make_stylized_mat("Mat_Warkop_WetLeaf", "#4D5E2A", tex_kind="foliage", glossy=True, gloss_strength=0.30)
    for li in range(8):
        add_box(f"Warkop_WetLeaf_{li}", m_leaf_wet, col_l3, (-2.5 + li * 0.72 + rng.uniform(-0.1, 0.1), -0.20 + rng.uniform(-0.10, 0.18), 0.143), (0.0, 0.0, rng.uniform(0, 3.14)), size=(0.062, 0.032, 0.004))

    return dict(
        root_col=root_col,
        subcols=cols,
        sun=moon_obj,
        bulb_light=bulb_light_obj,
        anchors=dict(
            bima_bench=(-0.45, 0.62, 0.14),
            bima_stand=(-0.55, 0.32, 0.14),
            mas_agung=(0.25, 2.02, 0.14),
        ),
    )