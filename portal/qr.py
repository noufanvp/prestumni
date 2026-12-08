"""Pure-Python ISO/IEC 18004 QR Code (Byte mode, ECC Level L, Versions 1-10) SVG renderer."""

from xml.sax.saxutils import escape

# Version table for ECC Level L:
# version -> (total_codewords, ec_per_block, group1_blocks, group1_data, group2_blocks, group2_data, alignment_coords)
_VERSION_SPECS_L = {
    1: (26, 7, 1, 19, 0, 0, []),
    2: (44, 10, 1, 34, 0, 0, [6, 18]),
    3: (70, 15, 1, 55, 0, 0, [6, 22]),
    4: (100, 20, 1, 80, 0, 0, [6, 26]),
    5: (134, 26, 1, 108, 0, 0, [6, 30]),
    6: (172, 18, 2, 68, 0, 0, [6, 34]),
    7: (196, 20, 2, 78, 0, 0, [6, 22, 38]),
    8: (242, 24, 2, 97, 0, 0, [6, 24, 42]),
    9: (292, 30, 2, 116, 0, 0, [6, 26, 46]),
    10: (346, 18, 2, 68, 2, 69, [6, 28, 50]),
}

# GF(256) exp/log tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_val = 1
for _i in range(255):
    _GF_EXP[_i] = _val
    _GF_LOG[_val] = _i
    _val <<= 1
    if _val & 0x100:
        _val ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(ec_len):
    poly = [1]
    for i in range(ec_len):
        next_poly = [0] * (len(poly) + 1)
        root = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def _rs_remainder(data, ec_len):
    gen = _rs_generator(ec_len)
    res = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _select_version(byte_len):
    for ver, spec in _VERSION_SPECS_L.items():
        data_cap = spec[2] * spec[3] + spec[4] * spec[5]
        # 4-bit mode + (8 or 16)-bit length + payload + 4-bit terminator
        cc_bits = 8 if ver < 10 else 16
        needed_bytes = (4 + cc_bits + byte_len * 8 + 7) // 8
        if needed_bytes <= data_cap:
            return ver
    raise ValueError("QR payload exceeds supported version 10 capacity.")


def _encode_data_codewords(payload_bytes, version):
    spec = _VERSION_SPECS_L[version]
    data_cap = spec[2] * spec[3] + spec[4] * spec[5]
    cc_bits = 8 if version < 10 else 16

    bits = []

    def append_bits(val, width):
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    append_bits(0b0100, 4)  # Byte mode
    append_bits(len(payload_bytes), cc_bits)
    for b in payload_bytes:
        append_bits(b, 8)

    max_bits = data_cap * 8
    term_len = min(4, max_bits - len(bits))
    append_bits(0, term_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for b in bits[i : i + 8]:
            byte_val = (byte_val << 1) | b
        codewords.append(byte_val)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < data_cap:
        codewords.append(pad_bytes[pad_idx % 2])
        pad_idx += 1
    return codewords


def _build_final_bits(payload_bytes, version):
    _, ec_len, g1_blocks, g1_data, g2_blocks, g2_data, _ = _VERSION_SPECS_L[version]
    data_cw = _encode_data_codewords(payload_bytes, version)

    data_blocks = []
    ec_blocks = []
    offset = 0
    for _ in range(g1_blocks):
        blk = data_cw[offset : offset + g1_data]
        offset += g1_data
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))
    for _ in range(g2_blocks):
        blk = data_cw[offset : offset + g2_data]
        offset += g2_data
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))

    interleaved = []
    max_data = max(len(b) for b in data_blocks)
    for i in range(max_data):
        for b in data_blocks:
            if i < len(b):
                interleaved.append(b[i])
    for i in range(ec_len):
        for eb in ec_blocks:
            interleaved.append(eb[i])

    bits = []
    for cw in interleaved:
        for shift in range(7, -1, -1):
            bits.append((cw >> shift) & 1)
    return bits


def _place_finder(matrix, is_func, row, col):
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = row + dr, col + dc
            if 0 <= r < len(matrix) and 0 <= c < len(matrix):
                is_func[r][c] = True
                if dr in (-1, 7) or dc in (-1, 7):
                    matrix[r][c] = 0
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    matrix[r][c] = 1
                else:
                    matrix[r][c] = 0


def _place_alignment(matrix, is_func, cy, cx):
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            r, c = cy + dr, cx + dc
            is_func[r][c] = True
            if abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0):
                matrix[r][c] = 1
            else:
                matrix[r][c] = 0


def _format_bits_l(mask_id):
    # ECC Level L = 01
    data = (0b01 << 3) | mask_id
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    raw = (data << 10) | (rem & 0x3FF)
    return raw ^ 0x5412


def _version_bits(version):
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return (version << 12) | (rem & 0xFFF)


