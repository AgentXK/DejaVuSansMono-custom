#!/usr/bin/env python3
"""Finish an AFDKO-generated TTF without changing its outlines or metrics.

AFDKO otf2ttf removes TrueType instructions. FreeType then automatically hints
the resulting font, which can fit the already aligned plus and hyphen to
different pixel rows. A one-byte, non-moving instruction on those two glyphs,
together with the accurate maxp declaration, selects the native TrueType path.

This is a FONT-WIDE renderer choice: other glyphs stop receiving FreeType's
automatic hints as well. The former DejaVu hint programs are not restored,
and this module does not perform grid fitting. Explicit application requests
for automatic hinting can still override the default renderer choice.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.ttProgram import Program


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _outline_digest(font: TTFont) -> str:
    """Hash all actual glyph points, contour endpoints, and point flags."""
    digest = hashlib.sha256()
    glyf = font["glyf"]
    for name in font.getGlyphOrder():
        encoded_name = name.encode("utf-8")
        digest.update(struct.pack(">I", len(encoded_name)))
        digest.update(encoded_name)
        coordinates, endpoints, flags = glyf[name].getCoordinates(glyf)
        digest.update(struct.pack(">III", len(coordinates), len(endpoints), len(flags)))
        for x, y in coordinates:
            digest.update(struct.pack(">ii", x, y))
        for endpoint in endpoints:
            digest.update(struct.pack(">I", endpoint))
        digest.update(bytes(flags))
    return digest.hexdigest()


def _programs(font: TTFont) -> dict[str, bytes]:
    result = {}
    for name in font.getGlyphOrder():
        glyph = font["glyf"][name]
        program = getattr(glyph, "program", None)
        bytecode = bytes(program.getBytecode()) if program else b""
        if bytecode:
            result[name] = bytecode
    return result


def _raw_table_hashes(font: TTFont) -> dict[str, str]:
    """Read actual on-disk table bytes without loading or compiling tables.

    Merely auditing an OpenType layout table via font[tag].compile(font)
    can load it and cause an otherwise unnecessary reserialization on save.
    Keep untouched tables lazy and compare their original serialized bytes.
    """
    return {
        tag: hashlib.sha256(font.reader[tag]).hexdigest()
        for tag in font.reader.keys()
    }


def finalize_rendering(raw_path: str | Path, final_path: str | Path) -> dict:
    """Write a minimal rendering postprocess and return an auditable record.

    ``raw_path`` is the untouched output of the actual AFDKO otf2ttf command.
    ``final_path`` must be a different file. The output keeps every glyph
    coordinate, point flag, contour endpoint, advance, side bearing, font name,
    and line-height metric. Only plus/hyphen programs and the corresponding
    maxp instruction-size declaration are intentionally changed; serialized
    offsets and checksums necessarily change with them.

    The two programs are ``SVTCA[0]`` (byte 0x00). This changes the interpreter's
    projection/freedom vectors to the y axis but moves no points. It uses no
    stack, CVT, storage, or functions. There are no further instructions.
    """
    raw_path = Path(raw_path).resolve()
    final_path = Path(final_path).resolve()
    if raw_path == final_path:
        raise ValueError("Preserve the raw AFDKO output; use a different final path")

    font = TTFont(raw_path, recalcBBoxes=False, recalcTimestamp=False)
    if "glyf" not in font or "CFF " in font or "CFF2" in font:
        raise ValueError("Expected the TrueType output of AFDKO otf2ttf")
    if any(tag in font for tag in ("cvt ", "fpgm", "prep")) or _programs(font):
        raise ValueError("Expected raw AFDKO output without existing TrueType hints")

    raw_outline_digest = _outline_digest(font)
    raw_metrics = dict(font["hmtx"].metrics)
    raw_order = font.getGlyphOrder()
    raw_table_hashes = _raw_table_hashes(font)
    raw_max_size = font["maxp"].maxSizeOfInstructions
    cmap = font.getBestCmap()
    glyph_names = [cmap[ord(character)] for character in ("+", "-")]
    for name in glyph_names:
        program = Program()
        program.fromBytecode(b"\x00")
        font["glyf"][name].program = program
    # fontTools does not infer this value from newly assigned glyph programs.
    # A zero value can cause FreeType to keep its automatic-hinting fallback.
    font["maxp"].maxSizeOfInstructions = 1
    final_path.parent.mkdir(parents=True, exist_ok=True)
    font.save(final_path)
    font.close()

    final = TTFont(final_path, recalcBBoxes=False, recalcTimestamp=False)
    final_outline_digest = _outline_digest(final)
    final_table_hashes = _raw_table_hashes(final)
    assert final.getGlyphOrder() == raw_order, "Glyph order changed"
    assert final_outline_digest == raw_outline_digest, "A glyph outline changed"
    assert final["hmtx"].metrics == raw_metrics, "An advance or side bearing changed"
    assert _programs(final) == {name: b"\x00" for name in glyph_names}
    assert final["maxp"].maxSizeOfInstructions == 1
    assert not any(tag in final for tag in ("cvt ", "fpgm", "prep"))

    changed_tables = sorted(
        tag for tag in raw_table_hashes.keys() | final_table_hashes.keys()
        if raw_table_hashes.get(tag) != final_table_hashes.get(tag)
    )
    assert set(changed_tables) <= {"head", "maxp", "glyf", "loca"}, changed_tables
    glyph_count = len(raw_order)
    final.close()
    return {
        "raw_path": str(raw_path),
        "final_path": str(final_path),
        "raw_sha256": _sha256(raw_path),
        "final_sha256": _sha256(final_path),
        "changed_tables": changed_tables,
        "glyph_programs": {
            name: {"assembly": ["SVTCA[0]"], "hex": "00", "bytes": 1}
            for name in glyph_names
        },
        "maxSizeOfInstructions": {"before": raw_max_size, "after": 1},
        "glyph_count": glyph_count,
        "all_glyph_coordinates_unchanged": True,
        "all_point_flags_and_contour_endpoints_unchanged": True,
        "all_advances_and_side_bearings_unchanged": True,
        "outline_sha256": final_outline_digest,
        "former_hint_programs_restored": False,
        "grid_fitting_instructions_added": False,
        "rendering_effect": (
            "With default FreeType loading, the whole font uses its native "
            "TrueType interpreter instead of automatic-hinting fallback. "
            "The two one-byte programs move no points. Other glyphs therefore "
            "also render without FreeType automatic hints. Explicit application "
            "requests for automatic hinting can override this choice."
        ),
    }
