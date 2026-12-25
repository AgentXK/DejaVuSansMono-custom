"""Build independent, vertical TrueType hints from final quadratic outlines.

All distances in the design are font units. Grid decisions are made in pixels
at build time. PREP installs a row of F26.6 coordinates at the requested ppem.
The interpreter never moves phantom points or quantises horizontal spacing.
"""
from array import array
from math import floor
from unicodedata import category

from fontTools.ttLib import newTable
from fontTools.ttLib.tables.ttProgram import Program
from code_glyphs import MATH_ARROWS
from related_symbols import BRACKETS, DASHES, HYPHENS, MEMBERSHIP, RELATIONS

FIRST, LAST = 8, 40


def strip_hinting(font):
    """Run before copying or editing any glyph, including component bases."""
    for tag in ('fpgm', 'prep', 'cvt ', 'gasp', 'hdmx', 'LTSH', 'VDMX', 'DSIG'):
        if tag in font:
            del font[tag]
    glyf = font['glyf']
    for name in font.getGlyphOrder():
        glyf[name].removeHinting()
    # Do not let component offsets round independently of their diacritics.
    for name in font.getGlyphOrder():
        g = glyf[name]
        if g.isComposite():
            for part in g.components:
                part.flags &= ~0x0004  # ROUND_XY_TO_GRID


def _bytecode(lines):
    program = Program()
    program.fromAssembly(lines)
    return program


def _push(*args):
    kind = 'B' if all(0 <= n <= 255 for n in args) else 'W'
    return [f'PUSH{kind}[ ]' if len(args) <= 8 else f'NPUSH{kind}[ ]', *map(str,args)]


def _round(value):
    return floor(value + .5)


def _levels(g):
    return sorted({y for x,y in g.coordinates})


def _contours(g):
    start = 0
    for end in g.endPtsOfContours:
        yield range(start,end+1)
        start = end+1


def _design(font):
    """Measure this weight and slant using the edited outlines alone."""
    cmap = font.getBestCmap()
    def glyph(ch):
        return font['glyf'][cmap[ord(ch)]]

    bar = _levels(glyph('+'))
    cap = glyph('H').yMax
    mean = glyph('x').yMax
    e = _levels(glyph('E'))
    h = _levels(glyph('H'))
    stack = _levels(glyph('±'))
    equal = _levels(glyph('='))
    triple = _levels(glyph('≡'))
    def centre(ch):
        g = glyph(ch)
        return (g.yMin+g.yMax)/2
    return dict(cap=cap, mean=mean, asc=glyph('h').yMax, desc=glyph('p').yMin,
                stroke=e[1]-e[0], middle=(h[1]+h[2])/2,
                math=(bar[1]+bar[2])/2, ink=bar[2]-bar[1],
                equal_step=(equal[-1]+equal[-2]-equal[1]-equal[0])/4,
                triple_step=(triple[-1]+triple[-2]-triple[1]-triple[0])/4,
                approx=centre('≈'), unequal=centre('≠'),
                stop=_levels(glyph('!'))[1], colon=glyph(':').yMax,
                comma=glyph(',').yMin, quote=glyph('’').yMin,
                arm=(bar[-1]-bar[0])/2, stack_base=stack[0], stack_end=stack[-1],
                stack_join=stack[2], cross=stack[3],
                dot=glyph('.').yMax, underscore=glyph('_').yMin,
                underweight=glyph('_').yMax-glyph('_').yMin,
                top_dot=glyph('i').yMax, round_top=glyph('o').yMax-mean)


