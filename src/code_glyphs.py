"""Code typography for the four 2048 UPM DejaVu Sans Mono masters."""

from math import asin, cos, hypot, pi, sin, sqrt

from fontTools.misc.roundTools import otRound
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.ttLib.tables.ttProgram import Program


# Both families use the same compass order.
SINGLE = '→↗↑↖←↙↓↘↔↕'
DOUBLE = '⇒⇗⇑⇖⇐⇙⇓⇘⇔⇕'
KEYS = '⌘⌥⌃⇧'
BARRED = '↦↥↤↧'
DASHED = '⇢⇡⇠⇣'
HARPOONS = '⇀↿↽⇂⇁↾↼⇃'
LONG = '⟶⟵⟷'
HORIZONTAL = '↚↛↜↝↞↠↢↣↭↮⇍⇎⇏⇚⇛⇜⇝⇴⇷⇸⇹⇺⇻⇼⇽⇾⇿'
PARALLEL = '⇄⇆⇇⇉⇋⇌⇶'
MATH_ARROWS = '←→↔⇐⇒⇔↦↤⇢⇠⇥⇤⇀↽⇁↼' + LONG + HORIZONTAL + PARALLEL
ARROWS = ''.join(chr(cp) for cp in range(0x2190,0x2200)) + LONG
KEY_COMPANIONS = '⌄⌫⌦⌧⎋⏏⏎'

# Each tuple gives (length, head span, head depth) in DejaVu design units.
# Allow a little overshoot beyond the plus sign (1058 / 1100 units tall).
# Shorter wings leave more of the shaft visible between opposing tips.
# For diagonals use (bounding box width, horizontal leg).
ARROW_SIZES = {
    'horizontal': ((1080, 1096, 540), (1112, 1112, 540)),
    'vertical': ((1400, 1080, 540), (1410, 1112, 540)),
    'horizontal_both': ((1120, 800, 388), (1128, 816, 376)),
    'vertical_both': ((1400, 848, 424), (1410, 864, 424)),
    'diagonal': ((1000, 752), (1032, 776)),
}


def _polygon(pen, points):
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()


def _replace(font, name, glyph):
    glyph.recalcBounds(font['glyf'])
    font['glyf'][name] = glyph
    font['hmtx'][name] = (font['hmtx'][name][0], glyph.xMin)


def _remap(font, name, xy):
    """Keep curve flags and endpoints but drop hints for displaced points."""
    g = font['glyf'][name]
    g.coordinates = GlyphCoordinates([(otRound(x), otRound(y)) for x, y in xy])
    g.program = Program()
    g.program.fromBytecode(b'')
    _replace(font, name, g)


