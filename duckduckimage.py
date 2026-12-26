"""
duckduckimage - decodificador de BMP e IMC.
Responsavel por decodificar BMP/IMC e identificar a resolucao do icone.
Formato IMC (256 cores), binario compilado estilo BMG (header + paleta + pixels):
  0x00  4s   magic "IMC1"
  0x04  H    largura (little-endian)
  0x06  H    altura
  0x08  B    bpp (8)
  0x09  B    flags (bit0=transparencia)
  0x0A  H    cores na paleta (1..256)
  0x0C  256*4 paleta RGBA (1024 bytes)
  0x40C W*H  indices de pixels (1 byte por pixel, row-major, top-down)
"""
from __future__ import annotations
import struct
from typing import Tuple, Dict, Any

MAGIC = b"IMC1"
HEADER_FMT = "<4sHHBBH"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 12
PALETTE_BYTES = 256 * 4


def _u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def _u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def identify_resolution(source) -> Dict[str, Any]:
    """Identifica resolucao e formato de um icone (BMP ou IMC)."""
    data, name = _read_source(source)
    if data[:4] == MAGIC:
        w, h, bpp, flags, n = struct.unpack_from("<HHBBH", data, 4)
        return {"format": "imc", "width": w, "height": h, "bpp": bpp, "colors": n, "name": name}
    if data[:2] == b"BM":
        w = struct.unpack_from("<i", data, 18)[0]
        h_raw = struct.unpack_from("<i", data, 22)[0]
        bpp = _u16(data, 28)
        return {"format": "bmp", "width": abs(w), "height": abs(h_raw), "bpp": bpp, "name": name}
    raise ValueError("Formato nao suportado (esperado BMP ou IMC)")


