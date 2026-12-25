#!/usr/bin/env python3
"""Independently validate the narrowly modified DejaVu Sans Mono family.

Only the selected code glyphs, arrows, shortcut symbols and seven prompt frame
characters may change their outlines. Composite users of those outlines retain
their old effective shapes by referencing unencoded preserved copies. Twenty
documented Powerline codepoints may be added. Line metrics intentionally grow
by approximately eight percent relative to the unmodified upstream fonts.
U+007E must match the extracted Monotional points, without donor hinting.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import sys

import freetype
from fontTools.ttLib import TTFont, TTCollection
from PIL import Image, ImageDraw, ImageFont
from font_revision import VERSION_NAME


ROOT = Path(__file__).resolve().parents[1]
ARROWS = '←↑→↓↔↕↖↗↘↙⇐⇑⇒⇓⇔⇕⇖⇗⇘⇙'
SHORTCUTS = '⌘⌥⌃⇧'
OPERATORS = '%`|≤≥±∓⋅∙'
TARGET_CHARACTERS = '_-*[]~Ww' + ARROWS + SHORTCUTS + OPERATORS
FRAME_CHARACTERS = '╭╮╰╯│├┤'
FAMILY = 'DejaVu Sans Mono'
POWERLINE_UTILITIES = tuple(range(0xE0A0, 0xE0A4))
POWERLINE_SEPARATORS = tuple(range(0xE0B0, 0xE0C0))
POWERLINE_CODEPOINTS = POWERLINE_UTILITIES + POWERLINE_SEPARATORS
STYLES = (
    ('Regular', 'DejaVuSansMono.ttf', {'Regular', 'Book'}, 400, False, False),
    ('Oblique', 'DejaVuSansMono-Oblique.ttf', {'Oblique', 'Italic'}, 400, False, True),
    ('Bold', 'DejaVuSansMono-Bold.ttf', {'Bold'}, 700, True, False),
    ('BoldOblique', 'DejaVuSansMono-BoldOblique.ttf', {'Bold Oblique', 'Bold Italic'}, 700, True, True),
)


def name(font, name_id):
    for platform in (3, 0, 1):
        for row in font['name'].names:
            if row.nameID == name_id and row.platformID == platform:
                return row.toUnicode()
    return None


def preserved_name_records(font):
    """Identity entries remain exact; legal notices may gain an attribution."""
    return sorted((row.nameID, row.platformID, row.platEncID, row.langID,
                   row.toUnicode()) for row in font['name'].names
                  if row.nameID not in {0, 5, 10, 13})


def programs(font, glyph_name):
    glyph = font['glyf'][glyph_name]
    return bytes(glyph.program.getBytecode()) if hasattr(glyph, 'program') else b''


def outline(font, glyph_name):
    glyph = font['glyf'][glyph_name]
    coordinates, ends, flags = glyph.getCoordinates(font['glyf'])
    return (tuple(map(tuple, coordinates)), tuple(ends), tuple(flags))


def bounds(font, glyph_name):
    glyph = font['glyf'][glyph_name]
    if not glyph.numberOfContours:
        return None
    return [glyph.xMin, glyph.yMin, glyph.xMax, glyph.yMax]


def cmap_signature(font):
    signature = []
    for table in font['cmap'].tables:
        signature.append((table.platformID, table.platEncID, table.language,
                          table.format, sorted(table.cmap.items())))
    return signature


def check_cmap_extensions(original, changed, check):
    """Preserve every old mapping; add exactly the approved Powerline block."""
    before, after = original.getBestCmap(), changed.getBestCmap()
    allowed = set(POWERLINE_CODEPOINTS)
    check(all(after.get(cp) == glyph for cp, glyph in before.items()),
          'An existing best-cmap mapping was removed or changed.')
    additions = set(after) - set(before)
    check(additions == allowed,
          f'Unexpected added Unicode codepoints: {[f"U+{cp:04X}" for cp in sorted(additions)]}')
    old_tables = {(t.platformID,t.platEncID,t.language,t.format):t for t in original['cmap'].tables}
    new_tables = {(t.platformID,t.platEncID,t.language,t.format):t for t in changed['cmap'].tables}
    check(set(old_tables) == set(new_tables), 'The cmap subtable identities changed.')
    for key, old in old_tables.items():
        new = new_tables.get(key)
        if new is None:
            continue
        check(all(new.cmap.get(cp) == glyph for cp,glyph in old.cmap.items()),
              f'An existing cmap mapping changed in subtable {key}.')
        extras = set(new.cmap) - set(old.cmap)
        expected = allowed if old.isUnicode() else set()
        check(extras == expected, f'Unexpected added cmap entries in subtable {key}: {sorted(extras)}')
    return additions


def horizontal_bar_center(face, char, outer_arms=False):
    """Ink centroid in baseline coordinates; exclude the plus vertical stem."""
    face.load_char(char, freetype.FT_LOAD_RENDER)
    glyph = face.glyph
    bitmap = glyph.bitmap
    width, rows, pitch = bitmap.width, bitmap.rows, abs(bitmap.pitch)
    if not width or not rows:
        return None
    pixels = bytes(bitmap.buffer)
    edge = max(1, int(width * .28))
    selected = list(range(edge)) + list(range(width-edge,width)) if outer_arms else list(range(width))
    total = weighted = 0.0
    for y in range(rows):
        ink = sum(pixels[y*pitch+x] for x in selected)
        total += ink
        weighted += ink * (glyph.bitmap_top-y-.5)
    return weighted / total if total else None


def line_metrics(font):
    hhea, os2 = font['hhea'], font['OS/2']
    return {
        'hhea': [hhea.ascent, hhea.descent, hhea.lineGap],
        'typo': [os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap],
        'win': [os2.usWinAscent, os2.usWinDescent],
    }


def underline_metrics(font):
    post = font['post']
    return (post.underlinePosition, post.underlineThickness)


def check_code_glyphs(font, check):
    """Check design constraints independently of the generator."""
    bold = font['OS/2'].usWeightClass == 700
    italic = font['post'].italicAngle != 0
    cmap = font.getBestCmap()

    def glyph(ch):
        return font['glyf'][cmap[ord(ch)]]

    for ch in 'Ww':
        g = glyph(ch)
        top = [x for x, y in g.coordinates if y == g.yMax]
        check(1233 - (max(top)-min(top)) >= 104, f'Insufficient gap between consecutive {ch} letters.')
    if italic:
        for ch in 'yjp':
            check(glyph(ch).xMin >= 96, f'Too little clearance in _{ch}.')
        g = glyph('\\')
        run = sum(x if y == g.yMin else -x for x, y in g.coordinates) / 2
        angle = math.degrees(math.atan2(run, g.yMax-g.yMin))
        check(abs(angle-18) < .1, 'Oblique backslash angle is off target.')
    g = glyph('-')
    check(g.yMax-g.yMin == (240 if bold else 164), 'Unexpected hyphen thickness.')
    check(abs(g.xMin+g.xMax-1233) <= 1, 'Hyphen must be centred in the cell.')
    run = sum(x if y == g.yMax else -x for x, y in g.coordinates) / 2
    angle = math.degrees(math.atan2(run, g.yMax-g.yMin))
    check(abs(angle+font['post'].italicAngle) < .25, 'Hyphen ends must follow the font slant.')
    for ch in '/\\':
        g = glyph(ch)
        check(abs(g.xMin+g.xMax-1233) <= 2, f'Off-centre slash {ch}.')
    g = glyph('`')
    check(abs(g.xMin+g.xMax-1233) <= 1 and g.yMax == glyph('H').yMax,
          'Backtick must be centred at cap height.')
    check(glyph('|').yMin == glyph('{').yMin and glyph('|').yMax == 1565,
          'ASCII pipe should end at the brace bottom.')
    g = glyph('%')
    margin = 108 if italic else 64
    check(g.numberOfContours == 5 and g.xMin >= margin and 1233-g.xMax >= margin,
          'Insufficient clearance around the percent rings.')
    for ch in '≤≥±∓⋅∙':
        g = glyph(ch)
        check(abs((g.yMin+g.yMax)/2-(643 if bold else 642)) <= 1,
              f'Operator {ch} is off the math axis.')
        if ch in '≤≥±∓':
            check(g.numberOfContours == 2, f'Unexpected contour count for {ch}.')
            if g.numberOfContours == 2:
                split = g.endPtsOfContours[0]+1
                lower, upper = sorted((g.coordinates[:split], g.coordinates[split:]),
                                      key=lambda pts: min(y for x,y in pts))
                gap = min(y for x,y in upper) - max(y for x,y in lower)
                check(gap >= 132, f'Insufficient internal clearance for {ch}.')
                if italic and ch != '∓':
                    foot = max(x for x,y in lower if y == g.yMin)
                    check(foot <= (1012 if bold else 1064), f'Too little space in {ch}X.')
    for ch in ARROWS + SHORTCUTS + OPERATORS:
        g = glyph(ch)
        check(0 <= g.xMin < g.xMax <= 1233, f'{ch} exceeds a single cell.')
        check(font['hmtx'][cmap[ord(ch)]][0] == 1233, f'Wrong symbol advance for {ch}.')
    plus = glyph('+')
    for ch in '→←⇒⇐↑↓⇑⇓':
        g = glyph(ch)
        span = g.yMax-g.yMin if ch in '→←⇒⇐' else g.xMax-g.xMin
        check(0 <= span-(plus.yMax-plus.yMin) <= 40, f'Arrowhead span out of scale with + for {ch}.')
    for ch in '→←⇒⇐↔⇔':
        g = glyph(ch)
        check((g.yMin+g.yMax)/2 == (643 if bold else 642), f'Misaligned arrow axis for {ch}.')
        if ch in '↔⇔':
            check(g.yMax-g.yMin == (816 if bold else 800), f'Unexpected arrowhead span for {ch}.')
            # Exclude the shaft and check the two facing wing ends.
            cx, cy = (g.xMin+g.xMax)/2, (g.yMin+g.yMax)/2
            wings = [abs(x-cx) for x,y in g.coordinates if abs(y-cy) > 220]
            check(len(wings) == 8 and min(wings) >= 68, f'Crowded arrowheads in {ch}.')
    g = glyph('⇒')
    rails = sorted(y for x,y in g.coordinates if x == g.xMin)
    check(len(rails) == 4 and rails[2]-rails[1] >= 168, 'Insufficient space between arrow rails.')
    for ch in '⌘⌥⇧':
        g = glyph(ch)
        check(abs((g.yMin+g.yMax)/2-746) <= 1, f'Misaligned shortcut key {ch}.')
    g = glyph('⌘')
    half = 92 if bold else 108
    centre = {(616+dx, 746+dy) for dx in (-half,half) for dy in (-half,half)}
    starts = [0] + [end+1 for end in g.endPtsOfContours[:-1]]
    check(g.numberOfContours == 6 and any(set(g.coordinates[start:end+1]) == centre
          for start, end in zip(starts, g.endPtsOfContours)), 'Command needs four loops and an open centre.')
    check(glyph('⇧').numberOfContours == 2 and glyph('⇧').xMax-glyph('⇧').xMin >= 1120,
          'Shift must have a wide hollow arrow.')
    check(glyph('⌃').yMin >= 800 and glyph('⌃').yMax == 1528, 'Control must stay elevated.')


def total_height(metrics):
    a, d, gap = metrics['hhea']
    return a - d + gap


def checksum_ok(path):
    data = path.read_bytes()
    data += b'\0' * (-len(data) % 4)
    return sum(struct.unpack('>' + 'I' * (len(data) // 4), data)) & 0xFFFFFFFF == 0xB1B0AFBA


def render_line(path, text, size):
    face = ImageFont.truetype(str(path), size)
    width = max(8, math.ceil(face.getlength(text)) + size * 2)
    canvas = Image.new('L', (width, size * 4), 0)
    draw = ImageDraw.Draw(canvas)
    draw.text((size, size * 2), text, font=face, fill=255, anchor='ls')
    return canvas, face.getlength(text)


def check_hinting(face, font, check):
    """Exercise the native TT interpreter, including grid fitting and both cutoffs."""
    cmap = font.getBestCmap()
    flags = freetype.FT_LOAD_PEDANTIC | freetype.FT_LOAD_NO_AUTOHINT
    sizes = range(7, 51)
    order = font.getGlyphOrder()
    lengths = [len(programs(font,n)) for n in order]
    check(font['maxp'].maxSizeOfInstructions >= max(lengths), 'maxp understates instruction length.')
    for ch in ''.join(map(chr,range(33,127))) + ARROWS + SHORTCUTS + '≤≥±∓⋅':
        check(bool(programs(font,cmap[ord(ch)])), f'Missing local hints on {ch!r}.')

    def levels(ch):
        face.load_char(ch, flags)
        return sorted({y for x,y in face.glyph.outline.points})

    touched = set()
    printable = set(map(chr,range(33,127)))
    attempted = 0
    for size in sizes:
        face.set_pixel_sizes(0, size)
        for gid, name in enumerate(order):
            attempted += 1
            try:
                face.load_glyph(gid, flags)
            except freetype.FT_Exception as exc:
                check(False, f'Invalid hints for {name} at {size}px: {exc}')
                return {'tested_glyph_sizes': attempted}
        if size < 8 or size > 40:
            for ch in 'Hae8_+↔':
                face.load_char(ch, flags)
                fitted = face.glyph.outline.points
                face.load_char(ch, freetype.FT_LOAD_NO_HINTING)
                check(fitted == face.glyph.outline.points, f'Grid fitting outside the intended range at {size}px.')
            continue
        for ch in sorted(printable):
            face.load_char(ch, freetype.FT_LOAD_NO_HINTING)
            raw = face.glyph.outline.points
            face.load_char(ch, flags)
            fitted = face.glyph.outline.points
            check([x for x,y in raw] == [x for x,y in fitted],
                  f'Horizontal spacing changed in {ch} at {size}px.')
            if raw != fitted:
                touched.add(ch)
        plus = levels('+')
        axis = plus[1]+plus[2]  # twice the centre, in F26.6
        for ch in '-−=':
            bars = levels(ch)
            check(len(bars) == (4 if ch == '=' else 2) and not any(y%64 for y in bars)
                  and bars[0]+bars[-1] == axis, f'Off-grid or misaligned {ch} at {size}px.')
        for ch in '←→↔⇐⇒⇔':
            check(axis//2 in levels(ch), f'Arrow {ch} misses the plus axis at {size}px.')
        for ch in '≤≥±∓':
            face.load_char(ch, flags)
            outline = face.glyph.outline
            split = outline.contours[0]+1
            ys = [y for x,y in outline.points]
            low,high = sorted((ys[:split],ys[split:]),key=min)
            check(min(high)-max(low) >= 64, f'Closed counter in {ch} at {size}px.')
        for letter,peer in (('W','H'),('w','x')):
            check(max(levels(letter)) == max(levels(peer)), f'Inconsistent {letter} height at {size}px.')
        for ch,peer in (('O','H'),('o','x'),('0','H')):
            overshoot = max(levels(ch))-max(levels(peer))
            check(0 <= overshoot <= 40, f'Unexpected overshoot in {ch} at {size}px.')
        for ch in 'ij':
            face.load_char(ch,flags)
            glyph = face.glyph.outline
            split = glyph.contours[0]+1
            ys = [y for x,y in glyph.points]
            low,high = sorted((ys[:split],ys[split:]),key=min)
            check(min(high)-max(low)>=64, f'Dot touching {ch} at {size}px.')
        check(min(levels('%')) == 0, f'Percent sign has drifted off the baseline at {size}px.')
    check(touched == printable, f'No grid adjustment detected for {sorted(printable - touched)}.')
    return {'tested_glyph_sizes':attempted,'ppem':[sizes.start,sizes.stop-1],
            'active_printable_ascii':len(touched),
            'glyphs_with_programs':sum(bool(size) for size in lengths),
            'max_instruction_bytes':max(lengths)}


def check_collection(font_dir, errors):
    """Require identical TrueType data and face order in the collection."""
    path = font_dir/'DejaVuSansMono.ttc'
    if not path.is_file():
        errors.append(f'Missing collection {path.name}.')
        return
    with TTCollection(path) as collection:
        if len(collection.fonts) != len(STYLES):
            errors.append('Unexpected number of faces in collection.')
            return
        for embedded, (_, filename, *_) in zip(collection.fonts, STYLES):
            with TTFont(font_dir/filename) as ttf:
                if set(ttf.reader.keys()) != set(embedded.reader.keys()):
                    errors.append(f'Table directory mismatch for {filename}.')
                    continue
                for tag in ttf.reader.keys():
                    a,b = ttf.reader[tag],embedded.reader[tag]
                    if tag == 'head':
                        # checkSumAdjustment depends on the outer container.
                        a,b = a[:8]+a[12:],b[:8]+b[12:]
                    if a != b:
                        errors.append(f'{filename} and collection differ in {tag!r}.')


def validate_style(root, source_root, row, font_dir):
    suffix, source_name, accepted_styles, expected_weight, bold, italic = row
    target = font_dir / source_name
    source = source_root / source_name
    errors, warnings = [], []
    if not target.exists():
        return {'style_file': suffix, 'file': str(target), 'errors': ['File is missing.']}
    original = TTFont(source, checkChecksums=2, lazy=False)
    changed = TTFont(target, checkChecksums=2, lazy=False)
    ocmap, ncmap = original.getBestCmap(), changed.getBestCmap()
    target_chars = TARGET_CHARACTERS + ('ypj\\' if italic else '')
    if not bold or italic:
        target_chars += '/'
    if not bold and not italic:
        target_chars += '\\'
    targets = {ocmap[ord(c)] for c in target_chars + FRAME_CHARACTERS}
    original_order = original.getGlyphOrder()
    changed_order = changed.getGlyphOrder()
    original_names = set(original_order)
    changed_names = set(changed_order)
    added = [g for g in changed_order if g not in original_names]

    def check(ok, message):
        if not ok:
            errors.append(message)

    added_codepoints = check_cmap_extensions(original, changed, check)
    check(original_names.issubset(changed_names), 'Original glyph names were removed.')
    check(changed_order[:len(original_order)] == original_order, 'Original glyph IDs/order changed.')
    encoded_new = {ncmap[cp] for cp in added_codepoints}
    check(set(added) & set(ncmap.values()) == encoded_new,
          'A new glyph is encoded outside the approved Powerline codepoints.')
    check(len(encoded_new) == len(POWERLINE_CODEPOINTS),
          'Powerline codepoints do not each have a distinct glyph.')
    check(original['head'].unitsPerEm == changed['head'].unitsPerEm, 'Units per em changed.')

    changed_outlines, changed_programs, changed_advances, changed_lsb = [], [], [], []
    remapped_components = []
    dependencies = []
    for glyph_name in original_order:
        if glyph_name not in changed_names:
            continue
        og, ng = original['glyf'][glyph_name], changed['glyf'][glyph_name]
        if outline(original, glyph_name) != outline(changed, glyph_name):
            changed_outlines.append(glyph_name)
        if programs(original, glyph_name) != programs(changed, glyph_name):
            changed_programs.append(glyph_name)
        if original['hmtx'][glyph_name][0] != changed['hmtx'][glyph_name][0]:
            changed_advances.append(glyph_name)
        if original['hmtx'][glyph_name][1] != changed['hmtx'][glyph_name][1]:
            changed_lsb.append(glyph_name)
        if og.isComposite():
            old_components = [c.getComponentInfo() for c in og.components]
            new_components = [c.getComponentInfo() for c in ng.components] if ng.isComposite() else None
            if old_components != new_components:
                remapped_components.append(glyph_name)
            direct_targets = [c.glyphName for c in og.components if c.glyphName in targets]
            if direct_targets:
                dependent = {
                    'glyph': glyph_name,
                    'codepoints': [f'U+{cp:04X}' for cp, name_ in ocmap.items() if name_ == glyph_name],
                    'original_target_components': direct_targets,
                    'outline_preserved': outline(original, glyph_name) == outline(changed, glyph_name),
                }
                dependencies.append(dependent)

    check(set(changed_outlines) == targets,
          f'Unexpected set of changed outlines: {changed_outlines}')
    source_code = {programs(original,n) for n in original_order} - {b''}
    reused = [n for n in changed_order if programs(changed,n) in source_code]
    check(not reused, f'Found original TrueType bytecode in {reused[:10]}')
    check(not any(programs(changed,n) for n in changed_order if changed['glyf'][n].isComposite()),
          'A composite has independent instructions instead of using its components.')
    check(not any(programs(changed,ncmap[cp]) for cp in POWERLINE_CODEPOINTS),
          'Powerline cells should use the original unrounded geometry.')
    check(not changed_advances, f'Advance widths changed: {changed_advances}')
    check(not (set(changed_lsb) - targets),
          f'Sidebearings changed outside target glyphs: {sorted(set(changed_lsb) - targets)}')
    for dependency in dependencies:
        check(dependency['outline_preserved'],
              f'Dependent glyph changed: {dependency["glyph"]}')

    global_tables = {}
    for tag in ('fpgm', 'prep', 'cvt ', 'gasp', 'GDEF', 'GPOS', 'GSUB'):
        before = original.getTableData(tag) if tag in original else None
        after = changed.getTableData(tag) if tag in changed else None
        same = before == after
        global_tables[tag] = {'preserved': same, 'sha256': hashlib.sha256(after).hexdigest() if after is not None else None}
        if tag in ('GDEF','GPOS','GSUB'):
            check(same, f'Original layout table {tag!r} changed.')
        else:
            check(after and not same, f'Expected a new {tag!r} table.')

    old_metrics, new_metrics = line_metrics(original), line_metrics(changed)
    increase = total_height(new_metrics) / total_height(old_metrics) - 1
    check(0.075 <= increase <= 0.085,
          f'Default hhea line-height increase is not approximately 8%: {increase:.4%}')
    check(new_metrics['hhea'][0] > 0 and new_metrics['hhea'][1] < 0, 'Invalid hhea ascent/descent.')
    check(new_metrics['typo'][0] > 0 and new_metrics['typo'][1] < 0, 'Invalid typo ascent/descent.')
    for char in FRAME_CHARACTERS:
        gn = ncmap[ord(char)]
        old_points, ends, flags = outline(original, gn)
        top, bottom, _ = new_metrics['hhea']
        expected = []
        for x, y in old_points:
            if y == -512 and char in '╭╮│├┤':
                y = bottom - 96
            elif y == 1921 and char in '╰╯│├┤':
                y = top + 96
            expected.append((x, y))
        check(outline(changed, gn) == (tuple(expected), ends, flags),
              f'Unexpected prompt frame geometry: {char}')

    family, style = name(changed, 1), name(changed, 2)
    check(family == FAMILY, f'Unexpected family: {family!r}')
    check(style in accepted_styles, f'Unexpected style: {style!r}')
    check(name(changed, 5) == VERSION_NAME, 'Unexpected font version.')
    names_preserved = preserved_name_records(original) == preserved_name_records(changed)
    check(names_preserved, 'Original font name records changed outside revision fields and appended legal notices.')
    name_identity_ids = (1, 2, 3, 4, 6, 16, 17, 18)
    for name_id in name_identity_ids:
        check(name(original, name_id) == name(changed, name_id),
              f'Original identity nameID {name_id} changed.')
    if name(changed, 16) is not None:
        check(name(changed, 16) == FAMILY, 'Typographic family differs.')
    check(changed['OS/2'].usWeightClass == expected_weight, 'Unexpected weight class.')
    fs, ms = changed['OS/2'].fsSelection, changed['head'].macStyle
    check(bool(fs & 1) == italic and bool(fs & 32) == bold, 'OS/2 style flags differ from style.')
    check(bool(ms & 2) == italic and bool(ms & 1) == bold, 'head style flags differ from style.')
    check(changed['post'].italicAngle == original['post'].italicAngle, 'Original slant angle changed.')
    check(changed['post'].isFixedPitch == original['post'].isFixedPitch == 1, 'Fixed pitch flag is missing.')
    position, thickness = underline_metrics(changed)
    check((position, thickness) == (-256, 64), 'Unexpected text underline position or thickness.')
    for ch in 'gpy':
        check(changed['glyf'][ncmap[ord(ch)]].yMin < position - thickness < position < 0,
              f'Text underline no longer crosses the descender zone of {ch!r}.')
    check(bounds(changed, ncmap[ord('_')]) == [0, -483, 1233, -243 if bold else -299],
          'The U+005F underscore bounds changed.')
    check_code_glyphs(changed, check)
    # The v0.7 asterisk was enlarged about its original centre. No translation.
    star = ocmap[ord('*')]
    x0, y0, x1, y1 = bounds(original, star)
    cx, cy = (x0+x1)/2, (y0+y1)/2
    points, ends, flags = outline(original, star)
    expected = tuple((math.floor(cx+(x-cx)*1.15+.5), math.floor(cy+(y-cy)*1.15+.5))
                     for x, y in points)
    check(outline(changed, star) == (expected, ends, flags), 'The v0.7 asterisk changed.')
    check(checksum_ok(target), 'Whole-font checksum is invalid.')
    for license_id in (0, 13):
        old_notice,new_notice=name(original,license_id),name(changed,license_id)
        # Concatenating the added MIT notices may normalize trailing whitespace;
        # every character of the original notice's meaningful text must remain.
        check(bool(new_notice) and new_notice.startswith((old_notice or '').rstrip()),
              f'Original license/copyright prefix in nameID {license_id} was removed or edited.')
    for license_id in (7, 14):
        check(name(original, license_id) == name(changed, license_id), f'Original license/copyright nameID {license_id} changed.')
    check((root/'OFL.txt').read_text(encoding='utf-8').strip() in (name(changed, 13) or ''),
          'The combined font is missing the OFL notice.')

    # Exercise the new global and local programs under FreeType.
    face = freetype.Face(str(target))
    original_face = freetype.Face(str(source))
    render_sizes = (12, 14, 16, 18, 20)
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789'
    unchanged = ''.join(ch for ch in alphabet if ch not in target_chars)
    samples = [target_chars, '__name__ a-b a*b items[0] [[x]]', alphabet, unchanged]
    rendering = []
    underscore_rasterization = []
    operator_alignment = []
    for size in render_sizes:
        face.set_pixel_sizes(0, size)
        for ch in target_chars:
            face.load_char(ch, freetype.FT_LOAD_RENDER)
            check(face.glyph.bitmap.width > 0 and face.glyph.bitmap.rows > 0,
                  f'Empty rasterization for {ch!r} at {size}px.')
        for sample in samples:
            old_img, old_advance = render_line(source, sample, size)
            new_img, new_advance = render_line(target, sample, size)
            check(abs(old_advance - new_advance) < 0.001, f'Runtime text width changed at {size}px.')
            item = {'size': size, 'sample': sample, 'advance_preserved': abs(old_advance-new_advance) < 0.001,
                    'pixel_identical': old_img.tobytes() == new_img.tobytes()}
            # Pixel coverage should change with new hints. Advances and
            # underlying outlines are checked separately for every glyph.
            check(new_img.getbbox() is not None, f'No rasterized text at {size}px.')
            rendering.append(item)
        underscore_sample = {'size_px': size}
        for label, current_face in [('original', original_face), ('custom', face)]:
            current_face.set_pixel_sizes(0, size)
            current_face.load_char('_', freetype.FT_LOAD_RENDER)
            bitmap = current_face.glyph.bitmap
            underscore_sample[label] = {
                'ink_coverage_sum': sum(bitmap.buffer),
                'bitmap_width': bitmap.width, 'bitmap_rows': bitmap.rows,
                'bitmap_top': current_face.glyph.bitmap_top,
            }
        old_ink = underscore_sample['original']['ink_coverage_sum']
        new_ink = underscore_sample['custom']['ink_coverage_sum']
        underscore_sample['ink_change_percent'] = 100 * (new_ink / old_ink - 1) if old_ink else None
        if old_ink and new_ink < old_ink * .95:
            warnings.append(f'At {size}px, native hinting makes the original underscore darker despite the custom outline being thicker; custom ink coverage is {(new_ink/old_ink-1)*100:.1f}% different.')
        underscore_rasterization.append(underscore_sample)
        hyphen_center = horizontal_bar_center(face, '-')
        plus_center = horizontal_bar_center(face, '+', outer_arms=True)
        center_error = abs(hyphen_center-plus_center) if None not in (hyphen_center,plus_center) else None
        check(center_error is not None and center_error <= .51,
              f'At {size}px, hyphen and plus horizontal-bar centres differ by {center_error} px.')
        operator_alignment.append({'size_px':size,'hyphen_ink_center_y':hyphen_center,
            'plus_horizontal_arm_ink_center_y':plus_center,'absolute_error_px':center_error})
        for cp in POWERLINE_CODEPOINTS:
            if cp not in ncmap:
                continue
            face.load_char(chr(cp), freetype.FT_LOAD_RENDER)
            check(face.glyph.bitmap.width > 0 and face.glyph.bitmap.rows > 0,
                  f'Powerline U+{cp:04X} is empty at {size}px.')

    character_results = {}
    for ch in target_chars:
        glyph_name = ocmap[ord(ch)]
        b0, b1 = bounds(original, glyph_name), bounds(changed, glyph_name)
        check(b1 is not None, f'Target {ch!r} has no outline.')
        if b1:
            check(changed['hmtx'][glyph_name][1] == b1[0], f'Target {ch!r} sidebearing differs from xMin.')
            check(b1[1] >= new_metrics['hhea'][1] and b1[3] <= new_metrics['hhea'][0],
                  f'Target {ch!r} exceeds hhea vertical bounds.')
        character_results[ch] = {
            'codepoint': f'U+{ord(ch):04X}', 'glyph': glyph_name,
            'old_bbox': b0, 'new_bbox': b1,
            'old_advance': original['hmtx'][glyph_name][0], 'new_advance': changed['hmtx'][glyph_name][0],
            'old_instruction_bytes': len(programs(original,glyph_name)), 'new_instruction_bytes': len(programs(changed,glyph_name)),
            'other_codepoints_sharing_glyph': [f'U+{cp:04X}' for cp,n in ocmap.items() if n==glyph_name and cp!=ord(ch)],
        }

    plus_name, hyphen_name = ncmap[ord('+')], ncmap[ord('-')]
    plus_coords,_,_ = changed['glyf'][plus_name].getCoordinates(changed['glyf'])
    plus_levels = sorted({y for x,y in plus_coords})
    check(len(plus_levels) == 4, f'Unexpected plus topology: y levels {plus_levels}')
    design_alignment = None
    if len(plus_levels) == 4:
        plus_axis = (plus_levels[1]+plus_levels[2])/2
        hg = changed['glyf'][hyphen_name]
        hyphen_axis = (hg.yMin+hg.yMax)/2
        check(abs(plus_axis-hyphen_axis) <= .5,
              f'Hyphen design axis differs from plus horizontal-bar axis: {hyphen_axis} vs {plus_axis}')
        design_alignment = {'plus_axis_y':plus_axis,'hyphen_axis_y':hyphen_axis,
                            'absolute_error_units':abs(plus_axis-hyphen_axis)}

    tilde_source = json.loads((root/'upstream'/'Tilde-Source.json').read_text(encoding='utf-8'))
    tilde_style = tilde_source['styles'][source_name]
    donor = tilde_source['outlines'][tilde_style['outline']]
    tilde_name = ncmap[ord('~')]
    matches_donor = outline(changed, tilde_name) == (
        tuple(map(tuple, donor['coordinates'])),
        tuple(donor['end_points']),
        tuple(donor['flags']),
    )
    check(matches_donor, 'Tilde points, endpoints or flags differ from the extracted donor.')
    check(bool(programs(changed, tilde_name)), 'Missing local hint for the replacement tilde.')
    check(changed['hmtx'][tilde_name][0] == tilde_source['advance'],
          'The replacement tilde does not have the donor advance.')

    powerline_results = []
    for cp in POWERLINE_CODEPOINTS:
        if cp not in ncmap:
            continue
        gn=ncmap[cp]
        b=bounds(changed,gn)
        advance=changed['hmtx'][gn][0]
        check(advance == changed['hmtx'][ncmap[32]][0] == 1233,
              f'Powerline U+{cp:04X} does not use the fixed 1233-unit advance.')
        check(b is not None, f'Powerline U+{cp:04X} has no outline.')
        if b:
            check(b[0] >= 0 and b[2] <= advance,
                  f'Powerline U+{cp:04X} extends outside its text cell horizontally: {b}')
            check(b[1] >= new_metrics['hhea'][1] and b[3] <= new_metrics['hhea'][0],
                  f'Powerline U+{cp:04X} extends outside line metrics: {b}')
            if cp in POWERLINE_SEPARATORS:
                check((b[1],b[3]) == (new_metrics['hhea'][1],new_metrics['hhea'][0]),
                      f'Powerline separator U+{cp:04X} does not span the default line height.')
        powerline_results.append({'codepoint':f'U+{cp:04X}','glyph':gn,'bbox':b,'advance':advance,
                                  'kind':'separator' if cp in POWERLINE_SEPARATORS else 'utility'})

    result = {
        'file': str(target.relative_to(root)), 'source_file': str(source),
        'family': family, 'style': style, 'postscript_name': name(changed, 6),
        'original_name_records_preserved_except_revision_and_legal_extensions': names_preserved,
        'identity_names': {str(i): name(changed, i) for i in name_identity_ids},
        'source_glyph_count': len(original_order), 'new_glyph_count': len(changed_order),
        'encoded_character_count': len(ncmap), 'ascii_count': sum(cp in ncmap for cp in range(32,127)),
        'added_unencoded_glyphs': [g for g in added if g not in encoded_new],
        'added_powerline_glyphs': [g for g in added if g in encoded_new],
        'added_codepoints': [f'U+{cp:04X}' for cp in sorted(added_codepoints)],
        'hinting': check_hinting(face,changed,check),
        'effective_outline_changes': changed_outlines,
        'hint_program_changes': len(changed_programs), 'inherited_programs': reused,
        'advance_width_changes': changed_advances,
        'sidebearing_changes': changed_lsb, 'component_remappings': remapped_components,
        'dependent_glyphs': dependencies, 'global_tables': global_tables,
        'line_metrics_before': old_metrics, 'line_metrics_after': new_metrics,
        'underline_before': underline_metrics(original), 'underline_after': underline_metrics(changed),
        'hhea_line_height_increase_percent': increase*100,
        'target_glyphs': character_results, 'runtime_rendering': rendering,
        'underscore_rasterization': underscore_rasterization,
        'operator_design_alignment': design_alignment,'operator_raster_alignment':operator_alignment,
        'tilde': {**tilde_style, 'matches_donor_outline': matches_donor},
        'powerline':powerline_results,
        'checksum_ok': checksum_ok(target),
        'errors': errors, 'warnings': warnings,
    }
    original.close()
    changed.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--source-dir', type=Path, help='Original fonts; defaults to the bundled upstream directory, then system DejaVu fonts.')
    parser.add_argument('--font-dir', type=Path, help='Directory containing four TTFs and the TTC.')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    font_dir = args.font_dir or root/'fonts'
    source_dir = args.source_dir
    if source_dir is None:
        bundled = root / 'upstream'
        source_dir = bundled if all((bundled / row[1]).is_file() for row in STYLES) else Path('/usr/share/fonts/truetype/dejavu')
    report = args.report or root / 'qa' / 'font-validation.json'
    results = [validate_style(root,source_dir,row,font_dir) for row in STYLES]
    family_errors = []
    completed = [r for r in results if 'line_metrics_after' in r]
    if len(completed) == 4:
        check_collection(font_dir, family_errors)
        metrics = [json.dumps(r['line_metrics_after'],sort_keys=True) for r in completed]
        if len(set(metrics)) != 1:
            family_errors.append('Four styles have different vertical line metrics.')
        if len({r['postscript_name'] for r in completed}) != 4:
            family_errors.append('PostScript names are not unique.')
        # Separators are cell geometry, not slanted text. They should be the
        # same shapes in all weights and slants so status-bar joins are stable.
        reference = TTFont(font_dir/STYLES[0][1])
        rcmap = reference.getBestCmap()
        for row in STYLES[1:]:
            current = TTFont(font_dir/row[1])
            ccmap = current.getBestCmap()
            for cp in POWERLINE_SEPARATORS:
                if cp in rcmap and cp in ccmap and outline(reference,rcmap[cp]) != outline(current,ccmap[cp]):
                    family_errors.append(f'Powerline separator U+{cp:04X} differs in {row[0]}.')
            current.close()
        reference.close()
    passed = not family_errors and all(not r['errors'] for r in results)
    data = {
        'passed': passed, 'family': FAMILY,
        'artifact_role':'Final TrueType fonts and matching four-face collection.',
        'scope': 'Code glyphs, punctuation, operators, arrows, Mac shortcuts, seven prompt frame glyphs, 20 Powerline characters and approximately 8% larger default line height. Non-target outlines and original advances preserved.',
        'rendering_environment': 'FreeType / Pillow; does not exercise CoreText or DirectWrite.',
        'files': results, 'family_errors': family_errors,
    }
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':passed,'report':str(report),'errors':family_errors+[{'file':r['file'],'errors':r['errors']} for r in results if r['errors']]},ensure_ascii=False,indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
