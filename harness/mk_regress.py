#!/usr/bin/env python3
"""Generate harness/regress_selectors.txt: decode commands around BZ_MAX_SELECTORS (18002).

bzip2 1.0.8 reads every selector a block declares but keeps at most BZ_MAX_SELECTORS of them, because some
encoders "round up" the count (decompress.c, the comment above `if (i < BZ_MAX_SELECTORS)`). Before this
check the Rust port panicked on any block declaring more than 18002 selectors. These commands pin that edge:

  - VALID streams whose block declares 18001, 18002, 18003 and 20006 selectors (the real selectors, then
    unused zero selectors), each decoded on both paths (small=0 and small=1). 1.0.8 decodes them to the
    original payload.
  - A TRUNCATED stream declaring 32767 selectors (the shape of the CVE-2019-12900 trigger): every selector
    is read, then the input runs out. 1.0.8 returns BZ_UNEXPECTED_EOF.
  - A stream declaring 18003 selectors whose LAST one (index 18002, past the ones kept) is invalid
    (j reaches nGroups). 1.0.8 still checks ignored selectors and returns BZ_DATA_ERROR.

The file is generated once and committed, so `make check` does not depend on the local libbz2's compressor.
Regenerate with:  python3 harness/mk_regress.py > harness/regress_selectors.txt
"""
import bz2

PAYLOAD = b"The quick brown fox jumps over the lazy dog. " * 40
FOOTER = f"{0x177245385090:048b}"


def stream_bits():
    data = bz2.compress(PAYLOAD, 9)
    bits = "".join(f"{b:08b}" for b in data)
    end = bits.rindex(FOOTER) + 48 + 32          # stream footer magic + combined CRC; the rest is padding
    return bits[:end]


def selector_field(bits):
    """Return (nGroups, position of the 15-bit nSelectors field, nSelectors, position after the selectors)."""
    p = 32 + 48 + 32 + 1 + 24                    # 'BZh9', block magic, block CRC, randomised bit, origPtr
    in_use16 = bits[p:p + 16]
    p += 16 + 16 * in_use16.count("1")
    n_groups = int(bits[p:p + 3], 2)
    p += 3
    nsel_pos = p
    nsel = int(bits[p:p + 15], 2)
    p += 15
    for _ in range(nsel):                        # each selector is unary: 1s then a 0
        while bits[p] == "1":
            p += 1
        p += 1
    return n_groups, nsel_pos, nsel, p


def to_hex(bits):
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)).hex()


def main():
    bits = stream_bits()
    n_groups, nsel_pos, nsel, after = selector_field(bits)
    out = []
    for declared in (18001, 18002, 18003, 20006):
        extra = declared - nsel
        new = bits[:nsel_pos] + f"{declared:015b}" + bits[nsel_pos + 15:after] + "0" * extra + bits[after:]
        hx = to_hex(new)
        assert bz2.decompress(bytes.fromhex(hx)) == PAYLOAD, declared
        out.append(f"D 0 0 {hx}")
        out.append(f"D 0 1 {hx}")
    # Truncated: declare 32767 selectors, supply them all, then stop.
    declared = 32767
    trunc = bits[:nsel_pos] + f"{declared:015b}" + bits[nsel_pos + 15:after] + "0" * (declared - nsel)
    # The zero padding to a byte must be shorter than the 5-bit read that follows the selectors, or the
    # result would be a different error than BZ_UNEXPECTED_EOF.
    assert -len(trunc) % 8 < 5, "padding would be read as data"
    out.append(f"D 0 0 {to_hex(trunc)}")
    out.append(f"D 0 1 {to_hex(trunc)}")
    # An ignored selector that is still invalid: 18003 declared, the last one unary with j reaching nGroups.
    declared = 18003
    bad = (bits[:nsel_pos] + f"{declared:015b}" + bits[nsel_pos + 15:after]
           + "0" * (declared - nsel - 1) + "1" * n_groups + bits[after:])
    out.append(f"D 0 0 {to_hex(bad)}")
    out.append(f"D 0 1 {to_hex(bad)}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