def _letters(font, bold, italic, params):
    # In all four sources both W shapes have the same 13-point topology.
    # Balance the two inner wedges around the centre stroke. Give the
    # obliques a little more clearance where their top corners project.
    for name in 'Ww':
        coords = font['glyf'][name].coordinates
        inset = params['w_top_inset'] + (12 if italic else 0)
        inner = inset - (20 if bold else 12)
        notch = 15 if bold else 8
        offsets = (inset, inner, 9, notch, -notch, -9, -inner, -inset,
                   -15, -7, 0, 7, 15)
        shift = (20 if name == 'W' else 44) if italic else 0
        shape = [(x+dx-shift, y) for (x,y), dx in zip(coords, offsets, strict=True)]
        if not italic:
            # Round mirrored points together. The old bold W had uneven
            # inner diagonals and a noticeably smaller right counter.
            for i,j in ((0,7),(1,6),(2,5),(3,4),(8,12),(9,11)):
                left = otRound((shape[i][0]+1233-shape[j][0])/2)
                y = otRound((shape[i][1]+shape[j][1])/2)
                shape[i], shape[j] = (left,y), (1233-left,y)
        _remap(font, name, shape)
    if not italic:
        return

    # Set the stroke by its centreline, independent of the contour start point.
    run = params['oblique_backslash_run']
    half_width = 105 if bold else 88
    coords = font['glyf']['backslash'].coordinates
    edges = {y: min(x for x, level in coords if level == y) for _, y in coords}
    _remap(font, 'backslash', [
        (616.5 + (run/2 if y < 0 else -run/2) + (-half_width if x == edges[y] else half_width), y)
        for x, y in coords
    ])

    # The overhangs would intersect the preceding full-cell underscore. Taper
    # the adjustment along the curves of j and y, preserving their terminals.
    if bold:
        moves = {
            'y': {1: 8, 2: 55, 3: 109, 4: 186, 5: 186, 6: 136, 7: 77,
                  8: 17, 9: 5, 13: -14, 14: -36, 15: -60},
            'j': {6: 55, 7: 159, 8: 159, 9: 42, 10: 19},
        }
    else:
        moves = {
            'y': {4: 8, 5: 20, 6: 47, 7: 88, 8: 135, 9: 135, 10: 104,
                  11: 61, 12: 16, 17: -10, 18: -24, 19: -32},
            'j': {8: 30, 9: 92, 10: 92, 11: 30, 12: 12},
        }
    for name, delta in moves.items():
        coords = font['glyf'][name].coordinates
        _remap(font, name, [(x+delta.get(i, 0), y) for i, (x, y) in enumerate(coords)])
    # Maintain a straight stem and give the bowl breathing space before &/@.
    p = font['glyf']['p']
    width, slope = (.94, .032) if bold else (.97, .016)
    _remap(font, 'p', [(96+(x-p.xMin)*width-(y-p.yMin)*slope, y) for x,y in p.coordinates])


def operator_characters(bold, italic):
    # Upright bold slashes already have balanced bearings. The two oblique
    # backslashes are handled alongside the other slanted glyphs in _letters.
    chars = '`|≤≥±∓⋅∙'
    if italic or not bold:
        chars += '/'
    if not italic and not bold:
        chars += '\\'
    return chars


def _stacked_operator(ch, bold, italic):
    """Space the low bar separately from the upper sign, even in bold."""
    pen = TTGlyphPen(None)
    axis = 643 if bold else 642
    thickness = 238 if bold else 170
    bottom = 0 if bold else 56
    top = 2*axis-bottom
    gap = (132 if bold else 152) if ch in '≤≥' else (140 if bold else 170)
    base = bottom+thickness+gap
    # The left foot of italic X intrudes into the previous cell. Tuck
    # the lower bar towards the left and cut its ends at the stem slant.
    left, right, shear = 88, 1145, 0
    if italic:
        left, right, shear = (78, 1012, 46) if bold else (78, 1064, 33)
    bar = [(left,bottom), (left+shear,bottom+thickness),
           (right+shear,bottom+thickness), (right,bottom)]
    if ch in '≤≥':
        mid = (base+top)/2
        edge = 244 if bold else 183
        # A little more room for the upper arm of bold oblique k in k≥.
        outer = 132 if italic and bold else 88
        end = 1233-outer
        tip = outer + (318 if bold else 256)
        sign = [(end,base+edge), (end,base), (outer,mid-thickness/2),
                (outer,mid+thickness/2), (end,top), (end,top-edge), (tip,mid)]
        if ch == '≥':
            sign = [(1233-x,y) for x,y in reversed(sign)]
    else:
        mid = (base+top)/2
        low, high = mid-thickness/2, mid+thickness/2
        l, r = (498,735) if bold else (532,700)
        sign = [(r,top), (r,high), (1145,high), (1145,low),
                (r,low), (r,base), (l,base), (l,low),
                (88,low), (88,high), (l,high), (l,top)]
        if ch == '∓':
            sign = [(1233-x,2*axis-y) for x,y in sign]
            bar = [(1233-x,2*axis-y) for x,y in bar]
    _polygon(pen, sign)
    _polygon(pen, bar)
    return pen.glyph()


