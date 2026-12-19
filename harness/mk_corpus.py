#!/usr/bin/env python3
"""Generate a shared differential corpus for the C reference and the Rust port.

Every line is a command (see c/driver.c). Coverage is deliberately broad — both the standard (small=0) and
low-memory (small=1) decode paths, a range of block sizes including multi-block inputs, varied entropy, plus
malformed streams and invalid parameters so error codes are compared too. Deterministic (seeded).

Part 1 is the original 265 commands, first and unchanged.

Part 2 (added 2026-12-18) covers the whole single-block range at every level 1-9, alternating small 0/1: inputs
from 1 byte up to exactly one full block (nblockMAX = level * 100000 - 19 bytes), so both of bzip2's block sorts
run (fallbackSort when the block is below 10,000 bytes, mainSort at and above it, and the fallback that
mainSort takes on highly repetitive input; the size is the block's after bzip2's initial run-length pass, so
run-heavy inputs of 10,000 bytes still take fallbackSort), over four data kinds (random, skewed text,
mostly-zero, mixed run lengths). It then decodes
streams that were not produced by the port: truncated and bit-flipped copies of a fixed valid stream, and of a
multi-block stream from the system libbz2 (via Python's bz2 module, when present), plus invalid levels.

Part 3 (added 2026-12-18) adds block-boundary and MULTI-BLOCK inputs at every level 1-9: one byte over
nblockMAX (which bzip2 still fits in ONE block: the pending byte joins the current block), three blocks of text,
2.5 blocks' worth of runs (the run-length pass shrinks it to a fraction of one block: a long-run case, not a
multi-block one), an RLE run straddling the block boundary, and 3+ random blocks at levels 1-2. The text,
boundary-run and random cases are the multi-block ones.

The driver prints a whole-output hash on every C and D line (see c/driver.c), so long outputs are compared in
full, not only by their printed prefix."""
import random

r = random.Random(20260801)
out = []


def R(data, level=9, small=0):
    out.append(f"R {level} {small} {data.hex() if data else '-'}")


# boundary sizes + both small flags
for sm in (0, 1):
    for data in (b"", b"\x00", b"A", b"Hello, world!", b"banana", b"abracadabra",
                 b"mississippi" * 40, b"the quick brown fox\n" * 50):
        R(data, 9, sm)
        R(data, 1, sm)

# RLE1 run-length regimes (the >=4 escape encoding), both small flags
for n in (3, 4, 5, 255, 259, 260, 600):
    R(b"A" * n, 9, 0)
    R(b"A" * n, 1, 1)

# multi-block inputs (> 100k forces multiple blocks at low levels), both small flags
for n in (90_000, 150_000, 250_000):
    R(bytes(r.getrandbits(8) for _ in range(n)), 1, 0)
    R(bytes(r.getrandbits(8) for _ in range(n)), 1, 1)

