# libxml2 2.13.9 source applicability review

Review date: 2026-12-12.

Baseline: GNOME libxml2 2.13.9, exact commit
[`04af2cabb9f859c198b8a553c028a87481199410`](https://github.com/GNOME/libxml2/commit/04af2cabb9f859c198b8a553c028a87481199410).

This document records an independent, read-only review of the 37 CVE records
saved for the Nimivue native-library repair. All source observations refer to
the exact baseline commit, read from Git rather than from a working tree with
backports applied. The review used advisory text, production-source diffs,
commit history, and official upstream issue and merge-request references.
It contains no executable inputs and does not claim runtime verification.

The saved OSV query for this commit returned only OSV-2021-777 and
OSV-2024-1209. A commit-only query is therefore insufficient to establish the
applicability of the later version-based CVEs below. Source applicability is
also distinct from the final Android artifact's reachability: Python bindings,
utilities, and optional library features require evidence from the real build.
This document is evidence, not an advisory suppression or binary clearance.

## Results

| Baseline result | Number of CVEs |
| --- | ---: |
| Fix present, verified by 2.13 branch ancestry | 10 |
| Older fix present, verified by source context; shallow history prevents ancestry proof | 1 |
| Affected source present; official later fix identified | 15 |
| Affected source present; no merged fix established in the reviewed evidence | 7 |
| Vulnerable implementation absent from pristine 2.13.9 | 3 |
| Outside the stated version range; exact underlying code fix not established | 1 |
| Total | 37 |

Four backport details require particular attention:

- CVE-2026-86137's bounds fix introduces the allocation-failure problem tracked
  as CVE-2026-86141. Include the follow-up fix in the same backport.
- CVE-2026-0992's nextCatalog deduplication introduces the missing-attribute
  problem tracked as CVE-2026-76781. Include the subsequent null-entry guard.
- CVE-2026-1757 is in the library's `debugXML.c` / `xmlShell` implementation on
  2.13.9 when debug support is enabled. The newer fix's location in `shell.c`
  does not establish that the old code is confined to a separate executable.
- CVE-2026-86143 needs checks in the old `xmlOutputBufferWriteEscape` as well
  as `xmlOutputBufferWrite` and `xmlOutputBufferFlush`. The newer upstream
  diff does not contain every callback site in the older branch. Validate
  the buffer size before narrowing it from `size_t` to `int`.

## Fixes already present

For the first ten CVEs, each listed maintenance-branch fix was verified as an
ancestor of the baseline. Distinct main-branch and maintenance-branch hashes
must not be treated as evidence that a fix is missing.

| CVE | Function or feature | Fix present in baseline |
| --- | --- | --- |
| CVE-2025-24928 | DTD diagnostic formatting | [055b382541c8b8ba12d8f0d709db7030e10e8135](https://github.com/GNOME/libxml2/commit/055b382541c8b8ba12d8f0d709db7030e10e8135) |
| CVE-2025-27113 | Explicit child-axis pattern compilation / xmlPatMatch | [1f37eedb589a1412090f72893d1cc3698692b7b5](https://github.com/GNOME/libxml2/commit/1f37eedb589a1412090f72893d1cc3698692b7b5) |
| CVE-2025-32414 | Python xmlPythonFileRead / xmlPythonFileReadRaw byte counts | [443a9c89115203e5bd88fb136e256267b90cb78e](https://github.com/GNOME/libxml2/commit/443a9c89115203e5bd88fb136e256267b90cb78e) |
| CVE-2025-32415 | XSD identity constraints, xmlSchemaIDCFillNodeTables | [384cc7c182fc00c6d5e2ab4b5e3671b2e3f93c84](https://github.com/GNOME/libxml2/commit/384cc7c182fc00c6d5e2ab4b5e3671b2e3f93c84) |
| CVE-2025-49794 and CVE-2025-49796 | Schematron name/report handling | [81cef8c5b5aec2acdf5707e57a6db0c8d1d0abca](https://github.com/GNOME/libxml2/commit/81cef8c5b5aec2acdf5707e57a6db0c8d1d0abca) |
| CVE-2025-49795 | Schematron null handling | [62048278a4c5fdf14d287dfb400005c0a0caa69f](https://github.com/GNOME/libxml2/commit/62048278a4c5fdf14d287dfb400005c0a0caa69f) |
| CVE-2025-6021 | xmlBuildQName size arithmetic | [17d950ae33c23f87692aa179bacedb6743f3188a](https://github.com/GNOME/libxml2/commit/17d950ae33c23f87692aa179bacedb6743f3188a) |
| CVE-2025-6170 | xmlShell command bounds in debugXML.c | [5e9ec5c107d3f5b5179c3dbc19df43df041cd55b](https://github.com/GNOME/libxml2/commit/5e9ec5c107d3f5b5179c3dbc19df43df041cd55b) |
| CVE-2025-7425 | Tree attribute atype ownership | [a489aca81b70169fd52cf7c8c34ef4e9ab97a7e7](https://github.com/GNOME/libxml2/commit/a489aca81b70169fd52cf7c8c34ef4e9ab97a7e7) |
| CVE-2025-9714 | XPath recursive depth preservation | The production change from [677a42645ef22b5a50741bad5facf9d8a8bc6d21](https://github.com/GNOME/libxml2/commit/677a42645ef22b5a50741bad5facf9d8a8bc6d21) is present. Old-commit ancestry was not established from the shallow local history. |

For CVE-2025-9714, baseline `xpath.c` preserves and restores `oldDepth` in
`xmlXPathRunEval`, `xmlXPathCtxtCompile`, and `xmlXPathEvalExpr`. These changes
match the official upstream fix's production diff. The upstream commit was
read from the GNOME mirror to distinguish source-context verification from
an ancestry assertion.

The 2025 formatting correction must not be used to clear CVE-2026-86140.
The latter fixes remaining opening/closing concatenations in a sibling
diagnostic function, as explained in its upstream commit message.

## Affected source present; later official fixes identified

The listed fixes are absent from the unmodified baseline. This table includes
binding and utility sources; it does not assert that every feature is built
into the Android shared library.

| CVE | Affected function or feature | Official fix and branch-specific notes |
| --- | --- | --- |
| CVE-2025-8732 | xmlParseSGMLCatalog recursive expansion | [4982ee83f91ed598de793b280c8990646726c440](https://github.com/GNOME/libxml2/commit/4982ee83f91ed598de793b280c8990646726c440). The old source recursively expands filenames without this hash-table deduplication. |
| CVE-2026-0989 | RelaxNG inclusion depth, xmlRelaxNGIncludePush / xmlRelaxNGLoadInclude | [66c52b3ac6c32ab112ec2a3bf41e6c30948be113](https://github.com/GNOME/libxml2/commit/66c52b3ac6c32ab112ec2a3bf41e6c30948be113). The include limit is absent. |
| CVE-2026-0990 | Recursive catalog URI delegation, xmlCatalogListXMLResolveURI | [ac6f0fde1476c41f59ad0c68ada3394599ebf2ae](https://github.com/GNOME/libxml2/commit/ac6f0fde1476c41f59ad0c68ada3394599ebf2ae). The old list resolver lacks this depth accounting. |
| CVE-2026-0992 | Repeated nextCatalog traversal | [4af23b523de5b72f27faf3e8e8a99dde5f7b82a2](https://github.com/GNOME/libxml2/commit/4af23b523de5b72f27faf3e8e8a99dde5f7b82a2), followed by [096402c942e9d9a049f283eb4e6da431289900e1](https://github.com/GNOME/libxml2/commit/096402c942e9d9a049f283eb4e6da431289900e1) and the null-entry guard [a34c084d7a576914c1424caabdaaf5e227bb39ef](https://github.com/GNOME/libxml2/commit/a34c084d7a576914c1424caabdaaf5e227bb39ef). |
| CVE-2026-11979 | xmlcatalog.c usershell command, argument, and argv bounds | Advisory commit [c2e233fc1b341685fc99621b2768b503f777a72e](https://github.com/GNOME/libxml2/commit/c2e233fc1b341685fc99621b2768b503f777a72e); local history contains the production-equivalent branch fix [cd48d441f8fb1cf84e74c393310b72e4534de435](https://github.com/GNOME/libxml2/commit/cd48d441f8fb1cf84e74c393310b72e4534de435). |
| CVE-2026-1757 | debugXML.c xmlShell whitespace-input leak | [5446460ad3229579c91506317fb80ab333d44414](https://github.com/GNOME/libxml2/commit/5446460ad3229579c91506317fb80ab333d44414). Port the newer shell.c change to the old debugXML.c implementation. |
| CVE-2026-6732 | xmlParseReference SAX callbacks under XSD reader validation | [ad0f009a8366860272acb8e05c41a401798f2855](https://github.com/GNOME/libxml2/commit/ad0f009a8366860272acb8e05c41a401798f2855). All four old text/cdata callback sites pass ctxt instead of ctxt->userData. |
| CVE-2026-74860 | Python pythonAttributeDecl reference ownership | [f41e1865781f74d1cadfe2fbdfeefed946026f12](https://github.com/GNOME/libxml2/commit/f41e1865781f74d1cadfe2fbdfeefed946026f12), linked to [issue 1076](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1076). The pin retains an extra Py_DECREF after PyList_SetItem steals the reference. The saved downstream patch carries the equivalent change. |
| CVE-2026-86137 | xmlFAParsePosCharGroup / regexp NXT bounds | [76fe08d97de88bfaef2f7d5cd27f11954cc5bee2](https://github.com/GNOME/libxml2/commit/76fe08d97de88bfaef2f7d5cd27f11954cc5bee2). Include the allocation-failure follow-up for CVE-2026-86141. |
| CVE-2026-86138 | xmlDictAddQString allocation arithmetic | [a4cba4b5b5a8c42e155ed42d2d2a44955465a2e4](https://github.com/GNOME/libxml2/commit/a4cba4b5b5a8c42e155ed42d2d2a44955465a2e4). The old source retains unchecked pool growth and combined-length arithmetic. |
| CVE-2026-86139 | xmlURIEscapeStr saturated xmlStrlen result | [8edbbdb09f24d26a2f900141fddc2b9d014f53b0](https://github.com/GNOME/libxml2/commit/8edbbdb09f24d26a2f900141fddc2b9d014f53b0). The guard after the length call is absent. |
| CVE-2026-86140 | xmlSnprintfElements opening/closing strcat calls | [d1686f91dbda141a752200419d35639fd6b38340](https://github.com/GNOME/libxml2/commit/d1686f91dbda141a752200419d35639fd6b38340). This remains distinct from the 2025 formatting correction. |
| CVE-2026-86142 | xmlXPtrEvalXPtrPart saturated length | [6b3a736c0edc74ceec3d82f5252499d7911b3a58](https://github.com/GNOME/libxml2/commit/6b3a736c0edc74ceec3d82f5252499d7911b3a58). The pre-allocation length guard is absent. |
| CVE-2026-86143 | Output callback length narrowing | [90f293ba74d28b1d570920382e707586f68ebf35](https://github.com/GNOME/libxml2/commit/90f293ba74d28b1d570920382e707586f68ebf35). Old WriteEscape has additional sites beyond those in the newer diff. |
| CVE-2026-86144 | xmlXIncludeProcess / xmlXIncludeProcessTree document flags | [b63cd517afecb76582dd9488c55e54ceaf50de61](https://github.com/GNOME/libxml2/commit/b63cd517afecb76582dd9488c55e54ceaf50de61). Both old wrappers pass zero flags. |

### Baseline observations relevant to porting

- In `debugXML.c`, `xmlShell` obtains a new `cmdline`, then continues on an
  empty parsed command without freeing that allocation. This is the path
  corrected by the newer shell fix.
- In `parser.c`, the affected first/last entity-text optimizations contain
  four calls to `characters` or `cdataBlock` with the parser context as the
  first argument. All four need the user-data correction.
- In `xmlIO.c`, `Write` assigns `xmlBufUse` into `int nbchars` twice;
  `WriteEscape` repeats both assignments; `Flush` passes `xmlBufUse` directly
  to its two callback branches. All six old sites need an appropriate check
  before narrowing. Applying only the newer diff is incomplete.

## Affected source present; no merged fix established

These seven findings remain unresolved by the evidence in this review.
An attached reference patch or a proposed merge request is not proof of
maintainer acceptance, correct backporting, or successful runtime validation.

| CVE | Affected behavior in the baseline | Official issue/proposal evidence |
| --- | --- | --- |
| CVE-2026-137067 | Reader setup resets/frees the document before clearing DTD validation state | [Issue 1163](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1163), [MR 503](https://gitlab.gnome.org/GNOME/libxml2/-/merge_requests/503); proposed patch commit 856a4c9c400540cb03aab8edfd5881090a0e700c. |
| CVE-2026-137068 | Reader reuse leaves faketext tied to the old document/dictionary | Same issue 1163 and MR 503 proposal. |
| CVE-2026-137069 | xmlTextReaderSetup resets mode but not reader->state | Same MR 503 proposal. The missing reset is visible in the pinned setup function. |
| CVE-2026-137072 | xmlTextReaderClose pops stale DTD state after a handed-out document is freed | [Issue 1208](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1208); reference patch 7a0fe187ae2859206d69ae190bf7b09357951452. |
| CVE-2026-137073 | xmlReaderNewWalker frees input without consulting allocs after Close released it | [Issue 1212](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1212); reference patch 81d0a790b9435b531277cc25dfa68c76f930dbe8. |
| CVE-2026-137074 | xmlTextReaderConstEncoding passes a context with null input to xmlGetActualEncoding | Same issue 1212; reference patch 16c4c78d8cf234e01729b51506903d1c5ded1407. |
| CVE-2026-137082 | SAX1-to-SAX2 context reuse can leave attallocs null while atts/maxatts suppress allocation | [Issue 1177](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1177); no fixing commit identified in the reviewed evidence. |

The saved issue 1163 and 1212 snapshots, updated on 2026-12-07, remained open.
Issue 1212's attachments were reference patches. The review does not infer
that an issue remaining open proves that no later fix exists; it records the
limits of the available evidence and the absence of those changes in the pin.

## Version and implementation scope corrections

| CVE | Result for pristine 2.13.9 | Evidence and limitation |
| --- | --- | --- |
| CVE-2026-137075 | Vulnerable implementation absent | [Issue 1213](https://gitlab.gnome.org/GNOME/libxml2/-/issues/1213) concerns the newer buf.c implementation. The advisory starts at 2.14.0. The pinned tree.c xmlBufferAddHead explicitly writes the final NUL on both successful paths. |
| CVE-2026-86141 | Absent initially; relevant after the CVE-2026-86137 backport | Original xmlRegNewParserCtxt checks xmlStrdup immediately and has no strlen call. The bounds fix introduces that call. Pair it with [e89a8aae4c9b40cdafcf66b3f9e57c62db37bb55](https://github.com/GNOME/libxml2/commit/e89a8aae4c9b40cdafcf66b3f9e57c62db37bb55). |
| CVE-2026-76781 | Absent initially; relevant after the CVE-2026-0992 backport | The old nextCatalog branch has no deduplication loop and checks entry before use. Pair the deduplication with [a34c084d7a576914c1424caabdaaf5e227bb39ef](https://github.com/GNOME/libxml2/commit/a34c084d7a576914c1424caabdaaf5e227bb39ef). The advisory's abbreviated c6324894 reference was not resolved in local history. |
| CVE-2026-6653 | Outside the stated older version range; exact code fix not established | [Official issue 1058](https://gitlab.gnome.org/GNOME/libxml2/-/work_items/1058). The saved advisory describes 2.9.11 through 2.11.0. Its OSV fixed SHA [f296934ade688baab79caf1c62a82149ad78accf](https://github.com/GNOME/libxml2/commit/f296934ade688baab79caf1c62a82149ad78accf) is the official 2.11.0 release commit, not the underlying code fix. Do not claim verified code-fix ancestry from that field. |

## Reproducibility and limits

Primary baseline source locations:

- [tree.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/tree.c): old buffer termination and attribute ownership.
- [xpath.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/xpath.c): recursive depth preservation.
- [xmlreader.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/xmlreader.c): reader setup, close, encoding, and walker behavior.
- [parser.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/parser.c) and [parserInternals.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/parserInternals.c): SAX callbacks, attribute allocations, reset, and encoding access.
- [catalog.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/catalog.c): old catalog traversal and entry handling.
- [xmlregexp.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/xmlregexp.c): original parser allocation and lookahead.
- [xmlIO.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/xmlIO.c): all legacy output callback sites.
- [debugXML.c](https://github.com/GNOME/libxml2/blob/04af2cabb9f859c198b8a553c028a87481199410/debugXML.c): library xmlShell implementation.

This review did not edit upstream sources, run vulnerability reproducers,
perform fuzzing, or validate Android execution. It does not establish that
the complete backport set preserves ABI, behavior, or feature availability.
Those checks belong to the build and integration evidence for the final
candidate. Any future advisory disposition should retain the raw advisory
and identify the exact reviewed source or patch evidence supporting it.