def _operators(font, cmap, bold, italic):
    for ch in operator_characters(bold, italic):
        name = cmap[ord(ch)]
        g = font['glyf'][name]
        dx = otRound((1233-g.xMin-g.xMax)/2)
        if ch in '≤≥±∓':
            _replace(font, name, _stacked_operator(ch, bold, italic))
        elif ch == '|':
            # Use the brace bottom for ASCII pipe. Box drawing uses U+2502.
            _remap(font, name, [(x, -334 if y == g.yMin else y) for x,y in g.coordinates])
        elif ch in '⋅∙':
            dy = otRound((643 if bold else 642)-(g.yMin+g.yMax)/2)
            if g.isComposite():
                # U+2219 uses the ordinary bullet as its component.
                for component in g.components:
                    component.y += dy
                _replace(font, name, g)
            else:
                _remap(font, name, [(x,y+dy) for x,y in g.coordinates])
        else:
            dy = 1493-g.yMax if ch == '`' else 0
            _remap(font, name, [(x+dx,y+dy) for x,y in g.coordinates])


def _arrow(index, double, bold, decoration=''):
    """Draw one right-facing polygon and rotate it into the required direction."""
    both = index >= 8
    angle = (index if not both else (index-8)*2) * pi/4
    diagonal = not both and index % 2 == 1
    vertical = index in (2, 6, 9)
    shaft = (224 if bold else 164) / 2
    stroke = 214 if bold else 152
    if both:
        shaft = 94 if bold else 72
        stroke = 174 if bold else 134
    if double:
        # Protect the space between the rails as well as the weight of
        # each individual rail at terminal sizes.
        gap = 80 if both else 84
        rail = (102 if bold else 92) if both else (116 if bold else 96)
        shaft = gap + rail
        stroke = (166 if bold else 128) if both else (188 if bold else 136)
    if diagonal:
        width, leg = ARROW_SIZES['diagonal'][bold]
        length = sqrt(2)*width - shaft
        depth = radius = leg/sqrt(2)
    else:
        kind = 'vertical' if vertical else 'horizontal'
        length, span, depth = ARROW_SIZES[kind + ('_both' if both else '')][bold]
        radius = span / 2

    if decoration:
        if decoration == 'long':
            # Preserve a visibly longer shaft without intruding into the
            # preceding and following cells as the 1433-unit source did.
            length = 1176
            radius = (355 if both else 423) + 8*bold
            depth = radius-22
        else:
            length = 1400 if vertical else 1104 + 16*bold
            if not vertical and decoration in ('from','to'):
                length = 1056
            radius = (476 if vertical else 464) + 12*bold
            depth = radius-24
            if decoration in ('from','to','dashed'):
                shaft = 100 if bold else 80
                stroke = 182 if bold else 148

    # Offset the two sloping sides perpendicularly, then intersect them with
    # the shaft. This keeps the stroke uniform at the junction and tip.
    end = length/2
    cut = 46 if bold else 36
    tip = end-2*shaft+cut if decoration == 'to' else end
    slope = depth / radius
    norm = hypot(1, slope)
    inside = tip - stroke * norm
    cap_x = tip - depth - stroke / norm
    cap_y = radius - stroke * slope / norm
    if both and not vertical:
        # Cut the inner ends along the existing diagonal. The outside tips
        # retain their span and reach without the wings pinching together.
        trim = max(0, 68 - cap_x)
        cap_x += trim
        cap_y -= trim/slope
    upper = [(inside - shaft*slope, shaft), (cap_x, cap_y), (tip-depth, radius)]
    head = upper + [(tip, 0)] + [(x, -y) for x, y in reversed(upper)]
    contours = []
    if both:
        contours.append(head + [(-x, -y) for x,y in head])
        if double:
            inner = inside - gap*slope
            contours.append([(inside,0), (inner,gap), (-inner,gap), (-inside,0),
                             (-inner,-gap), (inner,-gap)])
    elif decoration == 'from':
        start = 2*shaft-end
        contours.append([(start,shaft)] + head + [(start,-shaft),
            (start,-radius),(-end,-radius),(-end,radius),(start,radius)])
    elif decoration == 'to':
        # Join the tip to a full bar instead of abutting two contours.
        x = tip-cut
        contours.append([(-end,shaft)] + upper + [(x,cut/slope),(x,radius),
            (end,radius),(end,-radius),(x,-radius),(x,-cut/slope)] +
            head[-3:] + [(-end,-shaft)])
    elif decoration == 'dashed':
        gap = 154 if vertical else 126
        dash = (upper[0][0]+end-2*gap)/3
        for k in range(3):
            start = -end+k*(dash+gap)
            middle = head if k==2 else [(start+dash,shaft),(start+dash,-shaft)]
            contours.append([(start,shaft)] + middle + [(start,-shaft)])
    elif decoration in ('upper','lower'):
        path = [(-end,shaft)] + upper + [(end,0),(end,-shaft),(-end,-shaft)]
        if decoration == 'lower':
            path = [(x,-y) for x,y in reversed(path)]
        contours.append(path)
    else:
        path = [(-tip,shaft)] + head + [(-tip,-shaft)]
        if double:
            inner = inside - gap*slope
            path += [(-tip,-gap), (inner,-gap), (inside,0), (inner,gap), (-tip,gap)]
        contours.append(path)

    # A diagonal's square-cut tail projects past its centreline endpoint.
    # Centre the ink bounds, then align horizontal arrows with the plus bar.
    offset = shaft/2 if diagonal else 0
    axis = 710 if vertical or diagonal else (643 if bold else 642)
    c, s = cos(angle), sin(angle)
    pen = TTGlyphPen(None)
    for points in contours:
        _polygon(pen, [(616 + (x+offset)*c - y*s, axis + (x+offset)*s + y*c)
                       for x,y in points])
    return pen.glyph()


