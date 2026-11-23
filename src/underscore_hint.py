"""Keep DejaVu's pixel-grid fit and enforce the modified underscore thickness.

The original underscore program remains intact, with a CVT-independent
thickness check inserted immediately before its final vertical IUP. The check
only adds ink: final thickness = max(original grid fit, new design thickness).
It does not alter the shared CVT/prep/fpgm tables.

Point order is the original four-point DejaVu Sans Mono 2.37 contour, shared
by all four faces: right top, right bottom, left bottom, left top.
"""
from fontTools.ttLib.tables.ttProgram import Program


def preserve_gridfit_and_minimum_design_thickness(original_program):
    """Return the original hint program with a conditional thickness increase.

    GC[1] reads scaled original coordinates of the modified outline. GC[0]
    reads the coordinates already fitted by DejaVu's original hints. If the
    design span is larger, SHPIX lifts only the right-top point by the deficit;
    the original final IUP then positions the left-top and left-bottom points.

    Inserting before IUP is intentional: FreeType's interpreter 40 ignores
    this kind of SHPIX y movement once both IUP directions have completed.
    """
    original_bytes = original_program.getBytecode()
    if not original_bytes or original_bytes[-1] != 0x30:  # IUP[y]
        raise ValueError('Expected DejaVu underscore program ending in IUP[0]')

    extension = Program()
    extension.fromAssembly([
        'SVTCA[0]',
        # design thickness = original scaled top - original scaled bottom
        'PUSHB[ ]', '0', 'GC[1]',
        'PUSHB[ ]', '1', 'GC[1]',
        'SUB[ ]',
        # current thickness = fitted top - fitted bottom
        'PUSHB[ ]', '0', 'GC[0]',
        'PUSHB[ ]', '1', 'GC[0]',
        'SUB[ ]',
        # deficit = design - current
        'SUB[ ]',
        'DUP[ ]',
        'PUSHB[ ]', '0',
        'GT[ ]',
        'IF[ ]',
            # SHPIX expects point index underneath the pixel displacement.
            'PUSHB[ ]', '0', 'SWAP[ ]',
            'PUSHB[ ]', '1', 'SLOOP[ ]',
            'SHPIX[ ]',
        'ELSE[ ]',
            'POP[ ]',
        'EIF[ ]',
    ])
    result = Program()
    result.fromBytecode(original_bytes[:-1] + extension.getBytecode() + original_bytes[-1:])
    return result
