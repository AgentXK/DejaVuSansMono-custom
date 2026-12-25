"""Shared letterforms and spacing for the oblique DejaVu masters."""

from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

from code_glyphs import _remap, _replace


# Apply adjustments to the actual bases, not separately to each translation,
# script alias, or marked form. These lists refer to the bundled 2.37 masters.
_STEMS = 'µþƿβϻϼթիխք'
_HOOKS = 'Ƒƴƺƽɟʄʆʒϝ'
_BOLD_HOOKS = 'ƒȜɠɲʃʝ'
_BOLD_STEMS = 'ƥɸρχբը'


def oblique_letters(bold):
    return (_STEMS + _HOOKS + 'ƝДдȷḐḒḨḩ{}' +
            (_BOLD_STEMS + _BOLD_HOOKS + 'X' if bold else ''))


def _descenders(font, cmap, bold):
    """Leave the full-width underscore continuous, including in repeated ___."""
    glyf = font['glyf']
    # The dotless j has the same body as j, including its exact curve flags.
    j = glyf['j']
    _remap(font, 'dotlessj', j.coordinates[:j.endPtsOfContours[0]+1])

    # Move straight stems as a unit. Share the correction between the bearings,
    # slant and width, rather than bending the foot at the baseline.
    for ch in _STEMS + (_BOLD_STEMS if bold else ''):
        name = cmap[ord(ch)]
        g = glyf[name]
        left = min(x for x,y in g.coordinates if y < 0)
        gap = 72 if ch in 'µβρ' else 52
        shift = gap-left
        slope = min(.035, shift/(g.yMax-g.yMin)*.48)
        right = max(x-slope*(y-g.yMin) for x,y in g.coordinates)
        width = min(1, (max(1180, g.xMax-18)-gap)/(right-left))
        def stem(x,y):
            pos = gap+(x-left-slope*(y-g.yMin))*width
            # Give the small exit stroke room before an oblique A or X.
            if ch == 'µ':
                pos -= .32*max(0,pos-972)*min(1,max(0,(350-y)/170))
            return pos,y
        _remap(font, name, [stem(x,y) for x,y in g.coordinates])

    # Shorten projecting hooks most at the free end and leave the upper
    # stroke and the crown of the bowl alone. Use the oblique's stem axis.
    for ch in _HOOKS + (_BOLD_HOOKS if bold else ''):
        name = cmap[ord(ch)]
        g = glyf[name]
        left = min(x for x,y in g.coordinates if y < 0)
        def tuck(x,y):
            along = max(0, x-left-.19*(y-g.yMin))
            falloff = max(0, 1-along/760) * min(1, max(0, (850-y)/920))
            pos = x+(60-left)*falloff
            # Retain the hook beyond the x-height without crowding its
            # neighbour. In F and hooked g, only trim the horizontal tip.
            if ch in 'ƴȜ':
                pos -= max(0,pos-170)*(g.xMax-1188)/(g.xMax-170)
            elif ch == 'Ƒ' and y > 1200:
                pos -= max(0,pos-850)*(g.xMax-1230)/(g.xMax-850)
            elif ch == 'ɠ' and y > 1200:
                pos -= .62*max(0,pos-1140)
            return pos, y
        _remap(font, name, [tuck(x,y) for x,y in g.coordinates])

    # These wide capitals and the Cyrillic small de have very little spare
    # width at either corner. Recover space mainly between the stems.
    for ch in 'Дд':
        name = cmap[ord(ch)]
        g = glyf[name]
        dx = 48-min(x for x,y in g.coordinates)
        slope = min(.049, dx*.48/(g.yMax-g.yMin))
        def balance(x,y):
            u = x-.19*y
            centre = max(0, min(1, (u-150)/640))
            pos = x+dx*(1-.62*centre)-slope*(y-g.yMin)
            if y < 360:
                pos -= max(0,u-665)*.13
            return pos, y
        _remap(font, name, [balance(x,y) for x,y in g.coordinates])

    # N with a left hook has no spare width on either side. Balance the
    # two uprights explicitly, then taper the hook to its short terminal.
    n_hook = ([(415,0),(375,-257),(281,-338),(190,-426),(87,-426),
               (48,-426),(81,-201),(98,-201),(134,-201),(156,-158),
               (173,-136),(190,0),(415,1493),(712,1493),(854,425),
               (1015,1493),(1240,1493),(1015,0),(718,0),(576,1068),(415,0)]
              if bold else
              [(474,1493),(700,1493),(870,264),(1055,1493),(1225,1493),
               (1000,0),(774,0),(604,1229),(416,-20),(386,-215),
               (302,-320),(215,-426),(75,-426),(48,-426),(71,-270),
               (148,-270),(195,-208),(227,-146),(246,-20)])
    _remap(font, cmap[ord('Ɲ')], n_hook)

    if bold:
        # Pull in both ends of the rising diagonal; retain the weight normal
        # to the stroke and the centre of the crossing. RX, KX, kX.
        dx = (0,0,10,58,80,10,0,0,8,-34,-48,10)
        _remap(font, 'X', [(x+d,y) for (x,y),d in zip(glyf['X'].coordinates,dx,strict=True)])

    for ch in '{}':
        name = cmap[ord(ch)]
        g = glyf[name]
        dx = 1233-72-g.xMax if ch == '{' else 72-g.xMin
        _remap(font, name, [(x+dx,y) for x,y in g.coordinates])


