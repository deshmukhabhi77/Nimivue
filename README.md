<!-- Modified for Nimivue by Dhiyugata Systems (under Swaraj Enterprises). -->

<div align="center">

<img src=".github/assets/nimivue.svg" alt="Nimivue logo" width="112"/>

# Nimivue

**Discover. Watch. Read.**

AMOLED-first anime and manga library, discovery, reader and player.

**Dhiyugata Systems — under Swaraj Enterprises**  
Developer / Maintainer: **Abhishek Deshmukh**

[Website](https://deshmukhabhi77.github.io/Nimivue/) · [Changelog](CHANGELOG.md) · [Beta build status](https://github.com/deshmukhabhi77/Nimivue/actions) · [Privacy](PRIVACY.md) · [Release checklist](docs/NIMIVUE_RELEASE.md) · [Project credits](NOTICE)

</div>

## Current status

Nimivue is an independent modified fork of [Aniyomi](https://github.com/aniyomiorg/aniyomi), itself based on Mihon and Tachiyomi. It is not affiliated with or endorsed by those projects. The original main branch is retained; Nimivue development is on `experiment-ui`.

The new beta uses the separate Android application ID `com.dhiyugata.nimivue.beta`. The intended production ID is `com.dhiyugata.nimivue`. Beta builds are for maintainer testing and are available as GitHub Actions artifacts; a public stable release has not been approved. Previously published Aniyomi Lab APKs remain historical test builds.

## Extension setup

Read the [Nimivue extension installation guide](https://deshmukhabhi77.github.io/Nimivue/extensions.html). In the app, open More → Settings → Browse → How to add extensions. Choose only trusted, authorized repositories; extensions are executable third-party code. The first production distribution channel will be GitHub Releases.

## Features

- AMOLED dark theme and a cinematic discovery home with a rotating featured banner.
- User-selected enabled anime sources, preferred-source switching, and source-supported genres and trending listings.
- Local personalized suggestions, continue watching, library management and cached catalogue metadata.
- Anime player, manga reader, tracking, downloads, backup/restore and other inherited functionality.

Nimivue does not bundle anime, manga, source extensions or a content catalogue. Only use sources and content you are authorized to access. Source availability, artwork, network access and third-party accounts are independent of Nimivue.

## Testing

Android 8.0+; install the optimized ARM64 beta from the successful Actions run (sign in to GitHub and extract the artifact ZIP). Back up your existing Aniyomi Lab library first. The new package is a separate installation, so restore a compatible backup from within Nimivue and reselect your storage, sources and tracker accounts as needed.

Report reproducible Nimivue issues in this repository. Redact tokens, cookies, private URLs and personal data before sharing logs.

## Credits and license

Copyright © 2015 Javier Tomás  
Copyright © 2024 Mihon Open Source Project  
Copyright © 2024 Aniyomi Open Source Project

Nimivue modifications are maintained by Dhiyugata Systems, under Swaraj Enterprises, and Abhishek Deshmukh. The inherited application code remains available under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) for attribution and [third-party review](docs/THIRD_PARTY_REVIEW.md) for separate component licenses and outstanding native-binary/source obligations. This is not a claim that the whole APK is solely Apache-licensed.

Upstream contributors: [Aniyomi](https://github.com/aniyomiorg/aniyomi/graphs/contributors), [Mihon](https://github.com/mihonapp/mihon), and Tachiyomi.

Software is provided without warranty as described by the applicable open-source licenses.

## Experiment 07

See [production readiness notes](docs/NIMIVUE_EXPERIMENT_07.md) and [release runbook](docs/NIMIVUE_RELEASE.md). Stable publication remains gated on signing, licensing and device acceptance.

## Experiment 08 — visible launch branding

The existing native splash displays a Nimivue wordmark with the original N/play logo. The Anime discovery and Anime/Manga library app bars display Nimivue above their current source or category. Search, selection, navigation, startup duration and package IDs are unchanged. See [branding notes](docs/NIMIVUE_EXPERIMENT_08.md).

## Experiment 09 — release preparation

Experiment 08 compiled and passed CI, and the maintainer reported successful phone testing. App features are frozen for release preparation. [Experiment 09](docs/NIMIVUE_EXPERIMENT_09.md) adds evidence-only CI and stronger production approval checks. The ARM64 native inspection confirms a GPL-enabled FFmpeg binary; exact corresponding sources and a modified TorrServer tree remain outstanding. Production signing is owner-controlled and the first stable release is not published. [Signing setup without Android Studio](docs/NIMIVUE_SIGNING_WINDOWS.md).

## Experiment 10 — Nimivue identity and release evidence

Successful CI build #16 confirms the production application label Nimivue in every reported locale and ABI, and the downloaded evidence archive matches the recorded checksums. The new preflight enforces the product label. The [Experiment 10 review](docs/NIMIVUE_EXPERIMENT_10.md) records the evidence, outstanding source/licensing and signing gates, and the original rename plan. The owner completed the rename on 4 December 2026. Experiment 10.1 updates the app, repository and Pages source links; live Pages availability still needs confirmation. Stable distribution remains blocked pending review.

## Experiment 11 — final production readiness

[Experiment 10.2 beta](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47314107300) and [CI #19](https://github.com/deshmukhabhi77/Nimivue/actions/runs/47314107277) passed; maintainer reports the beta working. [Release readiness and evidence](docs/NIMIVUE_EXPERIMENT_11.md) records remaining owner signing, native corresponding-source, security/privacy and production acceptance gates. No stable APK has been published.