def _grid(d, size):
    """Optical zones, matching stems, open counters and a shared math axis."""
    scale = size/2048
    def px(key):
        return d[key]*scale

    def weight(value):
        # Bias a stroke gently towards an integer without turning 1.5 px
        # strokes abruptly into 2 px strokes. Preserve at least one pixel.
        return max(1, value + .24*(_round(value)-value))

    cap = _round(px('cap'))
    mean = _round(px('mean'))
    asc = max(cap, _round(px('asc')))
    desc = _round(px('desc'))
    # Round shapes extend just beyond flat ones. Increase the overshoot
    # progressively as the pixel grid becomes less restrictive.
    over = px('round_top') * min(1, size/34)
    stroke = weight(px('stroke'))
    bowl = weight(px('stroke')*.94)
    mid = _round(px('middle')-stroke/2)
    dot = max(1,_round(px('dot')))
    stop = max(1,_round(px('stop')))
    colon = max(2*dot+1, _round(px('colon')))
    dot_top = max(mean+2, _round(px('top_dot')))
    dot_base = max(mean+1, _round(1323*scale))
    under = _round(px('underscore'))
    # The full-cell underscore has a deliberately heavier minimum than
    # the alphabet stems. Retain its ink when a second row is available.
    underweight = max(1, px('underweight'), _round(px('underweight')))
    ink = max(1, _round(px('ink')))
    lo = _round(px('math')-ink/2)
    hi = lo+ink
    axis = (lo+hi)/2
    # Equal's bars have equal weight and an integral, non-zero aperture.
    sep = max(ink, _round(px('equal_step')))
    triple = max(ink+1, _round(px('triple_step')))
    arm = max(1, _round(px('arm')-ink/2))
    # Round the sign and the bar from their own outlines. Reflect the
    # result for ∓, without adding the rounding error of the math axis.
    stack_base = _round(px('stack_base'))
    stack_end = stack_base+ink
    join = max(stack_end+1, _round(px('stack_join')))
    top = max(join+ink+2, _round(px('stack_end')))
    cross = max(join+1, min(top-ink-1, _round(px('cross'))))
    shift = axis-_round(px('math')*64)/64
    return dict(base=0, cap=cap, mean=mean, asc=asc, desc=desc,
                round_base=-over, round_cap=cap+over, round_mean=mean+over,
                base_inside=stroke, cap_inside=cap-stroke, mean_inside=mean-stroke,
                bowl_base=bowl-over, bowl_cap=cap+over-bowl, bowl_mean=mean+over-bowl,
                mid_lo=mid, mid_hi=mid+stroke, dot=dot,
                i_top=dot_top, i_base=min(dot_top-1,dot_base),
                under_lo=under, under_hi=under+underweight,
                lo=lo, hi=hi, plus_foot=lo-arm, plus_head=hi+arm,
                lower_lo=lo-sep, lower_hi=hi-sep, upper_lo=lo+sep, upper_hi=hi+sep,
                axis=axis, shift=shift, lower=stack_base, bar=stack_end,
                join=join, top=top, cross=cross, cross_end=cross+ink,
                inverse_bar=top-ink, inverse_join=top+stack_base-join,
                inverse_cross=top+stack_base-cross-ink, inverse_end=top+stack_base-cross,
                dot_lo=axis-dot/2, dot_hi=axis+dot/2,
                colon_lo=colon-dot, colon_hi=colon, stop=stop,
                tail=min(-1,_round(px('comma'))), shoulder=dot*96/d['dot'],
                exclam=max(stop+1,_round(481*scale)),
                question=max(stop+1,401*scale),
                quote=_round(px('quote')), straight_quote=_round(938*scale),
                triple_base=lo-triple, triple_bottom=hi-triple,
                triple_top=lo+triple, triple_end=hi+triple,
                approx_shift=axis-_round(px('approx')*64)/64,
                unequal_shift=axis-_round(px('unequal')*64)/64)


