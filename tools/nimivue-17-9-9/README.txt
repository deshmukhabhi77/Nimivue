NIMIVUE EXPERIMENT 17.9.9 - PHYSICAL ARMv7 RUNTIME TEST KIT
===========================================================
Version 1.0.1 (2002) | Private test only | No APK installation or publication

This kit uses the exact original and candidate ARMv7 native runtime payloads
verified in the successful 17.9.6 preparation job. Existing app, signing key,
OTA, and main branch remain untouched. Only a standalone native fixture runs.

1. On your Windows PC, obtain Google's official standalone Platform-Tools:
   https://developer.android.com/tools/releases/platform-tools
   Download the Windows ZIP. Extract its platform-tools folder alongside
   Run-ARMv7-Test.ps1 (or provide an explicit -AdbPath to adb.exe).
   Android Studio and a rooted device are NOT required.

2. Use an owned/authorized test Android device. It must run Android 8.0/API 26
   or newer AND advertise armeabi-v7a in its 32-bit supported ABI list.
   In Settings, enable Developer options and USB debugging. Connect via USB.
   Unlock the device and accept the debugging authorization for your own PC.
   Do not enable wireless debugging. Connect only one USB Android device.

3. Open Windows PowerShell 5.1 in this extracted folder. Use the read-only
   compatibility check first (no test files copied to the phone):
     powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ".\Run-ARMv7-Test.ps1"
   If Windows marks the downloaded script as blocked, verify the kit hash and
   use Unblock-File on this specific trusted script only; do not change your
   system-wide execution policy. If using ADB elsewhere, add:
     -AdbPath "C:\path\to\platform-tools\adb.exe"

4. If the compatibility check passes, put the dedicated test device OFFLINE:
   airplane mode ON, Wi-Fi OFF, Bluetooth OFF, USB tethering OFF.
   Keep USB debugging authorized. Run the standalone fixture test:
     powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ".\Run-ARMv7-Test.ps1" -RunTest -ConfirmOffline
   The script validates the exact manifest and all 50 payload file hashes.
   It creates one uniquely named directory under /data/local/tmp, verifies
   copied bytes, runs original and rebuilt tests, compares outputs, then
   removes only that test directory. It does not install/update Nimivue or
   access its data, request root, or change device settings. No real accounts
   or media are used. If a permission or ABI check blocks execution, stop.
   Do not bypass Android security restrictions. Revoke USB debugging after use
   if you do not need it.

5. Return the generated Nimivue-1799-Results-*.zip in chat. Review the contents
   before sharing; the kit records ABI/API, hashes, synthetic test output and
   offline checks, not device serials or application data. If ZIP creation
   fails, return the results folder instead. Do not share signing keys.

PASS_PENDING_INDEPENDENT_REVIEW means the original and candidate standalone
native test outputs matched on an actual device. It is NOT publication or
signing approval, a test of the full application, or proof of a 16 KB physical
device unless the evidence actually reports 16 KB pages. Route probes and
offline settings are reported separately from the previous emulator firewall
gate. The results must be independently reviewed before the next integration
experiment. The successful x86 runtime evidence remains separate.

PINNED SOURCE
Preparation run 50024738523, successful job 154206921087
Original artifact 17102370657 (nimivue-17-9-6-payload-armeabi-v7a)
Source archive SHA-256:
71fcdd90d734b0ab7616d92d597475f90cdfd1bdb9ca1295a784c4e66ad7fd1a
Original ARMv7 libc++_shared SHA-256:
4df8b2e81690dd1393a94f65c18b41e5b91494b10b21415823a94ab6bb81018a
Candidate ARMv7 libc++_shared SHA-256:
3d32e37a745fd263c9391606e4cf11f0be1320e1108e72ad77fca88d6a486d0b
Complete corresponding-source/licensing review remains open.
