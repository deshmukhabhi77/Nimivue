# Aniyomi Lab — Experiment 04B: smooth build

The tested Debug #7 build was reported less smooth than the original Aniyomi app. No frame-time trace or benchmark has been collected, so the specific source of jank is not yet proven.

The former downloadable APK was built with assembleDebug. The original release enables code/resource shrinking and R8 optimization. The new workflow builds the existing release-derived Preview variant using `-Plab-optimized`, retains the experimental `xyz.jmir.tachiyomi.mi.dev` application ID and debug signing configuration, and checks that the packaged APK is non-debuggable and signed. The release rules preserve extension-facing APIs. The official application remains separate.

The updated home renders featured artwork, continue watching, recently added and the library heading as independent lazy items. Cover transitions are shorter, tab transitions no longer scale whole screens, and the anime detail backdrop no longer uses a GPU blur. Settings > Appearance > Cinematic anime library controls the extra dashboard sections; turning it off keeps the original library layouts and the AMOLED styling.

Compare both settings on the same phone and library, including cold startup, scrolling, search and video controls. Compare the non-debuggable build with the official release rather than comparing a debuggable APK with a release APK. No actual FPS or latency improvement is claimed until measured.

A persistent signing secret is still optional. Back up before changing signing certificates. Use only the experimental app for reinstalling, not the original Aniyomi.
