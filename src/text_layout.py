"""Cell geometry, symbol coverage and mark attachment in the four masters."""

from copy import deepcopy
from unicodedata import category, combining
from fontTools.misc.roundTools import otRound
from fontTools.otlLib import builder
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

from code_glyphs import _remap


BALLOT_BOXES = '☐☑☒'


def fit_ballot_boxes(font):
    """Give all three states the same square frame and keep the original marks."""
    cmap = font.getBestCmap()
    # Keep the tiny corner bevels of the source. The inset at the bottom
    # leaves room for the left foot of a following oblique X or A.
    frame = [(124,1025),(1109,1025),(1113,1021),(1113,36),
             (1109,32),(124,32),(120,36),(120,1021),
             (195,950),(195,107),(1038,107),(1038,950)]
    for ch in BALLOT_BOXES:
        name = cmap[ord(ch)]
        g = font['glyf'][name]
        if list(g.endPtsOfContours[:2]) != [7,11]:
            raise ValueError(f'Unexpected ballot box contours in {name}')
        mark = g.coordinates[12:]
        points = frame.copy()
        if mark:
            xs,ys = zip(*mark)
            dx = otRound((1233-min(xs)-max(xs))/2)
            dy = otRound((1057-min(ys)-max(ys))/2)
            points.extend((x+dx,y+dy) for x,y in mark)
        _remap(font,name,points)


def add_status_symbols(font, source):
    """Fill gaps in Miscellaneous Symbols and Dingbats from the same weight."""
    cmap = font.getBestCmap()
    added = {}
    with TTFont(source) as upright:
        src = upright.getBestCmap()
        order = list(font.getGlyphOrder())
        for cp in range(0x2600, 0x27C0):
            if cp in cmap or cp not in src:
                continue
            name = src[cp]
            if name in order:
                raise ValueError(f'Unexpected donor name collision: {name}')
            glyph = deepcopy(upright['glyf'][name])
            glyph.removeHinting()
            if glyph.isComposite():
                for part in glyph.components:
                    if part.glyphName not in added.values():
                        raise ValueError(f'Unexpected dependency for {name}')
                    part.flags &= ~0x0004
            font['glyf'][name] = glyph
            font['hmtx'][name] = upright['hmtx'][name]
            order.append(name)
            added[cp] = name
        font.setGlyphOrder(order)
        for table in font['cmap'].tables:
            if table.isUnicode() and table.format != 14:
                table.cmap.update(added)
        # Match the donor's OS/2 coverage for both Unicode blocks only.
        font['OS/2'].ulUnicodeRange2 |= upright['OS/2'].ulUnicodeRange2 & (3 << (46-32))
    return added


def fit_blocks(font, bleed):
    """Join adjacent rows without stretching the fractional steps or the stipple."""
    cmap, glyf = font.getBestCmap(), font['glyf']
    bottom, top = font['hhea'].descent, font['hhea'].ascent
    step = (top-bottom)/8
    levels = {-512: bottom-bleed, 1920: top+bleed, 1921: top+bleed}
    for k,y in enumerate((-193,106,405,704,1004,1303,1602),1):
        levels[y] = otRound(bottom+k*step)
    for cp in range(0x2580,0x25A0):
        name = cmap[cp]
        g = glyf[name]
        if g.isComposite():
            # Top halves/quadrants and the top eighth translate a lower piece.
            for part in g.components:
                if part.y:
                    part.y = otRound(step*(7 if cp == 0x2594 else 4)) + bleed
        elif 0x2591 <= cp <= 0x2593:
            # Shading tiles use a whole pattern period, without extra bleed.
            scale = (top-bottom)/(g.yMax-g.yMin)
            _remap(font,name,[(x,bottom+(y-g.yMin)*scale) for x,y in g.coordinates])
        else:
            _remap(font,name,[(x,levels[y]) for x,y in g.coordinates])
    for cp in range(0x2580,0x25A0):
        glyf[cmap[cp]].recalcBounds(glyf)