def _circled_arrow(bold):
    """Keep both counters of U+21F4 open, including in the bold master."""
    pen = TTGlyphPen(None)
    half, r, inner = (90,328,204) if bold else (76,316,212)
    centre = 404
    def arc(radius,a,b):
        for i in range(6):
            mid = a+(b-a)*(i+.5)/6
            end = a+(b-a)*(i+1)/6
            d = radius/cos((b-a)/12)
            pen.qCurveTo((centre+d*cos(mid),d*sin(mid)),
                         (centre+radius*cos(end),radius*sin(end)))

    start = asin(half/r)
    x = centre-r*cos(start)
    pen.moveTo((62,half))
    pen.lineTo((x,half))
    arc(r,pi-start,start)
    upper = [(846,half),(686,263),(793,376)] if bold else [(890,half),(677,292),(770,390)]
    for p in upper+[(1170,0)]+[(x,-y) for x,y in reversed(upper)]:
        pen.lineTo(p)
    pen.lineTo((centre+r*cos(start),-half))
    arc(r,-start,start-pi)
    pen.lineTo((62,-half))
    pen.closePath()
    a = asin(half/inner)
    for angle in (0,pi):
        pen.moveTo((centre+inner*cos(a+angle),inner*sin(a+angle)))
        arc(inner,a+angle,pi-a+angle)
        pen.closePath()
    g = pen.glyph()
    g.coordinates.translate((0,643 if bold else 642))
    return g


