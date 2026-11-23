"""Match the hyphen's fitted vertical centre to the DejaVu plus crossbar.

The existing hyphen X-axis hint is retained. The new Y-axis hint uses the
same lower crossbar anchor and CVT thickness as the *unchanged* plus glyph,
then places the hyphen's own rounded thickness symmetrically around that
centre. No shared CVT, prep, fpgm or storage entry is written.

This helper is intentionally specific to the DejaVu Sans Mono 2.37 topology
and 2048-unit em supplied with this project. Call it after the hyphen outline
has been centred on the plus crossbar, while its program is still upstream.
"""
from fontTools.ttLib.tables.ttProgram import Program


def _initial_push(assembly):
    if not assembly or not assembly[0].startswith(('PUSHB[','NPUSHB[')):
        raise ValueError('Expected the original DejaVu bytecode push block')
    values=[]
    for index,line in enumerate(assembly[1:],1):
        if not line.strip().isdigit():
            return values,index
        values.append(int(line))
    raise ValueError('Unterminated original bytecode push block')


def match_plus_hyphen_program(font):
    """Return a local Program for the already-centred hyphen outline.

    ``font`` must retain the upstream plus and hyphen hint programs. It may
    contain the preceding custom geometry edits and revised line metrics.
    The caller installs the returned Program on ``font['glyf']['hyphen']``.
    """
    if font['head'].unitsPerEm!=2048:
        raise ValueError('This hint is specific to the 2048 UPM DejaVu 2.37 build')
    hyphen=font['glyf']['hyphen']
    plus=font['glyf']['plus']
    if len(hyphen.coordinates)!=4 or len(plus.coordinates)!=12:
        raise ValueError('Unexpected hyphen or plus topology')
    bold=font['OS/2'].usWeightClass>=700
    italic=font['post'].italicAngle!=0

    # The original push carries Y operands first, then the X-phase operands.
    # Remove only the Y operands; copy the original X instructions verbatim.
    original=hyphen.program.getAssembly()
    operands,first_instruction=_initial_push(original)
    y_operand_count=4 if not bold and not italic else 3
    x_operands=operands[y_operand_count:]
    x_end=next((i for i,line in enumerate(original) if line.startswith('IUP[1]')),None)
    if x_end is None or len(x_operands) not in (3,5):
        raise ValueError('Unexpected DejaVu hyphen X-axis program')
    x_code=['PUSHB[ ]',*map(str,x_operands),*original[first_instruction:x_end+1]]

    plus_operands,_=_initial_push(plus.program.getAssembly())
    expected_count=16 if bold else 20
    if len(plus_operands)!=expected_count:
        raise ValueError('Unexpected DejaVu plus program')
    crossbar_cvt=plus_operands[3 if bold else 4]
    ys=sorted(set(y for x,y in plus.coordinates))
    if len(ys)!=4:
        raise ValueError('Expected four plus horizontal levels')
    crossbar_bottom=ys[1]

    # TrueType MUL uses F26.6 values. With UPM=2048, (2*units)*ppem/64
    # is precisely the scaled F26.6 coordinate needed by ROUND.
    y_code=[
        'SVTCA[0]',
        'PUSHW[ ]',str(crossbar_bottom*2),
        'MPPEM[ ]','MUL[ ]','ROUND[00]',
        # The original plus uses this CVT with rounding and a 1 px minimum.
        'PUSHB[ ]',str(crossbar_cvt),'RCVT[ ]','ROUND[00]',
        'PUSHB[ ]','64','MAX[ ]',
        'PUSHB[ ]','32','MUL[ ]','ADD[ ]',
        # Hyphen thickness: its own design distance, grid fitted, then halved.
        'PUSHB[ ]','0','GC[1]',
        'PUSHB[ ]','2','GC[1]','SUB[ ]','ROUND[00]',
        'PUSHB[ ]','64','MAX[ ]','PUSHB[ ]','32','MUL[ ]',
        # Stack now contains centre, half-thickness. Set bottom then top.
        'DUP[ ]','PUSHB[ ]','3','CINDEX[ ]','SWAP[ ]','SUB[ ]',
        'PUSHB[ ]','2','SWAP[ ]','SCFS[ ]',
        'ADD[ ]','PUSHB[ ]','0','SWAP[ ]','SCFS[ ]',
        # Only Y is touched; interpolate the other two same-edge points.
        'IUP[0]',
    ]
    program=Program()
    program.fromAssembly(x_code+y_code)
    return program
