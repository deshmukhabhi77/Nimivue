# Experiment 12.2 — image decoder, native phase

Baseline: Experiment 12.1.1, `fb1febff4206060b0c4a5e461ce4e78bd6fc91d2`
([successful two-component APK checks](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49222252809)).
SQLite and QuickJS were integrated into the unsigned test APK, 21 other native
libraries were byte-identical, and 18/23 ELF libraries passed 16 KiB alignment.
Legacy QuickJS bytecode and the remaining native libraries remain release blockers.

Previous image evidence: [11.4.7 image artifact](https://github.com/deshmukhabhi77/Nimivue/actions/runs/49215753185/artifacts/16719525031).
The updated image decoder compiled, all five JNI exports remained, 52 selected
JPEG XL and 23 selected HEIF C API checks passed. The actual full export inventory
still differed: 880 of 4,147 original exports were missing. Four commit-based
OSV source findings remained (OSV-2020-2308, OSV-2023-1129, OSV-2022-608,
OSV-2022-725). No blanket advisory suppression or private ABI waiver is approved.

## This phase

- Keep the already-tested application and the SQLite/QuickJS hybrid branch
  unchanged. Keep all six decoder formats and the same pinned modern codecs.
- Apply guarded fixes to the exact upstream image-decoder adapter blobs:
  padded HEIF/AVIF and WebP luma rows, 8/16-bit luma normalization, RGBA region
  geometry, ICC profile and JXL frame completion checks, WebP header probing.
- Exercise 15 synthetic pixel and row-layout checks under ASan/UBSan, then
  compile the actual Android AArch64 adapters and final native candidate.
- Compare the new candidate with verified original ELF exports and the exact
  11.4.7 evidence. Classify remaining names using actual linked and static
  symbol tables, without treating symbol presence as proof of compatibility.
- Run the existing full native ABI/ELF, original-consumer and source-advisory
  gates. Retain review evidence even when acceptance fails.

The initial phase is **isolated native validation**, not APK integration.
Do not replace the image AAR until the original strict image gates pass.
A successful isolated image candidate could bring the combined hybrid to
19/23 compatible ELF libraries; it is not currently an integrated result.
No signing, distribution, dependency-version rollback or automatic merge.

Next: resolve any remaining export and advisory blockers; then build the
three-component unsigned hybrid using the verified SQLite/QuickJS baseline,
compare the entire dependency graph and every native payload, and exercise
real Android decoding and extension/device tests before release consideration.