def _cedilla(font, cmap, bold):
    """Short return under a left stem. Keep the top attached to the stem."""
    pen = TTGlyphPen(None)
    width, bottom = (141,-401) if bold else (119,-395)
    # At y=0 the left edge of the attachment is the horizontal origin.
    pen.moveTo((0,0))
    pen.lineTo((width,0))
    pen.qCurveTo((width+126,-88), (width+126,-188))
    pen.qCurveTo((width+126,bottom), (70,bottom))
    pen.qCurveTo((14,bottom), (-38,bottom+20))
    pen.lineTo((-12,-226 if bold else -244))
    pen.qCurveTo((31,-257 if bold else -273), (74,-257 if bold else -273))
    pen.qCurveTo((123,-257 if bold else -273), (123,-185))
    pen.qCurveTo((123,-98), (0,0))
    pen.closePath()
    glyf = font['glyf']
    name = 'cedilla.leftstem'
    glyph = pen.glyph()
    glyph.recalcBounds(glyf)
    glyf[name] = glyph
    font['hmtx'][name] = (1233,glyph.xMin)
    for ch,x in zip('ḐḨḩ', (178,110,156) if bold else (154,92,118)):
        part = next(c for c in glyf[cmap[ord(ch)]].components if c.glyphName == 'uni0327')
        part.glyphName, part.x = name,x
    below = next(c for c in glyf[cmap[ord('Ḓ')]].components if c.glyphName == 'uni032D')
    below.x = 68


def _modifier_ou(font, cmap, bold, italic):
    """U+1D3D, a superscript OU with an open crown and a round lower bowl."""
    # Use the other superscript capitals' baseline, overshoot and stem slant.
    # Only the original Oblique maps the codepoint, to a blank glyph.
    pen = TTGlyphPen(None)
    radius, stem, bar = (328,166,124) if bold else (306,123,93)
    waist = 1154
    def p(x,y):
        return 616+x+(.194*(y-1086) if italic else 0), y

    cap = radius-30
    pen.moveTo(p(-cap,1504))
    pen.lineTo(p(stem-cap,1504))
    pen.qCurveTo(p(stem-cap,waist+bar/2),p(0,waist+bar/2))
    pen.qCurveTo(p(cap-stem,waist+bar/2),p(cap-stem,1504))
    pen.lineTo(p(cap,1504))
    pen.qCurveTo(p(cap,1238),p(radius*.57,waist))
    pen.qCurveTo(p(radius,1100),p(radius,906))
    pen.qCurveTo(p(radius,652),p(0,652))
    pen.qCurveTo(p(-radius,652),p(-radius,906))
    pen.qCurveTo(p(-radius,1100),p(-radius*.57,waist))
    pen.qCurveTo(p(-cap,1238),p(-cap,1504))
    pen.closePath()
    inside = radius-stem
    y1, y2 = 652+bar, waist-bar/2
    pen.moveTo(p(0,y1))
    for sign in (1,-1):
        pen.qCurveTo(p(sign*inside,y1 if sign>0 else y2),p(sign*inside,(y1+y2)/2))
        pen.qCurveTo(p(sign*inside,y2 if sign>0 else y1),p(0,y2 if sign>0 else y1))
    pen.closePath()
    cp = 0x1D3D
    if cp not in cmap:
        for table in font['cmap'].tables:
            if table.isUnicode() and table.format != 14:
                table.cmap[cp] = 'uni1D3D'
        font['hmtx'][cmap[cp]] = (1233,0)
    _replace(font,cmap[cp],pen.glyph())


def refine_letters(font, bold, italic):
    cmap = font.getBestCmap()
    if italic:
        _descenders(font, cmap, bold)
        _cedilla(font, cmap, bold)
    # Rotate the finished shapes around the centre of the x-height. The
    # descender becomes an ascender and the oblique slant is preserved.
    glyf = font['glyf']
    for source,target in (('w','ʍ'),('y','ʎ')):
        pen = TTGlyphPen(None)
        glyf[source].draw(TransformPen(pen,(-1,0,0,-1,1233,glyf['x'].yMax)),glyf)
        turned = pen.glyph()
        if italic and target == 'ʍ':
            # The right foot now faces the projecting lower left of X.
            # Move both edges together to retain the diagonal's weight.
            for i in (0,1):
                x,y = turned.coordinates[i]
                turned.coordinates[i] = (x-(28 if bold else 72),y)
        _replace(font,cmap[ord(target)],turned)
    _modifier_ou(font, cmap, bold, italic)
