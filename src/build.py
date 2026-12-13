#!/usr/bin/env python3
"""Build the design masters for a reproducible DejaVu Sans Mono 2.37 customization.

The underscore, hyphen, asterisk and square brackets are redesigned;
asciitilde uses the Monotional outline. Twenty Powerline symbols are added.
Original component bases are retained as unencoded glyphs so related symbols
keep their original effective outlines and instructions. Vertical metrics gain
96 units of space above and below, for about eight percent extra line height.
The final delivery TTFs are generated separately by build_afdko.py; the CFF
roundtrip does not retain these masters' original TrueType hint programs.
"""
from __future__ import annotations
import argparse
from array import array
import copy
import hashlib
import json
from pathlib import Path
from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates
from fontTools.ttLib.tables.ttProgram import Program
from font_revision import FONT_REVISION, REVISION, VERSION_NAME
from underscore_hint import preserve_gridfit_and_minimum_design_thickness
from hyphen_hint import match_plus_hyphen_program
from powerline_glyphs import add_powerline, append_notice

ROOT=Path(__file__).resolve().parents[1]
FAMILY='DejaVu Sans Mono'
# Preserve component bases so standalone glyph changes cannot propagate to composites.
TILDE_SOURCE=Path('upstream/Tilde-Source.json')
TRACKED_GLYPHS={'underscore','hyphen','asterisk','bracketleft','bracketright','asciitilde'}
STYLES=[
    ('Regular','DejaVuSansMono.ttf',False),
    ('Oblique','DejaVuSansMono-Oblique.ttf',False),
    ('Bold','DejaVuSansMono-Bold.ttf',True),
    ('Bold Oblique','DejaVuSansMono-BoldOblique.ttf',True),
]
PARAMETERS={
    'regular_underscore_thickness':184,
    'bold_underscore_thickness':240,
    'regular_hyphen_horizontal_length':780,
    'bold_hyphen_horizontal_length':850,
    'asterisk_scale':1.15,
    'bracket_arm_extension':160,
    'hyphen_center_on_plus_crossbar':True,
    'tilde_source':TILDE_SOURCE.as_posix(),
    'vertical_padding_above':96,
    'vertical_padding_below':96,
    'frame_overlap_per_edge':96,
}


def set_coords(font,name,coords):
    g=font['glyf'][name]
    g.coordinates=GlyphCoordinates([(otRound(x),otRound(y)) for x,y in coords])
    g.recalcBounds(font['glyf'])
    advance,_=font['hmtx'][name]
    font['hmtx'][name]=(advance,g.xMin)


def keep_component_sources(font):
    glyf=font['glyf']
    order=list(font.getGlyphOrder())
    dependencies={}
    for name in order:
        g=glyf[name]
        if g.isComposite():
            for component in g.components:
                if component.glyphName in TRACKED_GLYPHS:
                    dependencies.setdefault(component.glyphName,set()).add(name)
    aliases={}
    for source in sorted(dependencies):
        alias=source+'.original'
        if alias in order:raise ValueError(f'Unexpected existing preserved glyph {alias}')
        aliases[source]=alias
        glyf[alias]=copy.deepcopy(glyf[source])
        font['hmtx'][alias]=font['hmtx'][source]
        order.append(alias)
    font.setGlyphOrder(order)
    redirected={}
    for source,names in dependencies.items():
        for name in sorted(names):
            for component in glyf[name].components:
                if component.glyphName==source:
                    component.glyphName=aliases[source]
            redirected[name]={'source':source,'preserved_as':aliases[source]}
    return redirected


def metrics(font):
    return {'hhea':[font['hhea'].ascent,font['hhea'].descent,font['hhea'].lineGap],
        'typo':[font['OS/2'].sTypoAscender,font['OS/2'].sTypoDescender,font['OS/2'].sTypoLineGap],
        'win':[font['OS/2'].usWinAscent,font['OS/2'].usWinDescent]}


def describe_glyph(font,name):
    g=font['glyf'][name]
    return {'bbox':[g.xMin,g.yMin,g.xMax,g.yMax],
        'advance':font['hmtx'][name][0],
        'left_side_bearing':font['hmtx'][name][1],
        'instructions_bytes':len(g.program.getBytecode()) if hasattr(g,'program') else 0}


