# Experiment 08 — visible Nimivue identity

- Show the N/play logo and NIMIVUE lettering on the existing native AMOLED launch splash. The drawable is a local vector with the combined art centered in the splash icon area.
- Display Nimivue in the regular Anime discovery and Anime/Manga library toolbars; retain source/category title below, plus the library count and existing actions.
- Keep search and selection modes unchanged. No additional splash activity, artificial delay, network fetch, animation loop or startup work. Existing Android splash timing, launcher label, version/package identity and user settings remain unchanged.
- Keep the original main branch untouched. Build a non-debuggable optimized beta on experiment-ui. Confirm splash masking and text legibility on Android 8–11 and Android 12+, regular/discovery tabs, search, selection, portrait/landscape and larger font sizes. Device checks are required even when CI passes.
- Experiment 07 was reported working on the maintainer's phone. Permanent signing and native license clearance remain production release gates.