# randomized: varied size / level / small / entropy
for _ in range(200):
    n = r.choice([1, 2, 7, 13, 100, 999, 5000, 20000, 60000])
    kind = r.choice(["rand", "runs", "text", "sparse", "zeros"])
    if kind == "rand":
        p = bytes(r.getrandbits(8) for _ in range(n))
    elif kind == "runs":
        p = bytes([r.getrandbits(8)]) * n
    elif kind == "text":
        p = (b"To be, or not to be. " * (n // 21 + 1))[:n]
    elif kind == "sparse":
        b = bytearray(n)
        for _ in range(n // 50):
            if n:
                b[r.randrange(n)] = r.getrandbits(8)
        p = bytes(b)
    else:
        p = b"\x00" * n
    R(p, r.choice([1, 3, 6, 9]), r.choice([0, 1]))

# D: malformed / truncated streams -> exact error codes (both decode paths)
for sm in (0, 1):
    out.append(f"D 0 {sm} -")                                   # empty
    out.append(f"D 0 {sm} " + b"NOTBZIP2".hex())               # bad magic
    out.append(f"D 0 {sm} " + b"BZh9".hex())                   # magic only
    out.append(f"D 0 {sm} " + b"BZh1\x00\x00\x00\x00".hex())   # garbage after magic
    out.append(f"D 0 {sm} " + bytes(range(64)).hex())          # binary garbage

# P: invalid parameters
out.append("P 0 0 " + b"abc".hex())
out.append("P 10 0 " + b"abc".hex())
out.append("P -1 0 -")


# ---- part 2: the whole single-block range at every level (both sort paths), plus decoding foreign streams ----
r2 = random.Random(20261218)
TEXT = b"etaoin shrdlu\n"


def rnd2(n):
    return r2.randbytes(n)


def gens(n):
    yield rnd2(n)                                                     # incompressible
    yield bytes(r2.choices(TEXT, k=n))                                # skewed text
    yield bytes(r2.choices(b"\x00\x00\x00\x00\x01\xff", k=n))           # mostly zero
    run = bytearray()                                                 # mixed run lengths (RLE1 regimes)
    while len(run) < n:
        run += bytes([r2.getrandbits(8)]) * r2.choice((1, 2, 3, 4, 5, 250, 256))
    yield bytes(run[:n])


for lv in range(1, 10):
    nmax = lv * 100_000 - 19
    for n in (1, 2, 37, 999, 5_000, 9_999, 10_000, 12_345, 50_000, nmax // 4, nmax):
        for i, d in enumerate(gens(n)):
            out.append(f"R {lv} {(i + n) % 2} {d.hex()}")
    # a highly repetitive full block: mainSort gives up past its work budget and falls back
    out.append(f"R {lv} {lv % 2} {(b'AB' * (nmax // 2 + 1))[:nmax].hex()}")
    out.append(f"R {lv} {(lv + 1) % 2} {(bytes([7, 7, 7, 9]) * (nmax // 4 + 1))[:nmax].hex()}")

# a fixed valid stream (b"Hello, bzip2 bake-off. " * 300 at -9), embedded so this part needs no local libbz2
base = bytes.fromhex(
    "425a6839314159265359f89b20780004af9d80400710000040332cc0102000902980026814aa8c8c4f4d3536291b948d8a464a4745"
    "23f148f0a4705230523d0a464a460a47c291c148d148c948e8a468523c291a2918291fc5dc914e14243e26c81e00")
for sm in (0, 1):
    out.append(f"D 0 {sm} {base.hex()}")
    out.append(f"D 0 {sm} {(base + base).hex()}")                   # two streams back to back
    out.append(f"D 0 {sm} {(base + b'TRAILING').hex()}")
for cut in (1, 3, 4, 10, 14, 20, len(base) // 2, len(base) - 1):
    for sm in (0, 1):
        out.append(f"D 0 {sm} {base[:cut].hex()}")
for k in range(80):
    b = bytearray(base)
    b[r2.randrange(4, len(b))] ^= 1 << r2.randrange(8)
    out.append(f"D 0 {k % 2} {bytes(b).hex()}")

# multi-block streams from the system libbz2, decoded by both sides (skipped if Python lacks bz2)
try:
    import bz2
except ImportError:
    bz2 = None
if bz2 is not None:
    for lv in (1, 5, 9):
        nmax = lv * 100_000 - 19
        plain = bytes(r2.choices(TEXT, k=2 * nmax + 1234))
        st = bz2.compress(plain, lv)
        for sm in (0, 1):
            out.append(f"D 0 {sm} {st.hex()}")
        for cut in (len(st) // 3, len(st) // 2, len(st) - 1):
            out.append(f"D 0 {cut % 2} {st[:cut].hex()}")
        for k in range(6):
            b = bytearray(st)
            b[r2.randrange(4, len(b))] ^= 1 << r2.randrange(8)
            out.append(f"D 0 {k % 2} {bytes(b).hex()}")

for lv in (0, 10, -5, 100):
    out.append(f"P {lv} 0 {b'xyz'.hex()}")

# ---- part 3: MULTI-BLOCK at every level. nblockMAX = level * 100000 - 19 bytes per block. ----
r3 = random.Random(20261219)
for lv in range(1, 10):
    nmax = lv * 100_000 - 19
    out.append(f"R {lv} 0 {r3.randbytes(nmax + 1).hex()}")                          # nblockMAX+1: one block
    out.append(f"R {lv} 1 {bytes(r3.choices(TEXT, k=2 * nmax + 5)).hex()}")          # 3 blocks, text
    run = bytearray()
    while len(run) < nmax * 5 // 2:
        run += bytes([r3.getrandbits(8)]) * r3.choice((1, 2, 3, 4, 5, 250, 255, 256, 300))
    out.append(f"R {lv} {lv % 2} {bytes(run[:nmax * 5 // 2]).hex()}")               # long runs (one block after RLE)
    out.append(f"R {lv} 0 {(r3.randbytes(nmax - 3) + b'A' * 300 + r3.randbytes(5_000)).hex()}")  # run across boundary
for lv in (1, 2):
    out.append(f"R {lv} {lv - 1} {r3.randbytes(lv * 300_000 + 777).hex()}")          # 3+ random blocks

print("\n".join(out))