def _feature(layout, tag, lookups, scripts):
    """Share the lookup list across the specified languages only."""
    entries = layout.FeatureList.FeatureRecord
    record = ot.FeatureRecord()
    record.FeatureTag = tag
    record.Feature = ot.Feature()
    record.Feature.FeatureParams = None
    record.Feature.LookupListIndex = lookups
    record.Feature.LookupCount = len(lookups)
    # Insert after other entries of the same tag, preserving existing indices.
    index = sum(item.FeatureTag <= tag for item in entries)
    entries.insert(index,record)
    layout.FeatureList.FeatureCount = len(entries)
    records = layout.ScriptList.ScriptRecord
    for script in sorted(set(scripts)-{r.ScriptTag for r in records}):
        r = ot.ScriptRecord()
        r.ScriptTag = script
        r.Script = ot.Script()
        r.Script.LangSysRecord = []
        r.Script.LangSysCount = 0
        lang = r.Script.DefaultLangSys = ot.LangSys()
        lang.LookupOrder,lang.ReqFeatureIndex,lang.FeatureIndex = None,0xFFFF,[]
        records.append(r)
    records.sort(key=lambda r:r.ScriptTag)
    layout.ScriptList.ScriptCount = len(records)
    for r in records:
        for lang in [r.Script.DefaultLangSys]+[v.LangSys for v in r.Script.LangSysRecord]:
            if not lang:
                continue
            if lang.ReqFeatureIndex != 0xFFFF and lang.ReqFeatureIndex >= index:
                lang.ReqFeatureIndex += 1
            ids = [i+(i>=index) for i in lang.FeatureIndex]
            if r.ScriptTag in scripts:
                ids.append(index)
            lang.FeatureIndex = sorted(ids)
            lang.FeatureCount = len(ids)


def attach_marks(font, italic):
    """Complete U+0300..036F mark positioning without changing cell advances."""
    cmap = font.getBestCmap()
    classes = font['GDEF'].table.GlyphClassDef.classDefs
    layout = font['GPOS'].table
    lookups = layout.LookupList.Lookup
    reverse = font.getReverseGlyphMap()
    anchor = builder.buildAnchor
    marks = {}
    # The outlines already sit at the appropriate height for a lowercase x.
    # Through-strokes and whole-cell lines keep their horizontal cell origin.
    for cp in range(0x300,0x370):
        if cp not in cmap:
            continue
        name = cmap[cp]
        classes[name] = 3
        cc = combining(chr(cp))
        if cp in (0x332,0x333) or cc == 1:
            marks[name] = (2,anchor(616,0))
        elif cc in (202,220):
            marks[name] = (1,anchor(616,0))
        else:
            marks[name] = (0,anchor(616,1120))

    def offset(dy):
        return otRound(.194*dy) if italic else 0

    bases = {}
    for cp,name in cmap.items():
        if not (cp < 0x530 or 0x1D00 <= cp < 0x2000 or 0x2100 <= cp < 0x2300):
            continue
        if category(chr(cp))[0] not in 'LNSP' or classes.get(name) == 3:
            continue
        g = font['glyf'][name]
        if not g.numberOfContours:
            continue
        top = max(1120,g.yMax)
        if top <= 1152:
            top = 1120
        elif 1493 <= top <= 1524:
            top = 1493
        low = min(0,g.yMin) if g.yMin < -48 else 0
        bases[name] = {0:anchor(616+offset(top-1120),top),
                       1:anchor(616+offset(low),low),2:anchor(616,0)}

    tables = builder.buildMarkBasePos(marks,bases,reverse)
    # GDEF already gives nonspacing marks zero advance during shaping.
    # Subtracting another cell pushes a second accent left in CoreText.
    stack = builder.MarkMarkPosBuilder(font,None)
    for cp,name in cmap.items():
        if name not in marks or combining(chr(cp)) not in (220,230,232):
            continue
        g = font['glyf'][name]
        above = marks[name][0] == 0
        group = 'above' if above else 'below'
        base = 1120 if above else 0
        near = g.yMin if above else g.yMax
        far = g.yMax+72 if above else g.yMin-72
        stack.marks[name] = (group,anchor(616+offset(near-base),near))
        stack.baseMarks[name] = {group:anchor(616+offset(far-base),far)}
    scripts = ('DFLT','latn','grek','cyrl')
    if italic:
        # These faces originally only provide mark positioning for Lao.
        first = len(lookups)
        lookups.extend([builder.buildLookup(tables),stack.build()])
        _feature(layout,'mark',[first],scripts)
        stack_index = first+1
    else:
        # Existing Latin anchors (including asymmetric attachments) take
        # precedence. New subtables handle missing base/mark combinations.
        mark, adjust = lookups[6:8]
        if (mark.LookupType,adjust.LookupType) != (4,1):
            raise ValueError('Unexpected DejaVu 2.37 mark lookups')
        mark.SubTable.extend(tables)
        mark.SubTableCount = len(mark.SubTable)
        feature = layout.FeatureList.FeatureRecord[1].Feature
        if feature.LookupListIndex != [6,7]:
            raise ValueError('Unexpected DejaVu Latin mark feature')
        feature.LookupListIndex = [6]
        feature.LookupCount = 1
        stack_index = 7
        lookups[stack_index] = stack.build()
        default = next(r.Script.DefaultLangSys for r in layout.ScriptList.ScriptRecord
                       if r.ScriptTag == 'DFLT')
        default.FeatureIndex = [1]
        default.FeatureCount = 1
    _feature(layout,'mkmk',[stack_index],scripts)
    layout.LookupList.LookupCount = len(lookups)
