#!/usr/bin/env python3
"""Render the restored upstream tilde and the final v0.4 font family.

This script reads final font binaries only. It never changes glyph geometry
or reuses images from previous revisions. Large comparisons are unhinted;
small comparisons use each actual font's native rasterization.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fontTools.ttLib import TTCollection
from PIL import Image, ImageDraw

from preview_helpers import (
    ACCENT, INK, MUTED, PAPER, RULE, POWERLINE, STYLES,
    actual_text, describe_font, digest, glyph_grid, label, outline_text,
    set_caption_fonts, status_line,
)


ROOT = Path(__file__).resolve().parents[1]
PREVIEW_SIZE = (1200, 700)
COMPARISON_SIZE = (1200, 960)
LARGE_SIZE = 480


def render_preview(root: Path, target: Path) -> None:
    image = Image.new('RGB', PREVIEW_SIZE, PAPER)
    draw = ImageDraw.Draw(image)
    left, right = 60, 660
    label(draw, 60, 30, 'Original tilde restored', 32, INK, True)
    label(draw, 60, 80, 'DejaVu Sans Mono / v0.4 / the original, smaller curve', 17)
    label(draw, left, 132, 'UPSTREAM / ORIGINAL', 15, MUTED, True)
    label(draw, right, 132, 'FINAL / v0.4', 15, ACCENT, True)
    draw.line((60, 166, 1140, 166), fill=RULE, width=1)
    draw.line((600, 182, 600, 446), fill=RULE, width=1)

    for style, filename, top, baseline in (
        ('REGULAR', 'DejaVuSansMono.ttf', 187, 400),
        ('BOLD', 'DejaVuSansMono-Bold.ttf', 319, 532),
    ):
        for column, folder in ((left, root / 'upstream'), (right, root / 'fonts')):
            label(draw, column, top, style, 13, MUTED, True)
            outline_text(image, folder / filename, (column + 105, baseline),
                         '~', LARGE_SIZE, INK)
    draw.line((60, 457, 1140, 457), fill=RULE, width=1)

    label(draw, 60, 477, 'NATIVE SMALL TEXT / SAME SIZE AND BASELINE IN BOTH COLUMNS', 13, ACCENT, True)
    sample = "~~  ~/src  flags = ~mask;"
    for index, (style, filename, size) in enumerate((
        ('R', 'DejaVuSansMono.ttf', 14),
        ('R', 'DejaVuSansMono.ttf', 16),
        ('B', 'DejaVuSansMono-Bold.ttf', 14),
        ('B', 'DejaVuSansMono-Bold.ttf', 16),
    )):
        baseline = 526 + index * 38
        for column, folder in ((left, root / 'upstream'), (right, root / 'fonts')):
            label(draw, column, baseline - 14, f'{style} {size} px', 12)
            actual_text(draw, folder / filename, (column + 83, baseline), sample, size)
    draw.line((60, 663, 1140, 663), fill=RULE, width=1)
    label(draw, 60, 677,
          'Large: 480 px, no hinting. Small: native font rendering. No image scaling or substitute shapes.', 12)
    image.save(target, optimize=True)


def render_comparison(root: Path, target: Path, afdko_version: str) -> None:
    image = Image.new('RGB', COMPARISON_SIZE, PAPER)
    draw = ImageDraw.Draw(image)
    regular = root / 'fonts' / 'DejaVuSansMono.ttf'
    label(draw, 60, 30, 'DEJAVU SANS MONO / v0.4', 14, ACCENT, True)
    label(draw, 60, 67, 'Current family and Powerline', 32, INK, True)
    label(draw, 60, 117,
          f'Original tilde restored / AFDKO {afdko_version} / four TTF styles + TTC', 17)
    draw.line((60, 153, 1140, 153), fill=RULE, width=1)

    label(draw, 60, 178, 'FINAL FONT FILES / FOUR STYLES', 14, ACCENT, True)
    sample = "out[i] = ~mask * 2 - step; path = '~/src'; __name__"
    for index, (style, filename) in enumerate(STYLES):
        baseline = 239 + index * 54
        label(draw, 60, baseline - 18, style, 15, MUTED, True)
        actual_text(draw, root / 'fonts' / filename, (230, baseline), sample, 22)
    draw.line((60, 430, 1140, 430), fill=RULE, width=1)

    label(draw, 60, 456, 'POWERLINE / CORE + COMMON EXTRAS', 14, ACCENT, True)
    label(draw, 60, 488, 'U+E0A0-U+E0A3 and U+E0B0-U+E0BF / 20 glyphs / actual final TTF', 14)
    glyph_grid(image, regular, 534, left=60, cellw=108, cellh=84, size=34)
    for index, (rounded, sloped, caption) in enumerate((
        (False, False, 'triangular'),
        (True, False, 'rounded'),
        (False, True, 'sloped'),
    )):
        top = 745 + index * 54
        label(draw, 60, top + 8, caption, 13)
        status_line(image, regular, 180, top, 960, size=24,
                    rounded=rounded, sloped=sloped)
    draw.line((60, 911, 1140, 911), fill=RULE, width=1)
    label(draw, 60, 928,
          'All samples use final v0.4 font files. Status-line colour blocks are backgrounds, not substitute glyphs.', 12)
    image.save(target, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--ui-font-dir', type=Path,
                        help='Optional directory containing DejaVuSans.ttf and DejaVuSans-Bold.ttf')
    args = parser.parse_args()
    root = args.root.resolve()
    set_caption_fonts(root, args.ui_font_dir)
    final, upstream = [], []
    for style, filename in STYLES:
        final_path = root / 'fonts' / filename
        original_path = root / 'upstream' / filename
        info = describe_font(final_path)
        original_info = describe_font(original_path)
        if 'revision 0.4' not in info['version'].lower():
            raise RuntimeError(f'Wait for final v0.4 fonts before rendering: {final_path}')
        if info['powerline_count'] != len(POWERLINE):
            raise RuntimeError(f'Final Powerline set is incomplete: {final_path}')
        final.append({'display_style': style, 'file': str(final_path.relative_to(root)), **info})
        upstream.append({'display_style': style, 'file': str(original_path.relative_to(root)), **original_info})

    conversion = json.loads((root / 'qa' / 'afdko-conversion.json').read_text(encoding='utf-8'))
    afdko_version = conversion['afdko_version']
    collection_path = root / 'fonts' / 'DejaVuSansMono.ttc'
    collection = TTCollection(collection_path)
    collection_info = {
        'file': str(collection_path.relative_to(root)),
        'sha256': digest(collection_path),
        'face_count': len(collection.fonts),
        'styles': [font['name'].getDebugName(2) for font in collection.fonts],
        'versions': [font['name'].getDebugName(5) for font in collection.fonts],
    }
    collection.close()
    if collection_info['face_count'] != 4 or not all(
        'revision 0.4' in version.lower() for version in collection_info['versions']
    ):
        raise RuntimeError('Wait for the final v0.4 TTC before rendering.')

    outputs = []
    for name, size, renderer in (
        ('DejaVuSansMono-Preview.png', PREVIEW_SIZE,
         lambda path: render_preview(root, path)),
        ('DejaVuSansMono-Comparison.png', COMPARISON_SIZE,
         lambda path: render_comparison(root, path, afdko_version)),
    ):
        path = root / name
        renderer(path)
        outputs.append({'file': name, 'dimensions': list(size),
                        'bytes': path.stat().st_size, 'sha256': digest(path)})
        print(f'Created {path} ({path.stat().st_size:,} bytes)')
    if any(digest(root / item['file']) != item['sha256'] for item in final):
        raise RuntimeError('A final TTF changed during rendering; regenerate the images.')
    if digest(collection_path) != collection_info['sha256']:
        raise RuntimeError('The TTC changed during rendering; regenerate the images.')

    report = {
        'revision': '0.4',
        'purpose': 'Show restoration of the upstream original tilde; no new stylization.',
        'comparison_baseline': 'upstream DejaVu Sans Mono 2.37',
        'afdko_version': afdko_version,
        'upstream_fonts': upstream,
        'final_fonts': final,
        'ttc': collection_info,
        'large_comparison': {
            'glyph': '~', 'styles': ['Regular', 'Bold'], 'size_px': LARGE_SIZE,
            'equal_size_and_baseline': True, 'equal_colour_and_pixel_phase': True,
            'load_flags': ['FT_LOAD_NO_HINTING', 'FT_LOAD_NO_AUTOHINT',
                           'FT_LOAD_NO_BITMAP', 'FT_LOAD_RENDER'],
            'image_rescaling': False, 'synthetic_glyph_shapes': False,
        },
        'small_samples': {
            'sizes_px': [14, 16], 'styles': ['Regular', 'Bold'],
            'renderer': 'Native Pillow/FreeType rasterization of each actual font',
            'image_rescaling': False,
        },
        'previous_images_reused': False,
        'outputs': outputs,
    }
    (root / 'qa' / 'preview.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )


if __name__ == '__main__':
    main()
