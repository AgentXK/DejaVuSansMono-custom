"""Companion forms for the edited ASCII glyphs and relation signs."""

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib.tables._g_l_y_f import flagOverlapSimple

from code_glyphs import _polygon, _remap, _replace

HYPHENS = '\u00ad‐'
DASHES = '‒–—―'
BRACKETS = '⌈⌉⌊⌋⁅⁆⟦⟧'
RELATIONS = '≦≧≨≩≮≯≰≱≲≳≴≵≶≷≸≹⋚⋛⋜⋝⋦⋧'
MEMBERSHIP = '∈∉∊∋∌∍'
SYMBOLS = HYPHENS + DASHES + BRACKETS + RELATIONS + MEMBERSHIP + '¦‗‾∀∆∇'


def _bars(font, cmap, bold):
    glyf = font['glyf']
    for ch in HYPHENS:
        _remap(font,cmap[ord(ch)],glyf['hyphen'].coordinates)
    # En and em dashes in the mono design both span the full advance.
    # Retain the cut angle at each joint, including in runs of dashes.
    g = glyf['hyphen']
    slope = (g.coordinates[0][0]-g.coordinates[3][0])/2
    for ch in DASHES:
        _remap(font,cmap[ord(ch)],[(slope,g.yMax),(1233+slope,g.yMax),
                                    (1233-slope,g.yMin),(-slope,g.yMin)])

    for ch in '¦‗‾':
        pen = TTGlyphPen(None)
        if ch == '¦':
            bar = glyf['bar']
            left,right = bar.xMin,bar.xMax
            mid = (bar.yMax+bar.yMin)/2
            half = 169 if bold else 152
            segments = [(bar.yMin,mid-half),(mid+half,bar.yMax)]
        else:
            left,right = 0,1233
            thickness = 160 if bold else 133
            segments = [(-483,-483+thickness),(-38-thickness,-38)]
            if ch == '‾':
                # Above the oblique acute and double acute, including ẃӳ.
                segments = [(1696,1696+g.yMax-g.yMin)]
        for low,high in segments:
            _polygon(pen,[(left,low),(left,high),(right,high),(right,low)])
        _replace(font,cmap[ord(ch)],pen.glyph())


def _brackets(font, cmap, bold, italic):
    # Build each floor, ceiling and quill from the corresponding square
    # bracket. Its outside stem, arm tip and inside corners should match.
    for i,ch in enumerate('⌈⌉⌊⌋⁅⁆'):
        right = i%2
        g = font['glyf'][cmap[ord('[]'[right])]]
        points = list(g.coordinates)
        if right:
            start = points.index(max((p for p in points if p[1]==g.yMax)))
            points = [points[(start-j)%8] for j in range(8)]
        a,b,c,d,e,f,h,k = points
        def stem(y):
            return d[0]+(e[0]-d[0])*(y-d[1])/(e[1]-d[1])
        if ch in '⌈⌉':
            points = [a,b,c,d,(stem(k[1]),k[1]),k]
        elif ch in '⌊⌋':
            points = [a,(stem(a[1]),a[1]),e,f,h,k]
        else:
            half = (a[1]-c[1])/2
            u,v = 643+half,643-half
            reach = (c[0]-d[0])*.86
            points = [a,b,c,d,(stem(u),u),(stem(u)+reach,u),
                      (stem(v)+reach,v),(stem(v),v),e,f,h,k]
        pen = TTGlyphPen(None)
        _polygon(pen,points[::-1] if right else points)
        _replace(font,cmap[ord(ch)],pen.glyph())

    # Two vertical stems need room for the counter even in the bold face.
    for ch in '⟦⟧':
        pen = TTGlyphPen(None)
        w = 137 if bold else 109
        span = 684 if bold else 646
        slit = 154 if bold else 170
        shear = .194 if italic else 0
        def ring(path):
            pts = [(616-span/2+x,y) for x,y in path]
            if ch == '⟧':
                pts = [(1233-x,y) for x,y in reversed(pts)]
            _polygon(pen,[(x+shear*(y-643),y) for x,y in pts])
        wall = 2*w+slit
        ring([(0,1556),(span,1556),(span,1556-w),(wall,1556-w),
              (wall,w-270),(span,w-270),(span,-270),(0,-270)])
        ring([(w,1556-w),(w,w-270),(w+slit,w-270),(w+slit,1556-w)])
        _replace(font,cmap[ord(ch)],pen.glyph())


