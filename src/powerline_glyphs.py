"""Add 20 single-cell Powerline glyphs from licensed upstream vector sources.

Sources are the selected glyph records from PowerlineExtraSymbols.sfd by
Ryan L McIntyre, including the original Powerline symbols by Kim Silkebaekken
and contributors. The two upstream MIT notices are bundled and embedded in
the output fonts. No complete Nerd Fonts icon set is implied.

The source data are stored in upstream/Powerline-Selected-Glyphs.json, with
their original SFD URL and SHA-256. Geometry is fitted to the target font's
cell. Separators are upright and identical in all styles, cover the hhea line
box, and use the existing ASCII advance. Existing cmap entries are untouched.
"""
from __future__ import annotations

import json
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen


ROOT=Path(__file__).resolve().parents[1]
UTILITY_CODEPOINTS=tuple(range(0xE0A0,0xE0A4))
SEPARATOR_CODEPOINTS=tuple(range(0xE0B0,0xE0C0))
POWERLINE_CODEPOINTS=UTILITY_CODEPOINTS+SEPARATOR_CODEPOINTS

NAMES={
    0xE0A0:'branch',
    0xE0A1:'line number (LN)',
    0xE0A2:'read-only padlock',
    0xE0A3:'column number (CN)',
    0xE0B0:'right-pointing filled divider',
    0xE0B1:'right-pointing thin divider',
    0xE0B2:'left-pointing filled divider',
    0xE0B3:'left-pointing thin divider',
    0xE0B4:'right half-circle filled divider',
    0xE0B5:'right half-circle thin divider',
    0xE0B6:'left half-circle filled divider',
    0xE0B7:'left half-circle thin divider',
    0xE0B8:'lower-left filled triangle',
    0xE0B9:'backslash divider',
    0xE0BA:'lower-right filled triangle',
    0xE0BB:'forward-slash divider',
    0xE0BC:'upper-left filled triangle',
    0xE0BD:'forward-slash divider alternate',
    0xE0BE:'upper-right filled triangle',
    0xE0BF:'backslash divider alternate',
}


def _draw(commands,pen):
    opened=False
    for record in commands:
        kind=record[0]
        values=record[1:]
        if kind=='m':
            if opened:pen.closePath()
            pen.moveTo(tuple(values))
            opened=True
        elif kind=='l':pen.lineTo(tuple(values))
        elif kind=='c':
            pen.curveTo(tuple(values[:2]),tuple(values[2:4]),tuple(values[4:6]))
        else:raise ValueError(f'Unsupported source path command {kind!r}')
    if opened:pen.closePath()


def _bounds(commands):
    pen=BoundsPen(None)
    _draw(commands,pen)
    if pen.bounds is None:raise ValueError('Empty source Powerline glyph')
    return pen.bounds


def append_notice(font,name_id,addition):
    table=font['name']
    existing=[n for n in table.names if n.nameID==name_id]
    if existing:
        for row in existing:
            original=row.toUnicode()
            if addition not in original:
                table.setName(original.rstrip()+'\n\n'+addition,name_id,
                    row.platformID,row.platEncID,row.langID)
    else:
        table.setName(addition,name_id,3,1,0x409)
        table.setName(addition,name_id,1,0,0)


def _add_licenses(font):
    original=(ROOT/'upstream'/'LICENSE-Powerline.txt').read_text(encoding='utf-8').strip()
    extra=(ROOT/'upstream'/'LICENSE-Powerline-Extra.txt').read_text(encoding='utf-8').strip()
    copyright_notice=(
        'Powerline glyph additions: Copyright 2013 Kim Silkebaekken and other contributors; '
        'Copyright (c) 2016 Ryan L McIntyre. Licensed under the MIT License. '
        'Source: https://github.com/ryanoasis/powerline-extra-symbols'
    )
    license_notice=(
        'ADDITIONAL POWERLINE GLYPH LICENSES\n'
        'The base DejaVu font retains the license above. Added Powerline glyphs '
        '(U+E0A0-U+E0A3 and U+E0B0-U+E0BF) are fitted derivatives of the following '
        'MIT-licensed sources.\n\n'
        'Original Powerline symbols:\n'+original+'\n\n'
        'Powerline Extra Symbols:\n'+extra
    )
    append_notice(font,0,copyright_notice)
    append_notice(font,13,license_notice)


def add_powerline(font,bold=False):
    """Append selected glyphs and return their exact geometry/provenance records.

    ``bold`` is accepted for the build API. Powerline is a one-weight icon set;
    both utility icons and separators deliberately keep the upstream forms
    consistent in every text style, and are never synthetically italicized.
    Call this after the font's final hhea line-height adjustment.
    """
    source=json.loads((ROOT/'upstream/Powerline-Selected-Glyphs.json').read_text(encoding='utf-8'))
    cmap=font.getBestCmap()
    advance=font['hmtx'][cmap[0x20]][0]
    top=font['hhea'].ascent
    bottom=font['hhea'].descent
    height=top-bottom
    center_y=(top+bottom)/2
    order=list(font.getGlyphOrder())
    added=[]
    for cp in POWERLINE_CODEPOINTS:
        if cp in cmap:raise ValueError(f'U+{cp:04X} is already mapped; refusing to replace it')
        item=source['glyphs'][f'U+{cp:04X}']
        xmin,ymin,xmax,ymax=_bounds(item['commands'])
        if cp in SEPARATOR_CODEPOINTS:
            # Match the full actual line box, including the user's extra space.
            sx=advance/(xmax-xmin)
            sy=height/(ymax-ymin)
            dx=-xmin*sx
            dy=bottom-ymin*sy
            fit='full line box'
        else:
            # Utility icons remain inside the line, with room around the text.
            sx=sy=min(1.0,advance*.84/(xmax-xmin),height*.82/(ymax-ymin))
            dx=advance/2-(xmin+xmax)/2*sx
            dy=center_y-(ymin+ymax)/2*sy
            fit='uniform scale inside cell'
        target_name=f'uni{cp:04X}'
        if target_name in order:raise ValueError(f'Unencoded glyph name collision: {target_name}')
        pen=TTGlyphPen(None)
        converter=Cu2QuPen(pen,max_err=.25,reverse_direction=False)
        transformed=TransformPen(converter,(sx,0,0,sy,dx,dy))
        _draw(item['commands'],transformed)
        glyph=pen.glyph()
        font['glyf'][target_name]=glyph
        glyph.recalcBounds(font['glyf'])
        font['hmtx'][target_name]=(advance,glyph.xMin)
        order.append(target_name)
        for table in font['cmap'].tables:
            if table.isUnicode() and table.format!=14:
                table.cmap[cp]=target_name
        added.append({
            'codepoint':f'U+{cp:04X}','glyph':target_name,'meaning':NAMES[cp],
            'kind':'separator' if cp in SEPARATOR_CODEPOINTS else 'utility',
            'advance':advance,'bbox':[glyph.xMin,glyph.yMin,glyph.xMax,glyph.yMax],
            'source_bbox':[xmin,ymin,xmax,ymax],
            'transform':[sx,0,0,sy,dx,dy],'fit':fit,
            'source_url':source['source'],'source_sha256':source['source_sha256'],
            'license':'MIT; see upstream/LICENSE-Powerline.txt and upstream/LICENSE-Powerline-Extra.txt',
        })
    font.setGlyphOrder(order)
    # Add BMP Private Use Area to the Unicode coverage flags without altering
    # any original bit or character mapping. OS/2 bit 60 is PUA plane 0.
    font['OS/2'].ulUnicodeRange2 |= 1 << (60-32)
    _add_licenses(font)
    return added
