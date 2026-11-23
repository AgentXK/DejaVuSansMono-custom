#!/usr/bin/env python3
"""Generate the delivery TTFs with AFDKO otf2ttf, then a four-face TTC.

The input design masters contain the intended outlines and metadata. They are
converted to CFF OTF intermediates, then the installed, unmodified AFDKO CLI is
invoked. Raw CLI outputs are retained. A minimal, explicitly recorded renderer
policy is applied to the delivery TTFs without changing outlines or metrics.
No old TrueType bytecode is pasted onto newly converted glyph point orders.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont, TTCollection
from finalize_rendering import finalize_rendering
from font_revision import FONT_REVISION, VERSION_NAME

ROOT=Path(__file__).resolve().parents[1]
FILES=(
    'DejaVuSansMono.ttf',
    'DejaVuSansMono-Oblique.ttf',
    'DejaVuSansMono-Bold.ttf',
    'DejaVuSansMono-BoldOblique.ttf',
)


def name(font,name_id,fallback=''):
    value=font['name'].getDebugName(name_id)
    return fallback if value is None else value


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def to_cff(master,target):
    font=TTFont(master,recalcTimestamp=False)
    glyph_set=font.getGlyphSet()
    order=font.getGlyphOrder()
    strings={}
    for glyph_name in order:
        recording=DecomposingRecordingPen(glyph_set)
        glyph_set[glyph_name].draw(recording)
        pen=T2CharStringPen(font['hmtx'][glyph_name][0],None,roundTolerance=0.0)
        # TTF outer contours are clockwise; CFF outer contours are counterclockwise.
        recording.replay(ReverseContourPen(pen))
        strings[glyph_name]=pen.getCharString()
    removed=[]
    for tag in ('glyf','loca','cvt ','fpgm','prep','gasp','LTSH','VDMX','hdmx','DSIG'):
        if tag in font:
            del font[tag]
            removed.append(tag)
    font.sfntVersion='OTTO'
    builder=FontBuilder(font=font)
    builder.setupMaxp()
    info={
        'FullName':name(font,4),
        'FamilyName':name(font,1),
        'Weight':name(font,2),
        'version':FONT_REVISION,
        'Notice':name(font,0),
        'ItalicAngle':font['post'].italicAngle,
        'isFixedPitch':bool(font['post'].isFixedPitch),
        'UnderlinePosition':font['post'].underlinePosition,
        'UnderlineThickness':font['post'].underlineThickness,
    }
    builder.setupCFF(name(font,6),info,strings,{'defaultWidthX':1233,'nominalWidthX':0})
    font['post'].formatType=3.0
    target.parent.mkdir(parents=True,exist_ok=True)
    font.save(target)
    font.close()
    return {'input':str(master.relative_to(ROOT)),'output':str(target.relative_to(ROOT)),
        'input_sha256':digest(master),'output_sha256':digest(target),
        'glyphs':len(order),'removed_truetype_only_tables':removed,
        'cff_round_tolerance':0.0}


def run(command):
    result=subprocess.run([str(s) for s in command],capture_output=True,text=True)
    receipt={'command':[str(s) for s in command],'returncode':result.returncode,
        'stdout':result.stdout,'stderr':result.stderr}
    if result.returncode:
        print(json.dumps(receipt,ensure_ascii=False,indent=2))
        raise RuntimeError(f'AFDKO command failed with exit code {result.returncode}')
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--afdko-bin',type=Path)
    parser.add_argument('--max-error',type=float,default=.25,help='Maximum cubic-to-quadratic approximation error in font units')
    args=parser.parse_args()
    if args.afdko_bin:
        binary=args.afdko_bin
    elif shutil.which('otf2ttf'):
        binary=Path(shutil.which('otf2ttf')).parent
    else:
        binary=ROOT.parent/'.afdko-venv'/'bin'
    converter=binary/'otf2ttf'
    packer=binary/'otf2otc'
    if not converter.is_file() or not packer.is_file():
        raise FileNotFoundError('Install afdko==5.0.1 and pass --afdko-bin /path/to/venv/bin')
    version_cmd=[binary/'python','-c','import importlib.metadata; print(importlib.metadata.version("afdko"))']
    version=run(version_cmd)['stdout'].strip()
    otfs=[]
    intermediates=[]
    for filename in FILES:
        master=ROOT/'build'/'masters'/filename
        otf=ROOT/'build'/'otf'/Path(filename).with_suffix('.otf')
        intermediates.append(to_cff(master,otf))
        otfs.append(otf)
    stage=ROOT/'build'/'afdko-ttf'
    stage.mkdir(parents=True,exist_ok=True)
    convert=run([converter,'-e',str(args.max_error),'--overwrite','-o',stage,*otfs])
    generated=[stage/filename for filename in FILES]
    for output in generated:
        with TTFont(output,recalcTimestamp=False) as font:
            assert font.sfntVersion=='\x00\x01\x00\x00' and 'glyf' in font and 'CFF ' not in font
            assert name(font,5)==VERSION_NAME
    raw_outputs=[{'file':str(path.relative_to(ROOT)),'sha256':digest(path),
        'size_bytes':path.stat().st_size} for path in generated]
    destination=ROOT/'fonts'
    destination.mkdir(exist_ok=True)
    postprocessing=[]
    final_fonts=[]
    for built in generated:
        delivered=destination/built.name
        record=finalize_rendering(built,delivered)
        record['raw_path']=str(built.relative_to(ROOT))
        record['final_path']=str(delivered.relative_to(ROOT))
        postprocessing.append(record)
        final_fonts.append(delivered)
    ttc=destination/'DejaVuSansMono.ttc'
    collect=run([packer,'-o',ttc,*final_fonts])
    with TTCollection(ttc) as collection:
        assert len(collection.fonts)==4
    outputs=[]
    for delivered in [*final_fonts,ttc]:
        outputs.append({'file':str(delivered.relative_to(ROOT)),'sha256':digest(delivered),
            'size_bytes':delivered.stat().st_size,'identical_to_afdko_output':delivered==ttc})
    report={
        'pipeline':'design TrueType master -> CFF OpenType intermediate -> AFDKO otf2ttf -> minimal non-displacing rendering policy -> AFDKO otf2otc',
        'afdko_version':version,'max_error_font_units':args.max_error,
        'intermediates':intermediates,'otf2ttf':convert,'otf2otc':collect,
        'true_type_hinting_preserved':False,
        'hinting_note':'CFF conversion removes old TrueType programs. Raw otf2ttf outputs are retained unchanged. Delivery TTFs add only one non-displacing SVTCA[0] instruction to plus and hyphen and accurately set maxp.maxSizeOfInstructions=1. Default FreeType then uses its native path for the whole font rather than automatic hinting; this does not restore the original grid fitting.',
        'raw_outputs':raw_outputs,'postprocessing':postprocessing,
        'ttc_face_order':list(FILES),'outputs':outputs,
    }
    (ROOT/'qa'/'afdko-conversion.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'afdko_version':version,'outputs':outputs},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