def _relations(font, cmap, bold, italic):
    """Construct paired signs from the same chevron, bars, wave and slash."""
    glyf = font['glyf']
    axis = 643 if bold else 642
    def get(ch):
        return glyf[cmap[ord(ch)]]

    for ch in RELATIONS:
        pen = TTGlyphPen(None)
        greater = ch in '≧≩≯≱≳≵≷≹⋛⋝⋧'
        mate = '≥' if greater else '≤'
        weight = 209 if bold else 162
        gap = 132 if bold else 152
        # Use the original straight and curved segments of the primary
        # relations, keeping both strokes of the diagonal optically equal.
        def sign(source, low, high, first=False):
            g = get(source)
            last = g.endPtsOfContours[0] if first else g.endPtsOfContours[-1]
            points = g.coordinates[:last+1]
            bottom = min(y for _,y in points)
            height = max(y for _,y in points)-bottom
            def fit(x,y):
                v = low+(high-low)*(y-bottom)/height
                if italic:
                    if x < 160 and v > 1110:
                        x = max(x,160)
                    if x > 1070 and v < 155:
                        x = 1070
                return x,v
            _polygon(pen,[fit(x,y) for x,y in points])

        def line(y):
            left,right = (78,1012 if bold else 1064) if italic else (88,1145)
            run = weight*.194 if italic else 0
            _polygon(pen,[(left,y),(left+run,y+weight),(right+run,y+weight),(right,y)])

        def wave(y):
            # Keep quadratic tangencies of the mathematical tilde. U+007E
            # is a different, taller character used for text and code.
            g = get('∼')
            g.draw(TransformPen(pen,(1,0,0,1,0,y-g.yMin)),glyf)

        def slash(y,half,run):
            t = 92 if bold else 76
            _polygon(pen,[(616-run-t,y-half+32),(616+run-t,y+half),
                          (616+run+t,y+half-32),(616-run+t,y-half)])

        if ch in '≮≯':
            get('>' if greater else '<').draw(pen,glyf)
            slash(axis,695,243)
        elif ch in '≰≱':
            get(mate).draw(pen,glyf)
            slash(axis,812,273)
        elif ch in '⋜⋝':
            g = get('≤' if greater else '≥')
            _polygon(pen,[(1233-x,2*axis-y) for x,y in g.coordinates[:g.endPtsOfContours[0]+1]])
            _polygon(pen,[(1233-x,2*axis-y) for x,y in g.coordinates[g.endPtsOfContours[0]+1:]])
        elif ch in '≦≧≨≩':
            half = 800 if bold else 746
            low = axis-half
            line(low)
            line(low+weight+gap)
            sign(mate,low+2*(weight+gap),axis+half,True)
            if ch in '≨≩':
                slash(low+weight+gap/2,weight+gap/2+112,271)
        elif ch in '≲≳≴≵⋦⋧':
            wh = get('∼').yMax-get('∼').yMin
            half = 691 if bold else 647
            low = axis-half
            wave(low)
            sign(mate,low+wh+gap,axis+half,True)
            if ch in '≴≵':
                slash(axis,half+158,259)
            if ch in '⋦⋧':
                slash(low+wh/2,wh/2+120,235)
        else:
            stacked = ch in '⋚⋛'
            half = (949 if bold else 878) if stacked else (846 if bold else 790)
            space = gap+weight/2 if stacked else gap/2
            sign(mate,axis+space,axis+half,True)
            sign('≤' if greater else '≥',axis-half,axis-space,True)
            if stacked:
                line(axis-weight/2)
            elif ch in '≸≹':
                slash(axis,half+119,308)
        result = pen.glyph()
        if ch in '≨≩≮≯≰≱≴≵≸≹⋦⋧':
            # The slash and the sign use the same winding and form a union.
            result.flags[0] |= flagOverlapSimple
        _replace(font,cmap[ord(ch)],result)