class Grid:
    """Compile a size table and two reusable point-placement functions."""
    def __init__(self, font):
        self.design = _design(font)
        self.rows = {s:_grid(self.design,s) for s in range(FIRST,LAST+1)}
        self.keys = list(self.rows[FIRST])
        self.slot = {key:i for i,key in enumerate(self.keys)}

    def install(self, font, longest):
        # CALL 0(point, zone): place a point at the prepared height.
        # CALL 1(point, zone): add a shared displacement to its original Y.
        # CALL 2(row): write each prepared value into its own CVT slot.
        fpgm = _push(0) + ['FDEF[ ]','RCVT[ ]','SCFS[ ]','ENDF[ ]']
        fpgm += _push(1) + ['FDEF[ ]','RCVT[ ]'] + _push(2) + [
            'CINDEX[ ]','GC[1]','ADD[ ]','SCFS[ ]','ENDF[ ]']
        fpgm += _push(2) + ['FDEF[ ]']
        for i in reversed(range(len(self.keys))):
            fpgm += _push(i) + ['SWAP[ ]','WCVTP[ ]']
        fpgm += ['ENDF[ ]']
        # Disable all instructions outside the designed range and for
        # rotated text. At display sizes the original curves are preferable.
        prep = ['MPPEM[ ]'] + _push(FIRST) + ['LT[ ]','MPPEM[ ]'] + _push(LAST)
        prep += ['GT[ ]','OR[ ]'] + _push(2) + ['GETINFO[ ]','OR[ ]','IF[ ]']
        prep += _push(1,1) + ['INSTCTRL[ ]','ELSE[ ]']
        for s,row in self.rows.items():
            prep += ['MPPEM[ ]'] + _push(s) + ['EQ[ ]','IF[ ]']
            values = [_round(64*row[key]) for key in self.keys]
            prep += _push(*values,2) + ['CALL[ ]','EIF[ ]']
        prep += ['EIF[ ]']
        for tag,code in (('fpgm',fpgm),('prep',prep)):
            font[tag] = newTable(tag)
            font[tag].program = _bytecode(code)
        font['cvt '] = newTable('cvt ')
        # The CVT starts with nominal design values. PREP rewrites all
        # entries in pixels before a glyph program is executed.
        font['cvt '].values = array('h', (_round(self.rows[32][k]*64) for k in self.keys))
        font['gasp'] = newTable('gasp')
        font['gasp'].version = 1
        font['gasp'].gaspRange = {FIRST-1:10,LAST:15,65535:10}
        m = font['maxp']
        m.maxZones = 1
        m.maxTwilightPoints = m.maxStorage = m.maxInstructionDefs = 0
        m.maxFunctionDefs = 3
        m.maxStackElements = len(self.keys)+4
        m.maxSizeOfInstructions = longest
        # Instructions depend on ppem but never change the advance width.
        font['head'].flags = (font['head'].flags | 0x0C) & ~0x10

    def fit(self, g, targets):
        """Pin all points on a selected level, then interpolate each contour."""
        code = ['SVTCA[0]']
        for i, (_,y) in enumerate(g.coordinates):
            if y in targets:
                code += _push(i,self.slot[targets[y]],0) + ['CALL[ ]']
        if len(code) > 1:
            g.program = _bytecode(code+['IUP[0]'])

    def shift(self, g, index, math=False, followers=None, slot='shift'):
        """Translate a symbol as a unit, keeping its counters concentric."""
        code = ['SVTCA[0]']
        if math:
            code += _push(index,self.slot[slot],1) + ['CALL[ ]']
            code += _push(index) + ['SRP1[ ]']
        else:
            code += _push(index) + ['MDAP[1]']
        for i,contour in enumerate(_contours(g)):
            if index not in contour and (followers is None or i in followers):
                code += _push(i) + ['SHC[1]']
        g.program = _bytecode(code+['IUP[0]'])


def _text(grid, g, ch):
    """Lock flat and round zones. Link the inside edge of a text stem."""
    d = grid.design
    ys = _levels(g)
    # Only horizontal tangencies, flat segments and contour extremes are
    # eligible. Interior Bezier controls must remain free to interpolate.
    edges = set()
    for contour in _contours(g):
        heights = [g.coordinates[i][1] for i in contour]
        edges.update((min(heights),max(heights)))
        edges.update(a for a,b in zip(heights, heights[1:]+heights[:1]) if a == b)
    targets = {}
    for y in sorted(edges):
        if abs(y) <= 5:
            targets[y] = 'base'
        elif -40 <= y <= -15:
            targets[y] = 'round_base'
        elif abs(y-d['desc']) < 22:
            targets[y] = 'desc'
        elif abs(y-d['asc']) < 16:
            targets[y] = 'asc'
        else:
            for zone in ('mean','cap'):
                delta = y-d[zone]
                if abs(delta) <= 7:
                    targets[y] = zone
                elif 14 <= delta <= 40:
                    targets[y] = 'round_'+zone

    # Couple an inner edge to the same zone as its outside, including
    # counters on separate contours. Avoid bending unrelated diagonals.
    for y in edges:
        if y in targets:
            continue
        for band,direction in (('base',1),('cap',-1),('mean',-1)):
            for rounded in (True,False):
                anchor = ('round_' if rounded else '')+band
                outside = next((v for v,k in targets.items() if k == anchor),None)
                if outside is None:
                    continue
                dist = direction*(y-outside)
                if abs(dist - d['stroke']*(.94 if rounded else 1)) <= 32:
                    targets[y] = 'bowl_'+band if rounded else band+'_inside'
                    break
            if y in targets:
                break
    if ch in 'HEF':
        middle = [y for y in sorted(edges) if abs(y-d['middle']) < 180]
        if len(middle) == 2:
            targets.update(zip(middle,('mid_lo','mid_hi')))
    if ch in 'ij':
        for y in ys:
            if y > d['mean']:
                targets[y] = 'i_top' if y == g.yMax else 'i_base'
    if targets:
        grid.fit(g,targets)
        return True
    return False