def replace_tilde(font, filename, source):
    style=source['styles'][filename]
    outline=source['outlines'][style['outline']]
    name=font.getBestCmap()[0x7E]
    advance=font['hmtx'][name][0]
    if (font['head'].unitsPerEm,advance)!=(source['units_per_em'],source['advance']):
        raise ValueError('The tilde source must match the DejaVu UPM and advance.')
    glyph=Glyph()
    glyph.coordinates=GlyphCoordinates(outline['coordinates'])
    glyph.flags=array('B',outline['flags'])
    glyph.endPtsOfContours=outline['end_points']
    glyph.numberOfContours=len(glyph.endPtsOfContours)
    glyph.program=Program()
    glyph.program.fromBytecode(b'')
    font['glyf'][name]=glyph
    glyph.recalcBounds(font['glyf'])
    font['hmtx'][name]=(advance,glyph.xMin)
    return style


def extend_prompt_frame(font):
    """Move only the open vertical ends; leave corners and horizontal strokes intact."""
    cmap=font.getBestCmap()
    margin=PARAMETERS['frame_overlap_per_edge']
    top=font['hhea'].ascent+margin
    bottom=font['hhea'].descent-margin
    for char in '╭╮╰╯│├┤':
        name=cmap[ord(char)]
        glyph=font['glyf'][name]
        edges={}
        if char in '╭╮│├┤':
            edges[glyph.yMin]=bottom
        if char in '╰╯│├┤':
            edges[glyph.yMax]=top
        set_coords(font,name,[(x,edges.get(y,y)) for x,y in glyph.coordinates])
        glyph.program=Program()
        glyph.program.fromBytecode(b'')


def label_revision(font):
    # The user explicitly requested the original family and filenames.
    # Keep every original naming ID except version and descriptive revision text.
    values={
        5:VERSION_NAME,
        10:f'DejaVu Sans Mono 2.37 modification {REVISION}: ASCII tilde from Monotional 3.0, heavier underscore, longer hyphen aligned with plus, 15 percent larger asterisk, longer square-bracket arms, approximately 8 percent more default line height, 20 Powerline symbols. Final TrueType fonts are generated through CFF OTF and AFDKO otf2ttf.',
    }
    table=font['name']
    table.names=[n for n in table.names if n.nameID not in values]
    for name_id,value in values.items():
        table.setName(value,name_id,3,1,0x409)
        table.setName(value,name_id,1,0,0)
    font['head'].fontRevision=float(FONT_REVISION)


def add_tilde_license(font, ofl):
    donor_copyright=ofl.split('\n\n',1)[0]
    append_notice(font,0,'ASCII tilde (U+007E) from Monotional 3.0:\n'+donor_copyright)
    append_notice(font,13,'LICENSE FOR THIS COMBINED FONT: SIL OPEN FONT LICENSE 1.1\n'
                  'Source-component notices are preserved above.\n\n'+ofl)


