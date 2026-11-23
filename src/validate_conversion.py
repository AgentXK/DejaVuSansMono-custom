#!/usr/bin/env python3
"""Validate final AFDKO otf2ttf output and its four-face TrueType collection.

The design masters have separate strict preservation checks. CFF roundtripping
may rebuild quadratic curves and remove the original TrueType hints, so this
validator measures geometry and unhinted rendering rather than demanding binary
identity with the upstream glyph programs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path

import freetype
from PIL import Image, ImageChops
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont, TTCollection
from validate_fonts import STYLES, POWERLINE_CODEPOINTS, line_metrics, name, checksum_ok, horizontal_bar_center

ROOT=Path(__file__).resolve().parents[1]
SAMPLES=[
    'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
    'abcdefghijklmnopqrstuvwxyz 0123456789',
    '__name__ a-b + - + ~ ~~ * [index] {x}',
    '~ ~~ ~~~',
    ''.join(chr(cp) for cp in POWERLINE_CODEPOINTS),
]
NAME_IDS=(1,2,3,4,6,16,17,18)
EXPECTED_AFDKO_VERSION='5.0.1'


def cmap_records(font):
    """Include legacy subtables as well as the preferred Unicode mapping."""
    return sorted((table.platformID,table.platEncID,table.language,table.format,
                   tuple(sorted(table.cmap.items()))) for table in font['cmap'].tables)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def program_bytes(glyph):
    return bytes(glyph.program.getBytecode()) if hasattr(glyph,'program') else b''


def validate_raw_to_final(root,filename):
    """Only two non-displacing instructions may follow the AFDKO conversion."""
    raw_path=root/'build'/'afdko-ttf'/filename
    final_path=root/'fonts'/filename
    errors=[]
    if not raw_path.exists():
        return {'file':filename,'errors':['Recorded raw AFDKO output is missing.']}
    raw,final=TTFont(raw_path,lazy=False),TTFont(final_path,lazy=False)
    def check(ok,msg):
        if not ok:errors.append(msg)
    check(checksum_ok(raw_path),'Raw AFDKO standalone checksum is invalid.')
    check(raw.getGlyphOrder()==final.getGlyphOrder(),'Postprocessing changed glyph order.')
    check(set(raw.keys())==set(final.keys()),'Postprocessing added or removed font tables.')
    allowed_tables={'GlyphOrder','glyf','loca','head','maxp'}
    for tag in raw.keys():
        if tag not in allowed_tables:
            check(tag in final and raw.getTableData(tag)==final.getTableData(tag),
                  f'Postprocessing changed table {tag}.')
    for attr in vars(raw['head']):
        if attr not in ('checkSumAdjustment','modified'):
            check(getattr(raw['head'],attr)==getattr(final['head'],attr),
                  f'Postprocessing changed head.{attr}.')
    for attr in vars(raw['maxp']):
        if attr!='maxSizeOfInstructions':
            check(getattr(raw['maxp'],attr)==getattr(final['maxp'],attr),
                  f'Postprocessing changed maxp.{attr}.')
    check(raw['maxp'].maxSizeOfInstructions==0,'Raw AFDKO output unexpectedly has a nonzero instruction maximum.')
    check(final['maxp'].maxSizeOfInstructions==1,'Final instruction maximum is not exactly one byte.')
    cmap=final.getBestCmap()
    target={cmap[ord('+')],cmap[ord('-')]}
    altered_programs=[]
    altered_outlines=[]
    for gn in raw.getGlyphOrder():
        if gn not in final['glyf']:
            errors.append(f'Postprocessing removed {gn}.')
            continue
        a,b=raw['glyf'][gn],final['glyf'][gn]
        ca,ea,fa=a.getCoordinates(raw['glyf'])
        cb,eb,fb=b.getCoordinates(final['glyf'])
        if (a.numberOfContours!=b.numberOfContours or list(ca)!=list(cb)
                or list(ea)!=list(eb) or bytes(fa)!=bytes(fb)):
            altered_outlines.append(gn)
        old_program,new_program=program_bytes(a),program_bytes(b)
        check(not old_program,f'Raw AFDKO output unexpectedly contains a glyph program in {gn}.')
        if old_program!=new_program:altered_programs.append(gn)
        if gn in target:
            check(new_program==b'\x00',f'{gn} does not contain exactly SVTCA[0] (0x00).')
        else:
            check(new_program==old_program,f'Unexpected instruction change in {gn}.')
    check(not altered_outlines,f'Postprocessing altered outline coordinates/contours/flags: {altered_outlines[:20]}')
    check(set(altered_programs)==target,'Postprocessing did not alter exactly the plus and hyphen programs.')
    check(raw['hmtx'].metrics==final['hmtx'].metrics,'Postprocessing changed advance widths or sidebearings.')
    result={'file':filename,'raw_file':str(raw_path.relative_to(root)),
            'raw_sha256':digest(raw_path),'final_sha256':digest(final_path),
            'changed_program_glyphs':altered_programs,'instruction_hex':'00',
            'instruction_meaning':'SVTCA[0]: selects the Y axis; does not move any outline points.',
            'outline_coordinates_contours_flags_identical':not altered_outlines,
            'horizontal_metrics_identical':raw['hmtx'].metrics==final['hmtx'].metrics,
            'errors':errors}
    raw.close();final.close()
    return result


def validate_afdko_proof(root):
    proof_path=root/'qa'/'afdko-conversion.json'
    proof=json.loads(proof_path.read_text())
    errors=[]
    def check(ok,msg):
        if not ok:errors.append(msg)
    version=proof.get('afdko_version')
    check(version==EXPECTED_AFDKO_VERSION,
          f'Recorded AFDKO version differs from the actual build version {EXPECTED_AFDKO_VERSION}: {version!r}.')
    check(proof.get('true_type_hinting_preserved') is False,
          'Conversion evidence incorrectly claims original TrueType hint preservation.')
    filenames=[row[1] for row in STYLES]
    hash_checks=[]
    def verify_record(path_string,recorded_hash,recorded_size=None):
        path=root/path_string
        exists=path.exists()
        actual=digest(path) if exists else None
        ok=exists and actual==recorded_hash
        check(ok,f'Conversion evidence hash mismatch or missing file: {path_string}.')
        if recorded_size is not None:
            check(exists and path.stat().st_size==recorded_size,
                  f'Conversion evidence byte-size mismatch: {path_string}.')
        hash_checks.append({'file':path_string,'sha256':actual,'matches_evidence':ok})
    raw=proof.get('raw_outputs',[])
    expected_raw={'build/afdko-ttf/'+n for n in filenames}
    check(len(raw)==4 and {r.get('file') for r in raw}==expected_raw,
          'Raw AFDKO evidence does not list exactly the four required TrueType files.')
    for row in raw:
        if row.get('file') in expected_raw:
            verify_record(row['file'],row.get('sha256'),row.get('size_bytes'))
    outputs=proof.get('outputs',[])
    expected_outputs={'fonts/'+n for n in filenames}|{'fonts/DejaVuSansMono.ttc'}
    check(len(outputs)==5 and {r.get('file') for r in outputs}==expected_outputs,
          'Final output evidence does not list exactly four TTFs and one TTC.')
    for row in outputs:
        if row.get('file') in expected_outputs:
            verify_record(row['file'],row.get('sha256'),row.get('size_bytes'))
            expected_identity=row['file'].endswith('.ttc')
            check(row.get('identical_to_afdko_output') is expected_identity,
                  f'Incorrect raw-vs-final identity declaration for {row["file"]}.')
    intermediates=proof.get('intermediates',[])
    expected_inputs={'build/masters/'+n for n in filenames}
    expected_otfs={'build/otf/'+Path(n).with_suffix('.otf').name for n in filenames}
    check(len(intermediates)==4 and {r.get('input') for r in intermediates}==expected_inputs
          and {r.get('output') for r in intermediates}==expected_otfs,
          'Evidence does not connect exactly four masters to four CFF intermediates.')
    for row in intermediates:
        if row.get('input') in expected_inputs:verify_record(row['input'],row.get('input_sha256'))
        if row.get('output') in expected_otfs:
            verify_record(row['output'],row.get('output_sha256'))
            intermediate=TTFont(root/row['output'])
            check('CFF ' in intermediate and 'glyf' not in intermediate,
                  f'AFDKO input is not a genuine CFF intermediate: {row["output"]}.')
            intermediate.close()
    command_checks=[]
    for tool in ('otf2ttf','otf2otc'):
        entry=proof.get(tool,{})
        command=entry.get('command',[])
        ok=bool(command) and Path(command[0]).name==tool and entry.get('returncode')==0
        check(ok,f'Evidence does not contain a successful {tool} command.')
        if not command:continue
        expected_suffix='.otf' if tool=='otf2ttf' else '.ttf'
        inputs=[Path(arg) for arg in command[1:] if str(arg).endswith(expected_suffix)]
        expected_names={Path(n).with_suffix(expected_suffix).name for n in filenames}
        check(len(inputs)==4 and {p.name for p in inputs}==expected_names,
              f'{tool} command inputs are not exactly the four expected styles.')
        for path in inputs:
            if not path.is_absolute():path=root/path
            reference=(root/'build'/'otf'/path.name if tool=='otf2ttf'
                       else root/'fonts'/path.name)
            check(path.exists() and reference.exists() and digest(path)==digest(reference),
                  f'{tool} command input bytes do not match the verified artifact: {path.name}.')
        output=Path(command[command.index('-o')+1]) if '-o' in command else None
        check(output is not None,f'{tool} command has no explicit output destination.')
        if output is not None:
            if not output.is_absolute():output=root/output
            if tool=='otf2ttf':
                check(output.resolve()==(root/'build'/'afdko-ttf').resolve(),
                      'otf2ttf command did not target the recorded raw-output directory.')
            else:
                reference=root/'fonts'/'DejaVuSansMono.ttc'
                check(output.exists() and digest(output)==digest(reference),
                      'Delivered TTC differs from the actual otf2otc output.')
        command_checks.append({'tool':tool,'successful_command_recorded':ok,
                               'input_files':[p.name for p in inputs]})
    return {'file':str(proof_path.relative_to(root)),'afdko_version':version,
            'commands':command_checks,'artifact_hash_checks':hash_checks,'errors':errors}


def geometric_bounds(font):
    glyphs=font.getGlyphSet()
    result={}
    for gn in font.getGlyphOrder():
        pen=BoundsPen(glyphs)
        glyphs[gn].draw(pen)
        result[gn]=pen.bounds
    return result


def unhinted_line(path,text,size,index=0):
    face=freetype.Face(str(path),index=index)
    face.set_pixel_sizes(0,size)
    canvas=Image.new('L',(math.ceil((len(text)+4)*size),size*4),0)
    pen=float(size)
    baseline=size*3
    flags=freetype.FT_LOAD_RENDER|freetype.FT_LOAD_NO_HINTING|freetype.FT_LOAD_NO_AUTOHINT|freetype.FT_LOAD_NO_BITMAP
    for ch in text:
        face.load_char(ch,flags)
        glyph=face.glyph
        bitmap=glyph.bitmap
        if bitmap.width and bitmap.rows:
            data=bytes(bitmap.buffer)
            pitch=abs(bitmap.pitch)
            if pitch!=bitmap.width:
                data=b''.join(data[y*pitch:y*pitch+bitmap.width] for y in range(bitmap.rows))
            mask=Image.frombytes('L',(bitmap.width,bitmap.rows),data)
            canvas.paste(mask,(round(pen)+glyph.bitmap_left,baseline-glyph.bitmap_top))
        pen+=glyph.advance.x/64
    return canvas,pen


def image_difference(a,b):
    diff=ImageChops.difference(a,b)
    ab,bb,db=a.tobytes(),b.tobytes(),diff.tobytes()
    active=sum(1 for x,y in zip(ab,bb) if x or y)
    return {'max_gray_difference':max(db,default=0),
            'mean_abs_gray_difference_on_ink':sum(db)/active if active else 0.0,
            'different_pixels':sum(v!=0 for v in db),'union_ink_pixels':active}


def font_program_count(font):
    return sum(bool(font['glyf'][gn].program.getBytecode())
               for gn in font.getGlyphOrder() if hasattr(font['glyf'][gn],'program'))


def validate_font(root,filename):
    mp=root/'build'/'masters'/filename
    fp=root/'fonts'/filename
    master,final=TTFont(mp,lazy=False),TTFont(fp,lazy=False,checkChecksums=2)
    errors=[]
    def check(ok,msg):
        if not ok:errors.append(msg)
    check('glyf' in final and 'loca' in final and 'CFF ' not in final and 'CFF2' not in final,
          'The final file is not a TrueType-outline font.')
    check(checksum_ok(fp),'Final standalone checksum is invalid.')
    check(master.getBestCmap()==final.getBestCmap(),'Master/final Unicode mappings differ.')
    check(cmap_records(master)==cmap_records(final),'Master/final cmap subtable mappings differ.')
    check(master.getGlyphOrder()==final.getGlyphOrder(),'Master/final glyph order differs.')
    check(master['head'].unitsPerEm==final['head'].unitsPerEm==2048,'Units per em changed.')
    check(line_metrics(master)==line_metrics(final),'Master/final line metrics differ.')
    for i in NAME_IDS:
        check(name(master,i)==name(final,i),f'Master/final nameID {i} differs.')
    for i in (0,13):
        check(name(master,i)==name(final,i),f'Master/final licensing nameID {i} differs.')
    for field in ('usWeightClass','usWidthClass','fsSelection'):
        check(getattr(master['OS/2'],field)==getattr(final['OS/2'],field),f'OS/2 {field} changed.')
    check(master['head'].macStyle==final['head'].macStyle,'head.macStyle changed.')
    check(master['post'].italicAngle==final['post'].italicAngle,'Italic angle changed.')
    check(final['post'].isFixedPitch==1,'Fixed-pitch flag is missing.')
    advances=[gn for gn in master.getGlyphOrder() if master['hmtx'][gn][0]!=final['hmtx'][gn][0]]
    check(not advances,f'Advance widths changed in conversion: {advances[:20]}')
    layout=[]
    for tag in ('GDEF','GPOS','GSUB'):
        a=master.getTableData(tag) if tag in master else None
        b=final.getTableData(tag) if tag in final else None
        same=a==b
        layout.append({'table':tag,'preserved':same})
        check(same,f'Layout table {tag} changed.')
    mb,fb=geometric_bounds(master),geometric_bounds(final)
    differences=[]
    for gn,old in mb.items():
        new=fb.get(gn)
        if old is None or new is None:
            check(old is new,f'Empty/nonempty outline changed for {gn}.')
            continue
        delta=max(abs(a-b) for a,b in zip(old,new))
        if delta>0:differences.append({'glyph':gn,'max_bbox_delta_units':delta,'master':old,'final':new})
    differences.sort(key=lambda r:r['max_bbox_delta_units'],reverse=True)
    maximum=differences[0]['max_bbox_delta_units'] if differences else 0
    check(maximum<=2.0,f'Conversion geometry bounds differ by up to {maximum:.4f} units (>2).')
    # validate_fonts.py already checks that the master tilde matches upstream exactly.
    # Check it separately here so the preserved glyph has stricter conversion limits.
    tilde=master.getBestCmap()[ord('~')]
    master_tilde_bounds,final_tilde_bounds=mb[tilde],fb.get(tilde)
    tilde_delta=(max(abs(a-b) for a,b in zip(master_tilde_bounds,final_tilde_bounds))
                 if final_tilde_bounds is not None else None)
    check(tilde_delta is not None and tilde_delta<=1.0,
          f'Final tilde bounds differ from the original by {tilde_delta} units (>1).')
    check(master['hmtx'][tilde]==final['hmtx'].metrics.get(tilde),
          'Conversion changed the tilde advance or sidebearing.')
    rendered=[]
    for size in (14,16,24):
        for sample in SAMPLES:
            a,aw=unhinted_line(mp,sample,size)
            b,bw=unhinted_line(fp,sample,size)
            measure=image_difference(a,b)
            check(abs(aw-bw)<.001,f'Unhinted runtime advance changed at {size}px.')
            check(measure['mean_abs_gray_difference_on_ink']<=3.0 and measure['max_gray_difference']<=64,
                  f'Large unhinted rendering difference at {size}px for {sample!r}: {measure}')
            rendered.append({'size_px':size,'sample':sample,**measure})
    cmap=final.getBestCmap()
    plus=final['glyf'][cmap[ord('+')]]
    ys=sorted({y for x,y in plus.getCoordinates(final['glyf'])[0]})
    hy=final['glyf'][cmap[ord('-')]]
    alignment={'plus_axis':(ys[1]+ys[2])/2 if len(ys)==4 else None,
               'hyphen_axis':(hy.yMin+hy.yMax)/2}
    check(alignment['plus_axis'] is not None and abs(alignment['plus_axis']-alignment['hyphen_axis'])<=.5,
          f'Final hyphen/plus design axes differ: {alignment}')
    face=freetype.Face(str(fp))
    raster=[]
    for size in (12,14,16,18,20,24):
        face.set_pixel_sizes(0,size)
        minus=horizontal_bar_center(face,'-')
        plus_center=horizontal_bar_center(face,'+',outer_arms=True)
        error=abs(minus-plus_center) if None not in (minus,plus_center) else None
        check(error is not None and error<=.51,f'Final hyphen/plus raster centres differ by {error}px at {size}px.')
        raster.append({'size_px':size,'hyphen_center':minus,'plus_bar_center':plus_center,'absolute_error_px':error})
        for cp in POWERLINE_CODEPOINTS:
            face.load_char(chr(cp),freetype.FT_LOAD_RENDER)
            check(face.glyph.bitmap.width>0 and face.glyph.bitmap.rows>0,
                  f'Final Powerline U+{cp:04X} is empty at {size}px.')
    result={'file':'fonts/'+filename,'sha256':hashlib.sha256(fp.read_bytes()).hexdigest(),
            'master_sha256':hashlib.sha256(mp.read_bytes()).hexdigest(),
            'family':name(final,1),'style':name(final,2),'postscript_name':name(final,6),
            'encoded_characters':len(final.getBestCmap()),'glyphs':len(final.getGlyphOrder()),
            'line_metrics':line_metrics(final),'layout_tables':layout,
            'master_glyphs_with_tt_hints':font_program_count(master),
             'final_glyphs_with_tt_hints':font_program_count(final),
             'max_true_geometry_bbox_delta_units':maximum,'largest_bounds_differences':differences[:12],
             'tilde_max_bbox_delta_units':tilde_delta,
            'unhinted_raster_comparison':rendered,'operator_design_alignment':alignment,
            'operator_raster_alignment':raster,'errors':errors}
    master.close();final.close()
    return result


def validate_collection(root,path):
    errors=[]
    data=path.read_bytes()
    if data[:4]!=b'ttcf':errors.append('Collection signature is not ttcf.')
    collection=TTCollection(path,lazy=False)
    if len(collection.fonts)!=4:errors.append(f'Expected four collection members, got {len(collection.fonts)}.')
    standalone={}
    for row in STYLES:
        f=TTFont(root/'fonts'/row[1],lazy=False)
        standalone[name(f,6)]=(row[1],f)
    faces=[]
    seen=set()
    for index,face in enumerate(collection.fonts):
        ps=name(face,6)
        seen.add(ps)
        local=[]
        if ps not in standalone:
            local.append(f'Unexpected member PostScript name: {ps}')
        else:
            filename,ref=standalone[ps]
            if set(face.keys())!=set(ref.keys()):local.append('Member table set differs from standalone.')
            for tag in ref.keys():
                if tag in ('GlyphOrder','head'):continue
                if face.getTableData(tag)!=ref.getTableData(tag):local.append(f'Table {tag} differs from standalone.')
            for attr in ('unitsPerEm','xMin','yMin','xMax','yMax','macStyle','fontRevision'):
                if getattr(face['head'],attr)!=getattr(ref['head'],attr):local.append(f'head.{attr} differs from standalone.')
            ft=freetype.Face(str(path),index=index)
            ft.set_pixel_sizes(0,16)
            for ch in 'Aa0_-+~[]'+''.join(map(chr,POWERLINE_CODEPOINTS)):
                ft.load_char(ch,freetype.FT_LOAD_RENDER)
                if not ft.glyph.bitmap.width or not ft.glyph.bitmap.rows:local.append(f'Failed member rasterization {ch!r}.')
        faces.append({'face_index':index,'family':name(face,1),'style':name(face,2),'postscript_name':ps,'errors':local})
        errors.extend(f'Face {index}: {x}' for x in local)
    if seen!=set(standalone):errors.append('Collection member names do not match the four standalone files.')
    for _,f in standalone.values():f.close()
    collection.close()
    return {'file':str(path.relative_to(root)),'sha256':hashlib.sha256(data).hexdigest(),'face_count':len(faces),
            'faces':faces,'errors':errors}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--ttc',type=Path)
    p.add_argument('--report',type=Path)
    args=p.parse_args()
    root=args.root.resolve()
    fonts=[validate_font(root,row[1]) for row in STYLES]
    ttc=validate_collection(root,args.ttc or root/'fonts'/'DejaVuSansMono.ttc')
    proof=validate_afdko_proof(root)
    postprocessing=[validate_raw_to_final(root,row[1]) for row in STYLES]
    result={'passed':all(not x['errors'] for x in fonts+postprocessing) and not ttc['errors'] and not proof['errors'],
        'scope':'Final AFDKO-converted TrueType outlines, two non-displacing glyph instructions, and four-face TTC. Original TrueType hints do not survive CFF roundtripping.',
        'geometry_tolerance_units':2.0,'rendering_environment':'FreeType; raster comparisons against design masters use NO_HINTING.',
        'files':fonts,'collection':ttc,'afdko_evidence':proof,'raw_to_final_postprocessing':postprocessing}
    output=args.report or root/'qa'/'conversion-validation.json'
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'report':str(output),
        'font_errors':[{'file':x['file'],'errors':x['errors']} for x in fonts if x['errors']],
        'ttc_errors':ttc['errors'],'evidence_errors':proof['errors'],
        'postprocessing_errors':[{'file':x['file'],'errors':x['errors']} for x in postprocessing if x['errors']]},ensure_ascii=False,indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