def _symbol(grid, g, ch):
    ys = _levels(g)
    keysets = {'+':('plus_foot','lo','hi','plus_head'),
               '=':('lower_lo','lower_hi','upper_lo','upper_hi'),
               '≡':('triple_base','triple_bottom','lo','hi','triple_top','triple_end'),
               '-':('lo','hi'), '−':('lo','hi'), '_':('under_lo','under_hi'),
               '⋅':('dot_lo','dot_hi'), '.':('base','dot'),
               '⋯':('dot_lo','dot_hi'), '…':('base','dot'),
               ':':('base','dot','colon_lo','colon_hi'),
               ';':('tail','shoulder','dot','colon_lo','colon_hi'),
               '±':('lower','bar','join','cross','cross_end','top'),
               '∓':('lower','inverse_cross','inverse_end','inverse_join','inverse_bar','top')}
    if ch in HYPHENS+DASHES:
        grid.fit(g,{g.yMin:'lo',g.yMax:'hi'})
    elif ch in keysets:
        grid.fit(g,dict(zip(ys,keysets[ch],strict=True)))
    elif ch in ',‚„':
        grid.fit(g,dict(zip(ys,('tail','shoulder','dot'),strict=True)))
    elif ch in '!?':
        # Their smaller dots belong on the same baseline as the period.
        # Leave the curved hook to IUP and keep one clear pixel below it.
        stem,top = ('exclam','cap') if ch == '!' else ('question','round_cap')
        grid.fit(g,{ys[0]:'base',ys[1]:'stop',ys[2]:stem,ys[-1]:top})
    elif ch in "'\"":
        grid.fit(g,{g.yMin:'straight_quote',g.yMax:'cap'})
    elif ch in '‘’‛“”‟':
        grid.fit(g,{g.yMin:'quote',g.yMax:'asc'})
    elif ch in '≈≠':
        # Translate the sign as a unit to keep the waves and slash intact.
        grid.shift(g,0,math=True,slot='approx_shift' if ch=='≈' else 'unequal_shift')
    elif ch in '≤≥':
        grid.fit(g,{ys[0]:'lower',ys[1]:'bar',ys[2]:'join',ys[-1]:'top'})
    elif ch in MATH_ARROWS + RELATIONS + MEMBERSHIP + '×÷<>∼~':
        grid.shift(g,0,math=True)
    elif ch in '/\\|¦[](){}' + BRACKETS:
        code = ['SVTCA[0]']
        for i,(_,y) in enumerate(g.coordinates):
            if y in (g.yMin,g.yMax):
                code += _push(i)+['MDAP[1]']
        g.program = _bytecode(code+['IUP[0]'])
    elif ch in '%‰‱':
        # The source fonts use different contour orders for each weight.
        # Move only the upper ring and its counter, keeping the base fixed.
        top = next(i for i,(_,y) in enumerate(g.coordinates) if y == g.yMax)
        upper = {i for i,contour in enumerate(_contours(g))
                 if min(g.coordinates[p][1] for p in contour) > g.yMax/2}
        grid.shift(g,top,followers=upper)
    else:
        return False
    return True


def _anchor(g):
    """Prefer the longest flat edge over an arbitrary contour start."""
    best = None
    for contour in _contours(g):
        for i in contour:
            j = i+1 if i+1<contour.stop else contour.start
            x,y = g.coordinates[i]
            u,v = g.coordinates[j]
            if y==v and g.flags[i]&g.flags[j]&1:
                choice = (abs(x-u),abs(y),i)
                if best is None or choice > best:
                    best = choice
    if best and best[1]:
        return best[2]
    return max(range(len(g.coordinates)),key=lambda i:abs(g.coordinates[i][1]))


def apply_hinting(font):
    grid = Grid(font)
    glyf = font['glyf']
    reverse = {n:chr(cp) for cp,n in font.getBestCmap().items()}
    sizes = []
    for name in font.getGlyphOrder():
        g = glyf[name]
        if g.numberOfContours <= 0:
            # Components execute the new programs of their own base glyphs.
            continue
        ch = reverse.get(name,'\0')
        cp = ord(ch)
        # Terminal cells, braille and combining marks rely on their original
        # offsets. Keep connected scripts on their common writing line.
        if (0x2500 <= cp <= 0x259F or 0x2800 <= cp <= 0x28FF or
                0xE0A0 <= cp <= 0xE0BF or category(ch).startswith('M') or
                0x600 <= cp <= 0x6FF or 0xFB50 <= cp <= 0xFEFF):
            continue
        if not _symbol(grid,g,ch):
            text = category(ch)[0] in 'LN' or name.endswith('.original')
            if not (text and _text(grid,g,ch)):
                grid.shift(g,_anchor(g))
        sizes.append(len(g.program.getBytecode()))
    grid.install(font, max(sizes))
    return len(sizes)
