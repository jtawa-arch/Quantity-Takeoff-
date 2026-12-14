"""Bounded, rotation-aware PDF viewport rendering. No full-sheet giant bitmap."""
import math
import threading
from functools import lru_cache
from pathlib import Path

import fitz

MAX_PIXELS = 3_000_000
MAX_SIDE = 2400
MAX_SCALE = 12
_lock = threading.RLock()


def render_detail(path, page_number, region, scale):
    try:
        values = tuple(float(region[k]) for k in ('x', 'y', 'width', 'height'))
        scale = float(scale)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Área de detalhe inválida.') from exc
    x, y, w, h = values
    if not all(math.isfinite(v) for v in (*values, scale)):
        raise ValueError('Coordenadas de detalhe inválidas.')
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > 1.000001 or y+h > 1.000001:
        raise ValueError('Área de detalhe fora da página.')
    if not .1 <= scale <= MAX_SCALE:
        raise ValueError('Escala de detalhe fora do limite.')
    path = Path(path).resolve()
    stamp = path.stat()
    # Cache only immutable PNG bytes. No PyMuPDF document crosses threads.
    with _lock:
        return _render(str(path), stamp.st_mtime_ns, stamp.st_size, page_number, values, scale)


@lru_cache(maxsize=8)
def _render(path, modified, size, page_number, region, scale):
    with fitz.open(path) as doc:
        if not 0 <= page_number < len(doc):
            raise ValueError('Página inexistente.')
        page = doc[page_number]
        W, H = page.rect.width, page.rect.height
        x, y, w, h = region
        clip = fitz.Rect(x*W, y*H, (x+w)*W, (y+h)*H) & page.rect
        if min(clip.width, clip.height) < .1:
            raise ValueError('Área de detalhe muito pequena.')
        scale = min(scale, (MAX_SIDE-2)/clip.width, (MAX_SIDE-2)/clip.height,
                    math.sqrt((MAX_PIXELS-10000)/(clip.width*clip.height)))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip,
                              colorspace=fitz.csRGB, alpha=False)
        # Raster coordinates include integer pixel rounding. Return exact extent.
        bounds = (pix.x/scale/W, pix.y/scale/H, pix.width/scale/W, pix.height/scale/H)
        return pix.tobytes('png'), bounds, (pix.width, pix.height)

def crops(path, page_number, boxes, pixels):
    """Recortes quadrados de uma página, em PNG. A página é lida uma vez e cada recorte sai em milissegundos.

    ``boxes``: [(centro x, centro y, lado)], em pontos da página como ela aparece (já com o giro da folha).
    """
    with _lock, fitz.open(path) as doc:
        page = doc[page_number]
        drawing, out = page.get_displaylist(), []
        for x, y, side in boxes:
            scale = pixels/side
            clip = fitz.Rect(x-side/2, y-side/2, x+side/2, y+side/2) & page.rect
            if clip.is_empty:
                out.append(None); continue
            out.append(drawing.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, colorspace=fitz.csRGB, alpha=0).tobytes('png'))
        return out
