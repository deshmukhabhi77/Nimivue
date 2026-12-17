param(
    [string]$Adb = "adb",
    [string]$Serial = ""
)
# Windows PowerShell 5.1 compatible. Test runs only when the user launches it.
# It does not install/uninstall apps, read app-private data, or root the device.
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Results = Join-Path $Root ("Results-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + [Guid]::NewGuid().ToString("N").Substring(0,6))
New-Item -ItemType Directory -Path $Results | Out-Null
$Remote = "/data/local/tmp/nimivue1716-" + [Guid]::NewGuid().ToString("N")
$script:SelectedSerial = ""
$remoteCreated = $false
$script:AdbExe = ""
$result = [ordered]@{
    experiment="17.16"; version="1.0.1"; version_code=2002
    physical_runtime="NOT_RUN"; physical_16k_runtime="NOT_RUN"
    sdk=""; abi=""; page_size_bytes=0
    baseline="NOT_RUN"; candidate="NOT_RUN"
    apk_installation="NOT_PERFORMED"; app_data="NOT_ACCESSED"
    test_scope="Local WAV and H264 MP4 EOF, native JNI loader, XML parser; not full app UI or physical OTA"
    status="FAIL"; failure_stage=""; failure_reason=""
}
$stage = "kit-integrity"
function Quote-WindowsArg([string]$Value) {
    if ($Value -ne "" -and $Value -notmatch '[\s"]') { return $Value }
    $v = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $v = [regex]::Replace($v, '(\\+)$', '$1$1')
    return ('"' + $v + '"')
}
function Invoke-Adb {
    param([string[]]$ArgList,[int]$Seconds=30)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $script:AdbExe
    $psi.Arguments = (($ArgList | ForEach-Object { Quote-WindowsArg $_ }) -join " ")
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    try {
        if (-not $p.Start()) { throw "ADB could not start." }
        $outTask = $p.StandardOutput.ReadToEndAsync()
        $errTask = $p.StandardError.ReadToEndAsync()
        if (-not $p.WaitForExit($Seconds * 1000)) {
            try { $p.Kill() } catch {}
            throw "ADB timed out after $Seconds seconds."
        }
        if (-not $outTask.Wait(5000) -or -not $errTask.Wait(5000)) { throw "ADB output did not finish within its bounded wait." }
        $stdout = $outTask.GetAwaiter().GetResult()
        $stderr = $errTask.GetAwaiter().GetResult()
        if ($p.ExitCode -ne 0) {
            throw ("ADB command failed (exit " + $p.ExitCode + "). " + $stderr.Trim())
        }
        return $stdout
    } finally { $p.Dispose() }
}
function Invoke-Device {
    param([string[]]$ArgList,[int]$Seconds=30)
    return Invoke-Adb -ArgList (@("-s",$script:SelectedSerial) + $ArgList) -Seconds $Seconds
}
function FileHash([string]$File) {
    return (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Mark([string]$Name) {
    Write-Host ("STAGE: " + $Name) -ForegroundColor Cyan
}
try {
    Mark $stage
    $rootAbs = [IO.Path]::GetFullPath($Root).TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    foreach ($line in Get-Content -LiteralPath (Join-Path $Root "SHA256SUMS.txt")) {
        if ($line -notmatch '^([a-f0-9]{64})  (.+)$') { throw "Malformed kit checksum record." }
        $expected = $Matches[1]
        $rel = $Matches[2]
        if ($rel -match '(^|/)\.\.(/|$)' -or [IO.Path]::IsPathRooted($rel)) { throw "Invalid kit checksum path." }
        $file = [IO.Path]::GetFullPath((Join-Path $Root ($rel.Replace("/",[IO.Path]::DirectorySeparatorChar))))
        if (-not $file.StartsWith($rootAbs,[StringComparison]::OrdinalIgnoreCase)) { throw "Kit checksum path escaped root." }
        if ((FileHash $file) -ne $expected) { throw "Kit checksum mismatch: $rel" }
    }
    $meta = Get-Content -Raw -LiteralPath (Join-Path $Root "KIT-METADATA.json") | ConvertFrom-Json
    if ($meta.version_code -ne 2002 -or $meta.publication_approved -ne $false) { throw "Unexpected test kit metadata." }
    $stage = "adb-connection"
    Mark $stage
    $command = Get-Command -Name $Adb -CommandType Application -ErrorAction Stop
    $script:AdbExe = $command.Source
    $deviceList = Invoke-Adb -ArgList @("devices") -Seconds 20
    $ready = @()
    foreach ($line in ($deviceList -split "`r?`n")) {
        if ($line -match '^([^\s]+)\s+device\s*$') { $ready += $Matches[1] }
    }
    if ($Serial) {
        if ($ready -notcontains $Serial) { throw "Requested device is not authorized and connected." }
        $script:SelectedSerial=$Serial
    } else {
        if ($ready.Count -ne 1) { throw "Connect and authorize exactly one physical device, or pass -Serial for the device you select." }
        $script:SelectedSerial=$ready[0]
    }
    if ($script:SelectedSerial -like "emulator-*") { throw "Physical ARM64 device required; emulator rejected." }
    $stage = "architecture-and-page-size"
    Mark $stage
    $abi = (Invoke-Device -ArgList @("shell","getprop ro.product.cpu.abi") -Seconds 15).Trim()
    $abilist = (Invoke-Device -ArgList @("shell","getprop ro.product.cpu.abilist") -Seconds 15).Trim()
    $qemu = (Invoke-Device -ArgList @("shell","getprop ro.kernel.qemu") -Seconds 15).Trim()
    $qemuBoot = (Invoke-Device -ArgList @("shell","getprop ro.boot.qemu") -Seconds 15).Trim()
    if ($qemu -eq "1" -or $qemuBoot -eq "1") { throw "Emulator detected; physical-device result refused." }
    if ($abi -ne "arm64-v8a" -or ($abilist -split ",") -notcontains "arm64-v8a") { throw "An ARM64 Android userspace is required." }
    $result.abi=$abi
    $result.sdk=(Invoke-Device -ArgList @("shell","getprop ro.build.version.sdk") -Seconds 15).Trim()
    $page=(Invoke-Device -ArgList @("shell","getconf PAGE_SIZE") -Seconds 15).Trim()
    if ($page -notmatch '^(4096|16384)$') { throw "Page size could not be established as 4096 or 16384 bytes." }
    $result.page_size_bytes=[int]$page
    Write-Host ("ARM64 Android API " + $result.sdk + "; page size " + $page + " bytes.")
    $stage="create-private-test-directory"
    Mark $stage
    Invoke-Device -ArgList @("shell","mkdir -p $Remote") -Seconds 30 | Out-Null
    $remoteCreated=$true
    foreach ($label in @("baseline","candidate")) {
        $stage=$label+"-runtime"
        Mark $stage
        $local=Join-Path (Join-Path $Root "runtime") $label
        $dest="$Remote/$label"
        Invoke-Device -ArgList @("shell","mkdir -p $dest") -Seconds 20 | Out-Null
        $hashes=@{}
        foreach ($f in Get-ChildItem -LiteralPath $local -File) {
            if ($f.Name -notmatch '^[A-Za-z0-9_.+-]+$') { throw "Unexpected runtime filename." }
            $hashes[$f.Name]=FileHash $f.FullName
            Invoke-Device -ArgList @("push",$f.FullName,"$dest/$($f.Name)") -Seconds 120 | Out-Null
        }
        Invoke-Device -ArgList @("shell","chmod 700 $dest/native-playback-smoke") -Seconds 15 | Out-Null
        $remoteHashes=Invoke-Device -ArgList @("shell","cd $dest && sha256sum *") -Seconds 60
        $observed=@{}
        foreach ($line in ($remoteHashes -split "`r?`n")) {
            if ($line -match '^([a-f0-9]{64})\s+([^\s]+)\s*$') { $observed[$Matches[2]]=$Matches[1] }
        }
        if ($observed.Count -ne $hashes.Count) { throw "Transferred file inventory mismatch." }
        foreach ($n in $hashes.Keys) {
            if (-not $observed.ContainsKey($n) -or $observed[$n] -ne $hashes[$n]) { throw "Transferred file hash mismatch: $n" }
        }
        ($remoteHashes.Trim() + "`n") | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $Results "$label-device-sha256.txt")
        $output=Invoke-Device -ArgList @("shell","cd $dest && LD_LIBRARY_PATH=$dest ./native-playback-smoke audio.wav video.mp4") -Seconds 150
        $output | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $Results "$label-runtime.txt")
        if ($output -notmatch '(?m)^PASS: JNI library loaded, XML parser, local audio and video playback EOF\s*$') { throw "$label runtime did not reach the required PASS marker." }
        $result[$label]="PASS"
        Write-Host ($label + " passed.") -ForegroundColor Green
    }
    $result.physical_runtime="PASS_ARM64_LOCAL_NATIVE_SMOKE"
    if ($result.page_size_bytes -eq 16384) { $result.physical_16k_runtime="PASS_ARM64_16K_LOCAL_NATIVE_SMOKE" }
    else { $result.physical_16k_runtime="NOT_TESTED_DEVICE_HAS_4K_PAGES" }
    $result.status="PASS"
} catch {
    $result.failure_stage=$stage
    $message=$_.Exception.Message
    if ($script:SelectedSerial) { $message=$message.Replace($script:SelectedSerial,"[device identifier omitted]") }
    $result.failure_reason=$message
    Write-Host ("FAILED at " + $stage + ": " + $_.Exception.Message) -ForegroundColor Red
} finally {
    if ($remoteCreated -and $script:SelectedSerial) {
        try { Invoke-Device -ArgList @("shell","rm -rf $Remote") -Seconds 30 | Out-Null } catch { Write-Warning "Could not remove the temporary test directory." }
    }
    $result | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 -LiteralPath (Join-Path $Results "RESULT.json")
    Write-Host ("Results saved to " + $Results)
}
if ($result.status -ne "PASS") { exit 1 }
Write-Host "PASS: physical ARM64 native playback smoke. Installed app and personal data were not modified." -ForegroundColor Green
