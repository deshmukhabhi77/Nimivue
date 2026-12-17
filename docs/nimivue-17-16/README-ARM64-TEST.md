# Nimivue 17.16 — private ARM64 physical-device validation kit

**Version 1.0.1 (2002). Test only; do not publish.**

The kit contains the exact permanently signed ARM64 APK accepted by the 17.15.1 CI workflow, the original and rebuilt native playback runtime payloads, synthetic one-second WAV and H.264 MP4 fixtures, and a Windows PowerShell 5.1 test script. Its SHA-256 manifest covers every supplied file.

## Safe native smoke test (no installation)

1. Extract the entire kit to a folder on your Windows computer. Keep its directory layout.
2. Use Android SDK Platform Tools (ADB) from the official Android developer site. Android Studio is not required. If ADB is already installed, reuse it.
3. On an Android phone you own or are authorized to test, enable Developer options and USB debugging, connect with a data cable, and accept the debugging authorization prompt. Avoid connecting any other phones during the test. Optionally put the phone in airplane mode because this test uses local fixtures.
4. Open Windows PowerShell in the extracted folder. Run:
   
   ```powershell
   .\Run-ARM64-Test.ps1
   ```
   
   If ADB is not on PATH, point to its executable:
   
   ```powershell
   .\Run-ARM64-Test.ps1 -Adb "C:\platform-tools\adb.exe"
   ```
   
   If more than one authorized device appears, disconnect other devices or explicitly select your own with `-Serial`. If Windows blocks an unsigned script, inspect the script and follow your organization's approved script execution procedure; do not disable security controls.
5. The script validates local checksums, checks ARM64 userspace and Android page size, tests the unchanged baseline and rebuilt candidate using the same local media, verifies the files on the phone, and cleans up its uniquely named temporary folder.
6. Share the generated `Results-.../RESULT.json` and the two runtime text files with the maintainer. Logs omit the selected device serial on success; review any error text before sharing.

No installed app is modified. The script does not uninstall, clear data, root, collect account information, change system security settings, or perform OTA installation. It runs the native smoke executable from its separate temporary directory.

A PASS on a 4 KiB phone demonstrates ARM64 local native smoke only. Passing on a 16 KiB phone establishes actual 16 KiB runtime for this test scope, not full application compatibility.

## Optional manual application validation (separate from the native test)

If you want to test the **actual app**, first export any important library/settings data using Nimivue's own supported backup method. The included private test APK is signed with the existing permanent certificate. You may choose to install it through Android's normal installer if the device accepts it, but the script never installs it for you. Do not uninstall or downgrade the existing app just to force a test.

Record separately:
- App launches and opens More and Settings.
- Play your own local media; verify picture, audio, subtitle display, pause, seek, resume, and exit.
- Check existing library/settings remain visible without clearing data.
- Update shortcut opens, and version 1.0.1 (2002) is displayed.
- Record any crashes or regressions without sharing personal data.

Version code 2002 cannot be offered as a normal higher-version OTA to a phone already on 2002. The 2001 to 2002 controlled emulator OTA has passed; no physical OTA is claimed by this kit.

## Status

Physical-device runtime is pending until this kit is actually run. Licensing clearance and release approval remain pending. No GitHub Release has been published.
