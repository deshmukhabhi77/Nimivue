# Experiment 14 — production preflight review

Run: https://github.com/deshmukhabhi77/Nimivue/actions/runs/49551778578 (success). Source 30206c8fb021dd451435a0a444aac517f33676bd. Evidence artifact 16885823347. All five unsigned release APKs built; manifest and permission evidence collected. Native manifest SHA256 7c3d9a9fcf62c26e0a9d0d710c80df48c9c23c7a4f578979b7723dfd6d4b4c8a; external artifact manifest SHA256 69e187dd3029223ecbddae4653705ac73bfea1f55ded0b8e66ee55f59f9eec75. These are evidence, not approval hashes.

## Release decision

Existing beta package com.dhiyugata.nimivue.beta differs from stable com.dhiyugata.nimivue; beta updater strictly checks package, permanent beta certificate, increasing integer version and nimivue-beta-<code> tag with ABI-specific beta asset names and SHA256. Stable preflight version 133 cannot satisfy the existing beta policy. To preserve installations, prefer a continuity release using the existing beta package/certificate and a version above every distributed beta, with existing tag and asset contract; any later stable-channel transition requires explicit tested policy and migration. Alternatively maintain separate stable package and tested backup/restore migration, never claim in-place update. Do not change keys or package without explicit channel decision. Production key configuration and live feed were not verified; playback device tests pending.

Third-party review remains incomplete: exact corresponding source and build/relink obligations for GPL-enabled FFmpeg and native components must be resolved; critical native security risks require assessment. No signing authorization, release approval, tag or publication. No app code changes. Main untouched by this review.
