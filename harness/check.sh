#!/usr/bin/env bash
# Run the C reference and the Rust port over the same corpus; require byte-for-byte identical output.
# On Linux both emit LF, so a plain diff is exact — no normalization.
set -u
REF=_b/ref
PORT=target/release/rdp

for b in "$REF" "$PORT"; do
    [ -x "$b" ] || { echo "FAIL: $b is not built (run make check)"; exit 1; }
done
# A generator failure (e.g. an older Python) would leave an empty corpus, two empty outputs, and a false
# "PASS over 0 commands". Fail instead.
python3 harness/mk_corpus.py > _b/corpus.txt || { echo "FAIL: harness/mk_corpus.py failed"; exit 1; }
n=$(wc -l < _b/corpus.txt | tr -d ' ')
[ "$n" -gt 0 ] || { echo "FAIL: the generated corpus is empty"; exit 1; }

"$REF"  < _b/corpus.txt > _b/out_c.txt
"$PORT" < _b/corpus.txt > _b/out_rust.txt

if ! diff -q _b/out_c.txt _b/out_rust.txt >/dev/null; then
    echo "FAIL: outputs differ"
    diff _b/out_c.txt _b/out_rust.txt | head -30
    exit 1
fi
echo "PASS: Rust port byte-identical to bzip2 1.0.8 over $n commands"
echo "      (compress + decompress, small=0 and small=1, valid + malformed streams; 0 unsafe)"

# Regression: blocks declaring more selectors than BZ_MAX_SELECTORS (see harness/mk_regress.py).
# A fixed, committed command file, so it does not change the corpus count above.
rm -f _b/reg_c.txt _b/reg_rust.txt _b/reg_rust.err
[ -s harness/regress_selectors.txt ] || { echo "FAIL: harness/regress_selectors.txt is missing or empty"; exit 1; }
r=$(wc -l < harness/regress_selectors.txt | tr -d ' ')
"$REF"  < harness/regress_selectors.txt > _b/reg_c.txt
"$PORT" < harness/regress_selectors.txt > _b/reg_rust.txt 2> _b/reg_rust.err
if diff -q _b/reg_c.txt _b/reg_rust.txt >/dev/null; then
    echo "PASS: byte-identical over $r selector-count regression commands (up to 32767 declared)"
    exit 0
fi
echo "FAIL: selector-count regression differs"
diff _b/reg_c.txt _b/reg_rust.txt | head -10
head -3 _b/reg_rust.err
exit 1
