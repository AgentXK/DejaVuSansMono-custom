"""Draw previews from actual font outlines and native text rasterization."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import math
from pathlib import Path

import freetype
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

STYLES = (
    ('Regular', 'DejaVuSansMono.ttf'),
    ('Oblique', 'DejaVuSansMono-Oblique.ttf'),
    ('Bold', 'DejaVuSansMono-Bold.ttf'),
    ('Bold Oblique', 'DejaVuSansMono-BoldOblique.ttf'),
)
POWERLINE = (*range(0xE0A0, 0xE0A4), *range(0xE0B0, 0xE0C0))
PAPER = '#F5F5F1'
INK = '#202C31'
MUTED = '#657177'
RULE = '#D5DBD9'
ACCENT = '#25646B'
CAPTION_ROOT = Path(__file__).resolve().parents[1] / 'upstream'
CAPTION_FAMILY = 'DejaVuSansMono'


def set_caption_fonts(root, ui_font_dir):
    global CAPTION_ROOT, CAPTION_FAMILY
    CAPTION_ROOT = ui_font_dir if ui_font_dir is not None else root / 'upstream'
    CAPTION_FAMILY = 'DejaVuSans' if ui_font_dir is not None else 'DejaVuSansMono'
    ui.cache_clear()


@lru_cache(maxsize=16)
def ui(size, bold=False):
    filename = CAPTION_FAMILY + ('-Bold.ttf' if bold else '.ttf')
    return ImageFont.truetype(str(CAPTION_ROOT / filename), size)


def label(draw, x, y, text, size=17, fill=MUTED, bold=False):
    draw.text((x, y), text, font=ui(size, bold), fill=fill, anchor='lt')


def actual_text(draw, path, xy, text, size, fill=INK):
    face = ImageFont.truetype(str(path), size)
    draw.text(xy, text, font=face, fill=fill, anchor='ls')


def outline_text(image, path, xy, text, size, fill=INK):
    """Render actual outlines, preserving fractional origins and advances."""
    face = freetype.Face(str(path))
    face.set_pixel_sizes(0, size)
    matrix = freetype.Matrix(0x10000, 0, 0, 0x10000)
    flags = (freetype.FT_LOAD_NO_HINTING | freetype.FT_LOAD_NO_AUTOHINT |
             freetype.FT_LOAD_NO_BITMAP | freetype.FT_LOAD_RENDER)
    x, baseline = map(float, xy)
    integer_baseline = math.floor(baseline)
    y_phase = round((integer_baseline - baseline) * 64)
    for char in text:
        integer_x = math.floor(x)
        x_phase = round((x - integer_x) * 64)
        face.set_transform(matrix, freetype.Vector(x_phase, y_phase))
        face.load_char(char, flags)
        slot = face.glyph
        bitmap = slot.bitmap
        if bitmap.width and bitmap.rows:
            if bitmap.pixel_mode != freetype.FT_PIXEL_MODE_GRAY:
                raise ValueError('Expected grayscale rasterization of real glyph outlines')
            mask = Image.frombytes('L', (bitmap.width, bitmap.rows), bytes(bitmap.buffer),
                                   'raw', 'L', abs(bitmap.pitch), 1 if bitmap.pitch > 0 else -1)
            image.paste(fill, (integer_x + slot.bitmap_left, integer_baseline - slot.bitmap_top), mask)
        x += slot.advance.x / 64
    return x


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe_font(path):
    with TTFont(path) as font:
        cmap = font.getBestCmap()
        name = cmap[ord('~')]
        glyph = font['glyf'][name]
        glyph.recalcBounds(font['glyf'])
        return {
            'filename': path.name,
            'sha256': digest(path),
            'family': font['name'].getDebugName(1),
            'style': font['name'].getDebugName(2),
            'version': font['name'].getDebugName(5),
            'units_per_em': font['head'].unitsPerEm,
            'advance': font['hmtx'][name][0],
            'tilde_glyph': name,
            'tilde_bounds': [glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax],
            'tilde_ink_width': glyph.xMax - glyph.xMin,
            'tilde_ink_height': glyph.yMax - glyph.yMin,
            'powerline_count': sum(cp in cmap for cp in POWERLINE),
        }


def layout_metrics(path, size):
    with TTFont(path) as font:
        scale = size / font['head'].unitsPerEm
        hhea = font['hhea']
        advance = font['hmtx'][font.getBestCmap()[32]][0]
        return (advance * scale, hhea.ascent * scale,
                (hhea.ascent - hhea.descent + hhea.lineGap) * scale)


def glyph_grid(image, path, top, left=60, cellw=128, cellh=90, size=40):
    draw = ImageDraw.Draw(image)
    advance, ascent, _ = layout_metrics(path, size)
    for i, cp in enumerate(POWERLINE):
        row, col = divmod(i, 10)
        x, y = left + col * cellw, top + row * cellh
        draw.rounded_rectangle((x, y, x + cellw - 8, y + cellh - 8), radius=6,
                               fill='#EAEFEA', outline='#DDE4DE', width=1)
        outline_text(image, path, (x + (cellw - 8 - advance) / 2, y + 8 + ascent),
                     chr(cp), size)
        code = f'{cp:04X}'
        text_width = draw.textlength(code, font=ui(13))
        label(draw, x + (cellw - 8 - text_width) / 2, y + cellh - 29, code, 13)


def status_line(image, path, x, top, width, size=30, rounded=False, sloped=False):
    """Paint backgrounds, then render separator glyphs from the final font."""
    advance, ascent, step = layout_metrics(path, size)
    height = math.ceil(step)
    baseline = top + ascent
    draw = ImageDraw.Draw(image)
    default = '#1B2B34'
    draw.rectangle((x, top, x + width, top + height - 1), fill=default)
    sep = 0xE0B4 if rounded else (0xE0B8 if sloped else 0xE0B0)
    sections = [
        (' ' + chr(0xE0A0) + ' main ', '#315C78', '#F2F6F6'),
        (' ~/project ', '#2B746C', '#F2F6F3'),
        (' ' + chr(0xE0A1) + ' 12 ' + chr(0xE0A3) + ' 8 ', '#A27842', '#FFF8E6'),
        (' ' + chr(0xE0A2) + ' RO ', default, '#B8D7D1'),
    ]
    cursor = float(x)
    for i, (text, bg, fg) in enumerate(sections):
        end = cursor + len(text) * advance
        draw.rectangle((math.floor(cursor), top, math.ceil(end) - 1, top + height - 1), fill=bg)
        outline_text(image, path, (cursor, baseline), text, size, fg)
        cursor = end
        if i < len(sections) - 1:
            end = cursor + advance
            draw.rectangle((math.floor(cursor), top, math.ceil(end) - 1, top + height - 1),
                           fill=sections[i + 1][1])
            outline_text(image, path, (cursor, baseline), chr(sep), size, bg)
            cursor = end
