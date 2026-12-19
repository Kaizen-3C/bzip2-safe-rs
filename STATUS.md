# Status

**Built + proven.** `make check` passes: the Rust port is byte-identical to bzip2 1.0.8 over 856 differential
commands (compress + decompress, `small=0`/`small=1`, valid + malformed streams), with `#![forbid(unsafe_code)]`
across the whole codec. It also runs a fixed regression file of 12 commands on blocks declaring more selectors
than bzip2 keeps (`harness/regress_selectors.txt`), after a panic there was found and fixed on 2026-12-18.

- **Envelope (widened 2026-12-18):** every level 1-9, inputs from 1 byte to exactly one full block, so both
  block sorts run (fallbackSort below 10,000 bytes, mainSort from 10,000 up, sizes taken after bzip2's initial
  run-length pass); multi-block inputs at every level;
  truncated and bit-flipped streams, including multi-block streams the port did not produce. The driver reads
  lines whole, takes up to 4 MiB of input, and ends every compressed and decompressed output line with an FNV-1a
  64 hash of the whole output, so long outputs are compared in full, not only by their printed prefix. The
  original 265 commands run first, unchanged.

- **Layout:** re-cut to one file per module, following upstream bzip2 1.0.8's own split (`c/src/*.c`), so the
  port reads module-for-module against the C it came from.
- **Scope:** the bzip2 codec buffer API (`BZ2_bzBuffToBuffCompress`/`Decompress`). Not the stream/file API.
- **Sibling road:** the same bzip2 taken to hardened C, held to the same byte-identical standard.
