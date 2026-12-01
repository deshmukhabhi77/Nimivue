# Aniyomi Lab — Experiment 04: performance

Baseline: tested Experiment 03, commit `ccc506229b8f972886df9258e4fd51e455d1d7b7`.

## Changes

- Reuse sorted and filtered library results while searching; unchanged queries do not trigger new work. An empty or cleared query is handled immediately.
- Look up tracks for the current entry rather than rebuilding the tracker map for every entry.
- Avoid copying the entire category collection when retrieving a single page; avoid flattening the full library to test emptiness.
- Stable keys in anime and manga grids/lists retain composition identity when entries move. Use sets for repeated selection lookups.
- Cancel superseded anime global searches, use lifecycle-scoped search jobs, share the IO dispatcher with a five-source concurrency limit, and apply parallel source results atomically.
- On devices classified as low RAM, use four image fetchers and two decoders rather than eight and three; shorten the default image crossfade. Other devices keep their prior settings.
- Close HTTP responses and disk snapshots when the image has been transferred to a cache file; recycle native decoders even if decoding throws.
- Reuse the poster gradient and memoize the player chapter segment list, without duplicating segments on every playback-position update.

The database schema, content sources, playback engine, Android SDK target and visual design are not replaced. These are targeted code changes, not measured speedup claims. The existing private signing secret remains optional for experimental builds.

## Phone verification

Use the same phone, library, theme, network and sources for both builds. Back up experimental application data before changing builds, especially if signing keys differ.

1. Compare five cold launches after force-stopping the app. Record the time to visible library content.
2. Scroll through a large library and both carousels; test compact, comfortable, cover-only and list views.
3. Search by title, source, genre and exclusion syntax. Clear a search, change sort and category, and verify tracker/download filters.
4. Start two different global searches in succession; check all source results, navigation away and returning.
5. Open anime and manga with cached and uncached covers, including custom covers; check images after going offline.
6. Play an episode; test seek, chapters, subtitles, audio, gestures, picture-in-picture and the external-player setting.
7. Compare memory and frame timing if Android debugging or a macrobenchmark device is available. The repository has an existing macrobenchmark module.

Repeat the same steps after updating. A successful APK compile does not establish runtime performance gains.