def customize(source,style,bold,tilde_source,ofl):
    font=TTFont(source,recalcTimestamp=False)
    if font['head'].unitsPerEm!=2048:raise ValueError('Expected DejaVu Sans Mono 2.37 with 2048 UPM')
    original_metrics=metrics(font)
    before={name:describe_glyph(font,name) for name in sorted(TRACKED_GLYPHS)}
    redirects=keep_component_sources(font)
    glyf=font['glyf']

    # _ : preserve bottom and full-cell width; raise only the top edge.
    g=glyf['underscore']
    thickness=PARAMETERS['bold_underscore_thickness' if bold else 'regular_underscore_thickness']
    old_top=g.yMax
    bottom=g.yMin
    original_program=g.program
    set_coords(font,'underscore',[(x,bottom+thickness if y==old_top else y) for x,y in g.coordinates])
    glyf['underscore'].program=preserve_gridfit_and_minimum_design_thickness(original_program)

    # - : extend both ends while preserving stroke height, slant and centre.
    g=glyf['hyphen']
    coords=list(g.coordinates)
    if len(coords)!=4:raise ValueError('Unexpected hyphen topology')
    old_length=coords[1][0]-coords[0][0]
    wanted=PARAMETERS['bold_hyphen_horizontal_length' if bold else 'regular_hyphen_horizontal_length']
    delta=(wanted-old_length)/2
    set_coords(font,'hyphen',[(x+(-delta if i in (0,3) else delta),y) for i,(x,y) in enumerate(coords)])
    # Align to the crossbar itself, not the bounding box of the complete plus.
    plus_levels=sorted(set(y for x,y in glyf['plus'].coordinates))
    if len(plus_levels)!=4:raise ValueError('Unexpected plus topology')
    plus_center=(plus_levels[1]+plus_levels[2])/2
    hg=glyf['hyphen']
    half_thickness=otRound((hg.yMax-hg.yMin)/2)
    old_low,old_high=hg.yMin,hg.yMax
    aligned=[(x,plus_center+half_thickness if y==old_high else plus_center-half_thickness)
             for x,y in hg.coordinates]
    set_coords(font,'hyphen',aligned)
    glyf['hyphen'].program=match_plus_hyphen_program(font)

    # ~ : copy the matching donor outline, but not its font-specific instructions.
    tilde=replace_tilde(font,source.name,tilde_source)

    # * : uniform enlargement around the original visual centre, with no shear.
    g=glyf['asterisk']
    cx=(g.xMin+g.xMax)/2
    cy=(g.yMin+g.yMax)/2
    scale=PARAMETERS['asterisk_scale']
    set_coords(font,'asterisk',[(cx+(x-cx)*scale,cy+(y-cy)*scale) for x,y in g.coordinates])
    p=Program();p.fromBytecode(b'');glyf['asterisk'].program=p

    # [] : extend only the ends of the two arms. Centre the expanded ink box
    # optically; this also keeps the oblique versions within their text cell.
    extension=PARAMETERS['bracket_arm_extension']
    for name,left in [('bracketleft',True),('bracketright',False)]:
        g=glyf[name]
        coords=list(g.coordinates)
        if len(coords)!=8:raise ValueError(f'Unexpected {name} topology')
        if left:
            tips={1,2,5,6}
            new=[(x+(extension if i in tips else 0)-extension/2,y) for i,(x,y) in enumerate(coords)]
        elif style=='Bold Oblique':
            # This upstream glyph starts at bottom-right instead of top-right.
            tips={1,2,5,6}
            new=[(x-(extension if i in tips else 0)+extension/2,y) for i,(x,y) in enumerate(coords)]
        else:
            tips={2,3,6,7}
            new=[(x-(extension if i in tips else 0)+extension/2,y) for i,(x,y) in enumerate(coords)]
        set_coords(font,name,new)

    # Preserve the upstream choice of hhea / typographic layout model, but add
    # the same 96+96 units in all models, including Windows ascent/descent.
    pad_above=PARAMETERS['vertical_padding_above']
    pad_below=PARAMETERS['vertical_padding_below']
    font['hhea'].ascent+=pad_above
    font['hhea'].descent-=pad_below
    font['OS/2'].sTypoAscender+=pad_above
    font['OS/2'].sTypoDescender-=pad_below
    font['OS/2'].usWinAscent+=pad_above
    font['OS/2'].usWinDescent+=pad_below
    extend_prompt_frame(font)
    powerline=add_powerline(font,bold=bold)
    label_revision(font)
    add_tilde_license(font,ofl)
    font['head'].modified=3878236803
    font.recalcTimestamp=False
    target=ROOT/'build'/'masters'/source.name
    target.parent.mkdir(parents=True,exist_ok=True)
    font.save(target)
    after={name:describe_glyph(font,name) for name in sorted(TRACKED_GLYPHS)}
    result={'style':style,'source':source.name,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'file':str(target.relative_to(ROOT)),'output_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
        'size_bytes':target.stat().st_size,'metrics_before':original_metrics,'metrics_after':metrics(font),
        'glyphs_before':before,'glyphs_after':after,'preserved_component_bases':redirects,
        'character_count':len(font.getBestCmap()),'glyph_count':len(font.getGlyphOrder()),
        'powerline':powerline,
        'tilde':{'data':TILDE_SOURCE.as_posix(),**tilde}}
    font.close()
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir',type=Path,default=ROOT/'upstream')
    args=parser.parse_args()
    sources=args.source_dir
    if not (sources/'DejaVuSansMono.ttf').exists():
        sources=Path('/usr/share/fonts/truetype/dejavu')
    tilde_source=json.loads((ROOT/TILDE_SOURCE).read_text(encoding='utf-8'))
    ofl=(ROOT/'OFL.txt').read_text(encoding='utf-8').strip()
    result=[]
    for style,filename,bold in STYLES:
        item=customize(sources/filename,style,bold,tilde_source,ofl)
        result.append(item)
        print(json.dumps({'style':style,'file':item['file'],'bytes':item['size_bytes'],'metrics':item['metrics_after']}))
    (ROOT/'qa').mkdir(exist_ok=True)
    report={'family':FAMILY,'custom_version':REVISION,'base_version':'DejaVu 2.37',
        'parameters':PARAMETERS,'styles':result}
    (ROOT/'qa'/'changes.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