def decode_bmp(source) -> Dict[str, Any]:
    """Decodifica BMP (24/32bpp sem compressao) para RGBA."""
    data, name = _read_source(source)
    if data[:2] != b"BM":
        raise ValueError("BMP invalido")
    pixel_off = _u32(data, 10)
    dib = _u32(data, 14)
    if dib < 40:
        raise ValueError("DIB BMP nao suportado")
    w = struct.unpack_from("<i", data, 18)[0]
    h_raw = struct.unpack_from("<i", data, 22)[0]
    bpp = _u16(data, 28)
    comp = _u32(data, 30)
    if comp not in (0, 3):
        raise ValueError("Compressao BMP nao suportada")
    if bpp not in (24, 32):
        raise ValueError("Apenas BMP 24/32bpp suportado")
    top_down = h_raw < 0
    h = abs(h_raw)
    row_bytes = ((bpp * w + 31) // 32) * 4
    pixels = []
    for row in range(h):
        src_row = row if top_down else (h - 1 - row)
        off = pixel_off + src_row * row_bytes
        for x in range(w):
            p = off + x * (bpp // 8)
            b, g, r = data[p], data[p + 1], data[p + 2]
            a = data[p + 3] if bpp == 32 else 255
            pixels.append((r, g, b, a))
    return {"format": "bmp", "width": w, "height": h, "pixels": pixels, "name": name}


def decode_imc(source) -> Dict[str, Any]:
    """Decodifica IMC1 (256 cores) para RGBA."""
    data, name = _read_source(source)
    if data[:4] != MAGIC:
        raise ValueError("IMC invalido: magic ausente")
    magic, w, h, bpp, flags, ncolors = struct.unpack_from(HEADER_FMT, data, 0)
    if bpp != 8:
        raise ValueError("IMC: apenas 8bpp suportado")
    pal_off = HEADER_SIZE
    pal = []
    for i in range(256):
        o = pal_off + i * 4
        r, g, b, a = data[o:o + 4]
        pal.append((r, g, b, a))
    pix_off = pal_off + PALETTE_BYTES
    expected = w * h
    idx = list(data[pix_off:pix_off + expected])
    if len(idx) != expected:
        raise ValueError("IMC truncado")
    pixels = [pal[i] if i < len(pal) else (0, 0, 0, 255) for i in idx]
    return {"format": "imc", "width": w, "height": h, "pixels": pixels, "palette": pal[:ncolors], "flags": flags, "name": name}


def encode_imc(width: int, height: int, pixels_rgba, palette_rgba=None) -> bytes:
    """Codifica pixels RGBA em IMC1 (256 cores).
    pixels_rgba: lista de (r,g,b,a) com width*height itens.
    palette_rgba: paleta de ate 256 cores RGBA; se None, quantiza automaticamente.
    """
    if len(pixels_rgba) != width * height:
        raise ValueError("Tamanho de pixels nao confere com largura*altura")
    if palette_rgba is None:
        indices, palette_rgba = quantize_256(pixels_rgba)
    else:
        pal = list(palette_rgba)[:256]
        # map pixels to nearest palette entry
        indices = [nearest_index(px, pal) for px in pixels_rgba]
        palette_rgba = pal
    # pad palette to 256
    pal = list(palette_rgba)
    while len(pal) < 256:
        pal.append((0, 0, 0, 0))
    pal = pal[:256]
    flags = 1 if any(a < 255 for _, _, _, a in pal) else 0
    header = struct.pack(HEADER_FMT, MAGIC, width, height, 8, flags, min(len(palette_rgba), 256))
    pal_bytes = bytearray()
    for r, g, b, a in pal:
        pal_bytes.extend([r & 255, g & 255, b & 255, a & 255])
    pix_bytes = bytes(i & 255 for i in indices)
    return header + bytes(pal_bytes) + pix_bytes


def quantize_256(pixels_rgba):
    """Quantizacao simples por mediana (median-cut-like por popularidade/buckets) para 256 cores."""
    # preserve exact colors first (good for icons/logos)
    unique = []
    seen = {}
    for px in pixels_rgba:
        if px not in seen:
            seen[px] = len(unique)
            unique.append(px)
    if len(unique) <= 256:
        pal = list(unique)
        idx = [seen[px] for px in pixels_rgba]
        return idx, pal
    # fallback: bucket quantization in RGB space (4x4x4x4 = 256 buckets)
    buckets = {}
    for px in pixels_rgba:
        r, g, b, a = px
        key = (r >> 6, g >> 6, b >> 6, a >> 6)
        buckets.setdefault(key, []).append(px)
    # if still too many buckets collapse; build palette from bucket averages
    pal = []
    bucket_index = {}
    for key, items in buckets.items():
        n = len(items)
        r = sum(p[0] for p in items) // n
        g = sum(p[1] for p in items) // n
        b = sum(p[2] for p in items) // n
        a = sum(p[3] for p in items) // n
        bucket_index[key] = len(pal)
        pal.append((r, g, b, a))
    # if >256 (shouldn't happen with 4x4x4x4) merge by nearest
    while len(pal) > 256:
        pal.pop()
    idx = []
    for px in pixels_rgba:
        r, g, b, a = px
        key = (r >> 6, g >> 6, b >> 6, a >> 6)
        idx.append(bucket_index.get(key, nearest_index(px, pal)))
    return idx, pal


def nearest_index(px, palette):
    r, g, b, a = px
    best = 0
    bestd = 10 ** 9
    for i, (pr, pg, pb, pa) in enumerate(palette):
        d = (r - pr) * (r - pr) + (g - pg) * (g - pg) + (b - pb) * (b - pb) + (a - pa) * (a - pa)
        if d < bestd:
            bestd = d
            best = i
            if d == 0:
                break
    return best


def decode(source) -> Dict[str, Any]:
    data, name = _read_source(source)
    if data[:4] == MAGIC:
        return decode_imc(data)
    if data[:2] == b"BM":
        return decode_bmp(data)
    raise ValueError("Formato nao suportado")


def _read_source(source):
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), "<bytes>"
    with open(source, "rb") as f:
        return f.read(), str(source)