def _apply_format_and_version(matrix, version, mask_id):
    size = len(matrix)
    fmt = _format_bits_l(mask_id)
    for i in range(15):
        bit = (fmt >> i) & 1
        # Horizontal / vertical strip 1
        if i < 6:
            matrix[8][i] = bit
        elif i < 8:
            matrix[8][i + 1] = bit
        else:
            matrix[8][size - 15 + i] = bit

        if i < 8:
            matrix[size - 1 - i][8] = bit
        elif i == 8:
            matrix[7][8] = bit
        else:
            matrix[14 - i][8] = bit

    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            bit = (vbits >> i) & 1
            a = size - 11 + (i % 3)
            b = i // 3
            matrix[a][b] = bit
            matrix[b][a] = bit


def _mask_bit(mask_id, r, c):
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask_id == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _penalty_score(matrix):
    size = len(matrix)
    score = 0

    # N1: 5+ consecutive same-color modules in row/col
    for r in range(size):
        run = 1
        for c in range(1, size):
            if matrix[r][c] == matrix[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    for c in range(size):
        run = 1
        for r in range(1, size):
            if matrix[r][c] == matrix[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    # N2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = matrix[r][c]
            if v == matrix[r][c + 1] == matrix[r + 1][c] == matrix[r + 1][c + 1]:
                score += 3

    # N3: finder-like pattern 1011101 with 4 light modules
    pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(size):
        row = matrix[r]
        for c in range(size - 10):
            seg = row[c : c + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    for c in range(size):
        for r in range(size - 10):
            seg = [matrix[r + k][c] for k in range(11)]
            if seg == pat1 or seg == pat2:
                score += 40

    # N4: dark ratio
    dark = sum(sum(row) for row in matrix)
    total = size * size
    pct = (dark * 100) / total
    k = int(abs(pct - 50) // 5)
    score += k * 10
    return score


def generate_qr_matrix(text):
    """Return a 2D list of 0/1 modules representing the QR code for text."""
    payload = text.encode("utf-8")
    version = _select_version(len(payload))
    size = version * 4 + 17
    matrix = [[0] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    # Finder patterns
    _place_finder(matrix, is_func, 0, 0)
    _place_finder(matrix, is_func, 0, size - 7)
    _place_finder(matrix, is_func, size - 7, 0)

    # Alignment patterns
    coords = _VERSION_SPECS_L[version][6]
    for i, cy in enumerate(coords):
        for j, cx in enumerate(coords):
            if (i == 0 and j == 0) or (i == 0 and j == len(coords) - 1) or (i == len(coords) - 1 and j == 0):
                continue
            _place_alignment(matrix, is_func, cy, cx)

    # Timing patterns
    for i in range(8, size - 8):
        bit = 1 if i % 2 == 0 else 0
        if not is_func[6][i]:
            matrix[6][i] = bit
            is_func[6][i] = True
        if not is_func[i][6]:
            matrix[i][6] = bit
            is_func[i][6] = True

    # Dark module
    matrix[size - 8][8] = 1
    is_func[size - 8][8] = True

    # Reserve format & version areas
    for i in range(9):
        is_func[8][i] = True
        is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
        is_func[size - 1 - i][8] = True
    if version >= 7:
        for a in range(6):
            for b in range(size - 11, size - 8):
                is_func[a][b] = True
                is_func[b][a] = True

    # Place data bits in zig-zag
    bits = _build_final_bits(payload, version)
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    matrix[row][c] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        upward = not upward
        col -= 2

    # Choose best mask
    best_matrix = None
    best_score = None
    for mask_id in range(8):
        candidate = [row[:] for row in matrix]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_bit(mask_id, r, c):
                    candidate[r][c] ^= 1
        _apply_format_and_version(candidate, version, mask_id)
        sc = _penalty_score(candidate)
        if best_score is None or sc < best_score:
            best_score = sc
            best_matrix = candidate
    return best_matrix


def render_qr_svg(text, module_size=8, border=4, dark="#0f172a", light="#ffffff", label="Reunion QR Code"):
    """Render an accessible, crisp SVG string for the QR code encoding text."""
    matrix = generate_qr_matrix(text)
    size = len(matrix)
    total = (size + border * 2) * module_size

    paths = []
    for r in range(size):
        for c in range(size):
            if matrix[r][c]:
                x = (c + border) * module_size
                y = (r + border) * module_size
                paths.append(f"M{x},{y}h{module_size}v{module_size}h-{module_size}z")

    path_d = "".join(paths)
    safe_label = escape(label)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="{total}" height="{total}" role="img" aria-label="{safe_label}" '
        f'shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="{light}"/>'
        f'<path d="{path_d}" fill="{dark}"/>'
        f"</svg>"
    )
