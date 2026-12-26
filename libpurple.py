"""
libpurple - biblioteca de cor para icones, baseada no duckduckimage.

O duckduckimage faz o trabalho pesado: decodifica BMP/IMC e identifica a
resolucao do icone. O libpurple entra por cima para "dar vida" as cores:
aumenta saturacao e vibrancia (o IMC tem dificuldade com cores saturadas,
entao compensamos aqui antes de gravar).

Uso rapido:
  from libpurple import load_icon, enhance, save_imc
  icon = load_icon("logo.png")          # duckduckimage identifica/decodifica
  icon = enhance(icon, saturation=1.6)  # deixa mais saturado/colorido
  save_imc(icon, "logo.imc")
"""
from __future__ import annotations
import colorsys
from typing import Dict, Any, List, Tuple

import duckduckimage as ddi

RGBA = Tuple[int, int, int, int]


def load_icon(source) -> Dict[str, Any]:
    """Carrega icone (PNG/BMP/IMC). Decodificacao BMP/IMC via duckduckimage."""
    # IMC/BMP: delega ao duckduckimage (decoder + identificacao)
    if isinstance(source, (bytes, bytearray)):
        head = bytes(source[:4])
        if head[:4] == ddi.MAGIC or head[:2] == b"BM":
            info = ddi.identify_resolution(source)
            img = ddi.decode(source)
            img["info"] = info
            return img
    else:
        try:
            info = ddi.identify_resolution(source)
            img = ddi.decode(source)
            img["info"] = info
            return img
        except Exception:
            pass
    # PNG/outros: carrega via Pillow e normaliza para o formato do duckduckimage
    try:
        from PIL import Image
    except Exception as e:
        raise ValueError("Para PNG instale Pillow (pip install pillow)") from e
    im = Image.open(source).convert("RGBA")
    pixels = list(im.getdata())
    w, h = im.size
    return {"format": "png", "width": w, "height": h, "pixels": pixels, "info": {"format": "png", "width": w, "height": h, "name": str(source)}}


def enhance(icon: Dict[str, Any], saturation: float = 1.6, vibrance: float = 0.25, contrast: float = 1.05) -> Dict[str, Any]:
    """Deixa as cores mais saturadas/vivas. Retorna nova imagem (nao altera a original).

    saturation: multiplicador de saturacao (>1 = mais saturado)
    vibrance: boost extra em cores pouco saturadas (0..1)
    contrast: leve ajuste de contraste
    """
    out = dict(icon)
    out["pixels"] = [_enhance_px(px, saturation, vibrance, contrast) for px in icon["pixels"]]
    out["enhanced"] = {"saturation": saturation, "vibrance": vibrance, "contrast": contrast}
    return out


def _enhance_px(px: RGBA, saturation: float, vibrance: float, contrast: float) -> RGBA:
    r, g, b, a = px
    if a == 0:
        return px
    # normalize
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    # contrast around mid
    rf = _clamp((rf - 0.5) * contrast + 0.5)
    gf = _clamp((gf - 0.5) * contrast + 0.5)
    bf = _clamp((bf - 0.5) * contrast + 0.5)
    h, s, v = colorsys.rgb_to_hsv(rf, gf, bf)
    # vibrance: boosts low-sat colors more
    vib = vibrance * (1.0 - s)
    s = _clamp(s * saturation + vib)
    # tiny value lift to avoid muddy darks
    v = _clamp(v * (1.0 + (saturation - 1.0) * 0.08))
    r2, g2, b2 = colorsys.hsv_to_rgb(h, s, v)
    return (int(round(r2 * 255)), int(round(g2 * 255)), int(round(b2 * 255)), a)


def _clamp(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def to_imc_bytes(icon: Dict[str, Any]) -> bytes:
    """Codifica o icone como IMC1 (256 cores) usando o encoder do duckduckimage."""
    return ddi.encode_imc(icon["width"], icon["height"], icon["pixels"])


def save_imc(icon: Dict[str, Any], path: str) -> str:
    data = to_imc_bytes(icon)
    with open(path, "wb") as f:
        f.write(data)
    return path


def info(source) -> Dict[str, Any]:
    """Identifica resolucao/formato (delegado ao duckduckimage)."""
    return ddi.identify_resolution(source)


def convert_to_imc(source, dest: str, saturation: float = 1.6, vibrance: float = 0.25, contrast: float = 1.05) -> Dict[str, Any]:
    """Pipeline completo: carrega -> realca cor (libpurple) -> grava IMC (duckduckimage)."""
    icon = load_icon(source)
    icon2 = enhance(icon, saturation=saturation, vibrance=vibrance, contrast=contrast)
    save_imc(icon2, dest)
    return {
        "src": str(source),
        "dest": dest,
        "width": icon2["width"],
        "height": icon2["height"],
        "format_out": "imc",
        "enhanced": icon2.get("enhanced"),
        "identified_by": "duckduckimage",
    }


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser(description="libpurple - realce de cor + conversao para IMC (base: duckduckimage)")
    ap.add_argument("inputs", nargs="+", help="arquivos de entrada (png/bmp/imc)")
    ap.add_argument("-o", "--outdir", default=".", help="diretorio de saida")
    ap.add_argument("--saturation", type=float, default=1.6)
    ap.add_argument("--vibrance", type=float, default=0.25)
    ap.add_argument("--contrast", type=float, default=1.05)
    ap.add_argument("--info", action="store_true", help="apenas identificar resolucao")
    args = ap.parse_args()
    import os
    os.makedirs(args.outdir, exist_ok=True)
    for src in args.inputs:
        if args.info:
            print(json.dumps(ddi.identify_resolution(src), ensure_ascii=False))
            continue
        base = os.path.splitext(os.path.basename(src))[0] + ".imc"
        dest = os.path.join(args.outdir, base)
        res = convert_to_imc(src, dest, args.saturation, args.vibrance, args.contrast)
        print(json.dumps(res, ensure_ascii=False))
