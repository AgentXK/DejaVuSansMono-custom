#!/usr/bin/env python3
"""Independently validate the narrowly modified DejaVu Sans Mono family.

Only the six custom ASCII symbols and seven prompt frame characters may change their
effective outlines. Existing composite users of those outlines must retain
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
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont
from font_revision import VERSION_NAME


ROOT = Path(__file__).resolve().parents[1]
TARGET_CHARACTERS = '_-*[]~'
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
    targets = {ocmap[ord(c)] for c in TARGET_CHARACTERS + FRAME_CHARACTERS}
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
    preserved_dependent_glyphs = []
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
                    'program_preserved': programs(original, glyph_name) == programs(changed, glyph_name),
                }
                dependencies.append(dependent)
                if dependent['outline_preserved'] and dependent['program_preserved']:
                    preserved_dependent_glyphs.append(glyph_name)

    check(set(changed_outlines) == targets,
          f'Unexpected set of changed outlines: {changed_outlines}')
    check(not (set(changed_programs) - targets),
          f'Hint programs changed outside target glyphs: {sorted(set(changed_programs) - targets)}')
    check(not changed_advances, f'Advance widths changed: {changed_advances}')
    check(not (set(changed_lsb) - targets),
          f'Sidebearings changed outside target glyphs: {sorted(set(changed_lsb) - targets)}')
    for dependency in dependencies:
        check(dependency['outline_preserved'] and dependency['program_preserved'],
              f'Dependent glyph changed: {dependency["glyph"]}')

    global_tables = {}
    for tag in ('fpgm', 'prep', 'cvt ', 'gasp', 'GDEF', 'GPOS', 'GSUB'):
        before = original.getTableData(tag) if tag in original else None
        after = changed.getTableData(tag) if tag in changed else None
        same = before == after
        global_tables[tag] = {'preserved': same, 'sha256': hashlib.sha256(after).hexdigest() if after is not None else None}
        check(same, f'Original global hint/layout table {tag!r} changed.')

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

    # Real rasterization uses the font's original global interpreter and the
    # new local programs. This verifies loadability, not CoreText/DirectWrite.
    face = freetype.Face(str(target))
    original_face = freetype.Face(str(source))
    render_sizes = (12, 14, 16, 18, 20)
    samples = [TARGET_CHARACTERS, '__name__ a-b a*b items[0] [[x]]', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789']
    rendering = []
    underscore_rasterization = []
    operator_alignment = []
    for size in render_sizes:
        face.set_pixel_sizes(0, size)
        for ch in TARGET_CHARACTERS:
            face.load_char(ch, freetype.FT_LOAD_RENDER)
            check(face.glyph.bitmap.width > 0 and face.glyph.bitmap.rows > 0,
                  f'Empty rasterization for {ch!r} at {size}px.')
        for sample in samples:
            old_img, old_advance = render_line(source, sample, size)
            new_img, new_advance = render_line(target, sample, size)
            check(abs(old_advance - new_advance) < 0.001, f'Runtime text width changed at {size}px.')
            item = {'size': size, 'sample': sample, 'advance_preserved': abs(old_advance-new_advance) < 0.001,
                    'pixel_identical': old_img.tobytes() == new_img.tobytes()}
            if sample == samples[-1]:
                check(item['pixel_identical'], f'Unmodified alphabet/numerals render differently at {size}px.')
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
    for ch in TARGET_CHARACTERS:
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
    check(not programs(changed, tilde_name), 'The replacement tilde must not carry TrueType hints.')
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
        'effective_outline_changes': changed_outlines,
        'hint_program_changes': changed_programs, 'advance_width_changes': changed_advances,
        'sidebearing_changes': changed_lsb, 'component_remappings': remapped_components,
        'dependent_glyphs': dependencies, 'global_tables': global_tables,
        'line_metrics_before': old_metrics, 'line_metrics_after': new_metrics,
        'hhea_line_height_increase_percent': increase*100,
        'target_glyphs': character_results, 'runtime_rendering': rendering,
        'underscore_rasterization': underscore_rasterization,
        'operator_design_alignment': design_alignment,'operator_raster_alignment':operator_alignment,
        'tilde': {**tilde_style, 'master_matches_donor_outline': matches_donor},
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
    parser.add_argument('--font-dir', type=Path, help='Design masters to inspect; defaults to build/masters. Final AFDKO output has a separate conversion validator.')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    font_dir = args.font_dir or root/'build'/'masters'
    source_dir = args.source_dir
    if source_dir is None:
        bundled = root / 'upstream'
        source_dir = bundled if all((bundled / row[1]).is_file() for row in STYLES) else Path('/usr/share/fonts/truetype/dejavu')
    report = args.report or root / 'qa' / 'master-validation.json'
    results = [validate_style(root,source_dir,row,font_dir) for row in STYLES]
    family_errors = []
    completed = [r for r in results if 'line_metrics_after' in r]
    if len(completed) == 4:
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
        'artifact_role':'Design masters before the requested CFF/AFDKO conversion. These checks do not claim that final converted fonts retain original TrueType hints.',
        'scope': 'Six ASCII symbols, seven prompt frame glyphs, 20 Powerline characters and approximately 8% larger default line height; non-target outlines and original advances preserved.',
        'rendering_environment': 'FreeType / Pillow; does not exercise CoreText or DirectWrite.',
        'files': results, 'family_errors': family_errors,
    }
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':passed,'report':str(report),'errors':family_errors+[{'file':r['file'],'errors':r['errors']} for r in results if r['errors']]},ensure_ascii=False,indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