def _sets(font,cmap,bold):
    """Align both sizes of the set membership signs without closing their bowls."""
    axis = 643 if bold else 642
    glyf = font['glyf']
    # Measure both original sizes before editing either reference glyph.
    zones = {}
    for small,ref in enumerate('∈∊'):
        g = glyf[cmap[ord(ref)]]
        zones[small] = (g.yMax-g.yMin)/2, (g.yMax+g.yMin)/2
    for ch in MEMBERSHIP:
        name = cmap[ord(ch)]
        g = glyf[name]
        small = ch in '∊∍'
        half,centre = zones[small]
        thickness = 238 if bold else 170
        width = (824 if small else 888) + 20*bold
        def height(y):
            # Keep the crossbar and outer stroke weights. Take the height
            # correction out of the white space on either side of the bar.
            v = y-centre
            if small:
                return axis+v
            factor = max(0,min(1,(abs(v)-thickness/2)/(half-1.5*thickness)))
            delta = (half-axis)*factor
            return axis+v+(delta if v<0 else -delta)
        mid = (g.xMin+g.xMax)/2
        _remap(font,name,[(616+(x-mid)*width/(g.xMax-g.xMin),height(y)) for x,y in g.coordinates])

    # Preserve cap heights and keep both ends clear of italic neighbours.
    for ch in '∀∆∇':
        name = cmap[ord(ch)]
        g = glyf[name]
        width = 946 if ch == '∀' else 976
        sx = width/(g.xMax-g.xMin)
        cx = (g.xMax+g.xMin)/2
        _remap(font,name,[(616+(x-cx)*sx,y) for x,y in g.coordinates])


def refine_symbols(font, bold, italic):
    cmap = font.getBestCmap()
    _bars(font,cmap,bold)
    _brackets(font,cmap,bold,italic)
    _relations(font,cmap,bold,italic)
    _sets(font,cmap,bold)


def punctuation_characters(italic):
    return ',;‚' + ('.:…\'"“”„‟' if italic else '')


def refine_punctuation(font, bold, italic):
    """Share the comma, align the colon dots and leave room for italic neighbours."""
    cmap, glyf = font.getBestCmap(), font['glyf']
    def name(ch):
        return cmap[ord(ch)]

    # In the uprights the math ellipsis reuses the baseline ellipsis. Give
    # it its own points to fit to the plus axis without moving the baseline.
    middle = name('⋯')
    if glyf[middle].isComposite():
        xy, ends, _ = glyf[middle].getCoordinates(glyf)
        pen = TTGlyphPen(None)
        start = 0
        for end in ends:
            _polygon(pen,xy[start:end+1])
            start = end+1
        _replace(font,middle,pen.glyph())

    height = 367 if bold else 305
    width = 333 if bold else 252
    slope = .194 if italic else 0
    # Match the weight of the period. Preserve the taper of the DejaVu tail.
    centre = 616 if not italic else 523
    def place(x,y):
        return (centre+x+slope*(y-height/2),y)
    half = width/2
    comma = [place(x,y) for x,y in [(-half,height),(half,height),(half,96),
             (half-197,-287),(-half-99,-287),(-half,96)]]
    for ch in ',‚;':
        pen = TTGlyphPen(None)
        _polygon(pen,comma)
        if ch == ';':
            _polygon(pen,[place(x,y) for x,y in [(-half,1063),(half,1063),
                          (half,1063-height),(-half,1063-height)]])
        _replace(font,name(ch),pen.glyph())
    if not italic:
        return

    for ch in '.:…':
        pen = TTGlyphPen(None)
        dots = [(centre,0,width)]
        if ch == ':':
            dots.append((centre+slope*(1063-height),1063-height,width))
        if ch == '…':
            # A row of three sloped dots needs more space on its left.
            step = 374 if bold else 388
            dots = [(570+i*step,0,274 if bold else 242) for i in (-1,0,1)]
        for cx,bottom,w in dots:
            _polygon(pen,[(cx+dx+.194*(y-height/2),bottom+y)
                          for dx,y in [(-w/2,height),(w/2,height),(w/2,0),(-w/2,0)]])
        _replace(font,name(ch),pen.glyph())

    for ch in "'\"":
        g = glyf[name(ch)]
        mid = (g.yMax+g.yMin)/2
        _remap(font,name(ch),[(x+66+slope*(y-mid),y) for x,y in g.coordinates])
    # Keep the paired quote shapes, placing the two high forms at the
    # same optical centre and moving the low pair back into its own cell.
    for ch in '“”‟„':
        g = glyf[name(ch)]
        cx = (g.xMin+g.xMax)/2
        anchor = 574 if ch == '„' else (662 if bold else 686)
        _remap(font,name(ch),[(x+anchor-cx,y) for x,y in g.coordinates])
