# Original Android LibArchive PPMd8 headers

These public-domain headers are copied unchanged from libarchive commit
`b439d586f53911c84be5e380445a8a259e19114c`, the submodule recorded by
libarchive-android 1.1.4 (`2cd677774d88438d866b51252533b5432b18607c`).

- `archive_ppmd8_private.h`: Git blob `454b75f41f2517578d1eda65f321ffe3a7eb9b6e`
- `archive_ppmd_private.h`: Git blob `582803e5fd0f77064df9b0be577e12902d049fb5`

They are used only to compile an old-header test caller and compare every
context field's size and offset with the new implementation. They are not
compiled into the Android library or used to replace the current decoder.

Run the integration test with a checkout of libarchive
`7219b0134d771dc4b51bf86b4d01761b87398b1b`:

```sh
python3 scripts/nimivue_archive_compat.py --verify-source /path/to/libarchive /path/to/evidence
```

The test validates pinned source and fixture hashes, applies the actual patch,
builds the decoder as a shared library with LTO and section garbage collection,
checks all eleven exports, links the legacy caller, and decodes the single-file
and multi-file upstream PPMd8 ZIPX fixtures to their known lengths and CRC32s.
The Android build invokes the same verification automatically. This does not
replace the complete ARM64 library's strict export and ELF checks.
