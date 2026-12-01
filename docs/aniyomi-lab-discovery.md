# Default anime source — Experiment 05

On the Anime tab, open the three-dot menu and choose **Default anime source**. Select an installed, enabled online anime source. The Anime tab now opens Discover on a fresh app launch, with featured artwork, Continue watching from the saved library, Popular and Latest (when supported) from the selected extension. Use the Library chip for the original library view, including categories and selection. Select None — library only to disable discovery.

The source preference stores a source ID, not a package name, and is off by default. No particular extension or external recommendation service is bundled. The source's catalogue and ordering determine the titles shown. The app fetches only the first page of each supported listing, up to 12 entries per shelf, on the IO dispatcher. Successful results are cached in memory for five minutes while the screen model lives. Pull to refresh or use the menu to reload. See all opens the normal paginated Browse screen. Opening a title uses the existing local entry and detail-screen mechanism without marking it as a favorite.

Automatic discovery is suppressed in downloaded-only mode and incognito mode (including source-specific incognito). Disabled, missing or unsupported sources fail safely. Manga, updates and the existing player are unchanged.

Test on an empty and populated library, with two different enabled sources, switching to Library, refreshing and opening a title, switching sources, disabling a source, and testing offline and incognito modes. Confirm that titles are not added to favorites automatically. The optimized preview workflow and package ID remain unchanged. Main must remain untouched.

This commit also fixes the previous code formatting failure in AnimeLibraryPager.kt.