def _extended_arrows(font, cmap, bold):
    """Retain the topology and distinguishing marks of compound arrows."""
    axis = 643 if bold else 642
    for chars,kind in ((BARRED,'from'), (DASHED,'dashed'), ('⇥⇤','to'),
                       (HARPOONS[:4],'upper'), (HARPOONS[4:],'lower'), (LONG,'long')):
        for i,ch in enumerate(chars):
            direction = i*(4 if kind in ('long','to') else 2)
            _replace(font,cmap[ord(ch)],_arrow(direction,False,bold,kind))

    def size(chars, width, height, centre):
        for ch in chars:
            name = cmap[ord(ch)]
            g = font['glyf'][name]
            cx,cy = (g.xMin+g.xMax)/2, (g.yMin+g.yMax)/2
            sx = width/(g.xMax-g.xMin) if width else 1
            sy = height/(g.yMax-g.yMin) if height else 1
            _remap(font,name,[(616+(x-cx)*sx,centre+(y-cy)*sy) for x,y in g.coordinates])

    # Keep full-width shafts on a common axis. Stretch the wings of the
    # more intricate signs without making the already heavy shaft darker.
    for ch in HORIZONTAL:
        if ch == '⇴':
            _replace(font,cmap[ord(ch)],_circled_arrow(bold))
            continue
        name = cmap[ord(ch)]
        g = font['glyf'][name]
        half = 112 if bold else 82
        span = (424 if bold else 408)
        if ch in '↜↝':
            size(ch,None,658 if bold else 624,axis)
            continue
        if ch in '⇽⇾⇿':
            size(ch,1120,944 if bold else 912,axis)
            continue
        ratio = (span-half)/((362 if bold else 332)-half)
        def wing(y):
            offset = y-561
            delta = max(0,abs(offset)-half)*(ratio-1)
            return axis+offset+(delta if offset>0 else -delta)
        _remap(font,name,[(x,wing(y)) for x,y in g.coordinates])

    size('⇄⇆⇇⇉⇋⇌',None,None,axis)
    size('⇶',1016,None,axis)
    size('↟↡↨⇞⇟',864 if bold else 832,1360,710)
    size('⇅⇈⇊⇵',1136,1280,710)
    size('↩↪↫↬',1104,978 if bold else 948,710)
    size('↯↰↱↲↳',None,1400,710)
    size('↴↵',None,1250,710)
    size('↸↹↺↻⇱⇲',1032,1216,710)
    size('↶↷',None,786,710)
    size('⇫⇬⇭⇮⇯⇳',1060,1296,746)
    size('⇰',1056,948,746)


def _command(bold):
    """Build four equal loops and an open centre around the same two bars."""
    pen = TTGlyphPen(None)
    extent, half, weight = (544, 92, 132) if bold else (536, 108, 114)
    radius = (extent-half)//2
    offset = half+radius

    def corner(turn, inner):
        # Each lobe spans 270 degrees. Six short quadratic arcs keep the
        # tangents horizontal and vertical where they meet the straight bars.
        def point(x, y):
            for _ in range(turn):
                x,y = y,-x
            return (616+x, 746+y)

        def polar(angle, r):
            return point(offset+r*cos(angle), offset+r*sin(angle))

        start, step = (-pi/2, pi/4) if inner else (pi, -pi/4)
        r = radius-weight if inner else radius
        if inner or turn == 0:
            pen.moveTo(polar(start, r))
        else:
            pen.lineTo(polar(start, r))
        for k in range(6):
            control = polar(start+(k+.5)*step, r/cos(step/2))
            pen.qCurveTo(control, polar(start+(k+1)*step, r))
        if inner:
            pen.lineTo(point(half+weight, half+weight))
            pen.closePath()
        else:
            # Stop at the outer edge of the centre bar, rather than filling
            # all the space between the two round lobes.
            pen.lineTo(point(half+weight, half))
            pen.lineTo(point(half+weight, -half))

    for turn in range(4):
        corner(turn, False)
    pen.closePath()
    for turn in range(4):
        corner(turn, True)
    _polygon(pen, [(616-half,746-half), (616+half,746-half),
                   (616+half,746+half), (616-half,746+half)])
    return pen.glyph()


