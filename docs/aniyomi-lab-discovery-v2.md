# Experiment 06 — Discovery Plus

Starting from the phone-tested optimized Build #9, this experiment retains the same package ID, R8 release-style build, AMOLED theme, library, playback and manga behavior.

- Featured: up to five items, manually swipeable and auto-advancing every six seconds while visible and the app is foregrounded. No advance during dragging. Disable auto-slide in Appearance.
- Preferred sources: check extra installed sources in Default anime source, then select the default by tapping its name. Switch between them using chips. Only the currently selected source fetches data, not every preferred source simultaneously.
- Trending: only shown if an extension offers an explicit trending value in its sort/order selector. Popular is never falsely renamed Trending.
- Genres: group titles whose existing metadata supplies genres; if the extension exposes genre filters, show genre chips opening the original paginated source browser. No automatic fetch per genre.
- For you: genre matching against saved anime and viewing progress. Watched genres are weighted higher, favorites and duplicate candidates are excluded, and only the active source's catalogue is ranked. No separate AI service or viewer profile is uploaded. Disable in Appearance.
- Offline catalogue: private, evictable cache of up to eight source snapshots, each capped at 1 MiB and seven days. Normal Coil image cache is reused; artwork is not guaranteed offline and episodes are not downloaded by this feature. No extension-specific memo, viewing history or streams are stored in the catalogue snapshots. Cached titles use the existing details flow and may need an online metadata refresh.
- Signing: existing private keystore support now has optional strict enforcement, certificate fingerprint validation and published SIGNING.txt. The repository owner must configure the private secret once using the signing guide. A temporary signing build is allowed until that setup is complete.

Verification: open Discover cold and warm, switch among preferred sources, swipe and observe automatic advancement, scroll offscreen and background the app, disable auto-slide, test unsupported Trending/genre sources, watch or save anime to test local recommendations, turn off personalization, reload after disconnecting from the network, try missing/disabled sources and incognito/downloaded-only mode. Test detail navigation, playback, Library and Manga. Compare frame smoothness with Build #9. No measured performance or compatibility improvement is claimed before phone testing.