def _keys(font, cmap, bold):
    centre = 746
    _replace(font, cmap[ord('⌘')], _command(bold))

    pen = TTGlyphPen(None)
    right, top, weight = (516, 550, 188) if bold else (520, 532, 148)
    # A centred diagonal with the same perpendicular thickness as the bars.
    run = top - weight/2
    excess = weight*(hypot(1,.5)-.5)
    a, b = otRound((run-excess)/2), otRound((run+excess)/2)
    _polygon(pen, [(-right,top), (-a,top), (b,weight-top), (right,weight-top),
                   (right,-top), (a,-top), (-b,top-weight), (-right,top-weight)])
    _polygon(pen, [(92,top), (right,top), (right,top-weight), (92,top-weight)])
    option = pen.glyph()
    option.coordinates.translate((616,centre))
    _replace(font, cmap[ord('⌥')], option)

    # Hollow Shift with a wider shoulder and a shorter, heavier stem.
    width, height, stem, weight = (566, 576, 280, 142) if bold else (560, 550, 264, 116)
    join = height-width-44
    slope = (height-join)/width
    inner_peak = height - otRound(weight*hypot(1,slope))
    inner_join = join + weight
    wing = otRound((inner_peak-inner_join)/slope)
    pen = TTGlyphPen(None)
    _polygon(pen, [(0,height), (width,join), (stem,join), (stem,-height),
                   (-stem,-height), (-stem,join), (-width,join)])
    core = stem-weight
    _polygon(pen, [(0,inner_peak), (-wing,inner_join), (-core,inner_join),
                   (-core,weight-height), (core,weight-height), (core,inner_join), (wing,inner_join)])
    # The other white arrows and Caps Lock share Shift's shoulders.
    shift = pen.glyph()
    for turn,ch in enumerate('⇧⇨⇩⇦'):
        def rotate(x,y):
            for _ in range(turn):
                x,y = y,-x
            return 616+x,centre+y
        rotated = TTGlyphPen(None)
        _polygon(rotated, [rotate(x,y) for x,y in shift.coordinates[:7]])
        _polygon(rotated, [rotate(x,y) for x,y in shift.coordinates[7:]])
        _replace(font,cmap[ord(ch)],rotated.glyph())

    pen = TTGlyphPen(None)
    base = -height+328
    _polygon(pen, [(0,height),(width,join),(stem,join),(stem,base),
                   (-stem,base),(-stem,join),(-width,join)])
    _polygon(pen, [(0,inner_peak),(-wing,inner_join),(-core,inner_join),
                   (-core,base+weight),(core,base+weight),(core,inner_join),(wing,inner_join)])
    _polygon(pen, [(-stem,base-136),(stem,base-136),(stem,-height),(-stem,-height)])
    caps = pen.glyph()
    caps.coordinates.translate((616,centre))
    _replace(font,cmap[ord('⇪')],caps)

    # Control is intentionally high. Retain its original apex near cap height.
    pen = TTGlyphPen(None)
    half, bottom, thick = (544, 808, 202) if bold else (516, 832, 158)
    apex = 1528
    rise = apex - bottom
    inset = otRound(thick * hypot(half, rise) / rise)
    _polygon(pen, [(616,apex), (616+half,bottom), (616+half-inset,bottom),
                   (616,apex-otRound(inset*rise/half)), (616-half+inset,bottom), (616-half,bottom)])
    _replace(font, cmap[ord('⌃')], pen.glyph())
    control = font['glyf'][cmap[ord('⌃')]]
    caron = TTGlyphPen(None)
    _polygon(caron, [(1232-x,1492-y) for x,y in control.coordinates])
    _replace(font,cmap[ord('⌄')],caron.glyph())

    for ch in '⌫⌦⌧⎋⏏⏎':
        name = cmap[ord(ch)]
        g = font['glyf'][name]
        cx,cy = (g.xMin+g.xMax)/2, (g.yMin+g.yMax)/2
        w = (928 if ch=='⌧' else 1088) + 20*bold
        if ch in '⌫⌦':
            w = 1056
        h = (864 if ch in '⌫⌦⌧' else 1088) + 20*bold
        _remap(font,name,[(616+(x-cx)*w/(g.xMax-g.xMin),centre+(y-cy)*h/(g.yMax-g.yMin))
                          for x,y in g.coordinates])


def refine_code_glyphs(font, bold, italic, params):
    cmap = font.getBestCmap()
    _letters(font, bold, italic, params)
    _operators(font, cmap, bold, italic)
    for family in (SINGLE, DOUBLE):
        for index, ch in enumerate(family):
            _replace(font, cmap[ord(ch)], _arrow(index, family == DOUBLE, bold))
    _extended_arrows(font,cmap,bold)
    _keys(font, cmap, bold)
