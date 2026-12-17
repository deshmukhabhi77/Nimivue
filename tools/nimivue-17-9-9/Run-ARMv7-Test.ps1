# Nimivue Experiment 17.9.9 - USB-only ARMv7 native runtime test.
# This is for an owned/authorized test device. No root, APK install, package
# commands, application storage access, network debugging or device setting writes.
[CmdletBinding()]
param(
    [string]$AdbPath = (Join-Path $PSScriptRoot 'platform-tools\adb.exe'),
    [switch]$RunTest,
    [switch]$ConfirmOffline
)
Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$ExpectedOld = '4df8b2e81690dd1393a94f65c18b41e5b91494b10b21415823a94ab6bb81018a'
$ExpectedNew = '3d32e37a745fd263c9391606e4cf11f0be1320e1108e72ad77fca88d6a486d0b'
$SourceZipDigest = '71fcdd90d734b0ab7616d92d597475f90cdfd1bdb9ca1295a784c4e66ad7fd1a'
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Write-TextFile([string]$Path, [string]$Value) {
    [IO.File]::WriteAllText($Path, $Value, $script:Utf8NoBom)
}
function Write-JsonFile([string]$Path, $Object) {
    Write-TextFile $Path (($Object | ConvertTo-Json -Depth 12) + "`n")
}
function Get-Sha([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
function Require([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Invoke-UsbAdb {
    param([Parameter(Mandatory=$true)][string[]]$Arguments, [switch]$AllowFailure)
    # -d selects one USB-connected device and refuses ambiguous or wireless targets.
    # Do not emit raw adb errors that may contain device identifiers.
    $savedPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $captured = @(& $script:AdbExe -d @Arguments 2>&1)
        $rc = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $savedPreference
    }
    $lines = @($captured | ForEach-Object { ([string]$_).Replace("`r",'') })
    $value = $lines -join "`n"
    if ($rc -ne 0 -and -not $AllowFailure) {
        throw ('USB ADB command failed ({0}), exit {1}. Check cable, authorization, and device state.' -f $Arguments[0], $rc)
    }
    [pscustomobject]@{ ExitCode=$rc; Text=$value }
}
function Read-DeviceValue([string]$Command) {
    (Invoke-UsbAdb -Arguments @('shell',$Command)).Text.Trim()
}
function Check-Offline {
    # Read-only checks. Never modify the user's wireless or radio settings.
    $airplane = Read-DeviceValue 'settings get global airplane_mode_on'
    $wifi = Read-DeviceValue 'settings get global wifi_on'
    $bluetooth = Read-DeviceValue 'settings get global bluetooth_on'
    Require (($airplane -eq '1') -and ($wifi -eq '0') -and ($bluetooth -eq '0')) 'Turn airplane mode ON and Wi-Fi and Bluetooth OFF, then retry.'
    $v4 = Invoke-UsbAdb -Arguments @('shell','ip route show default') -AllowFailure
    $v6 = Invoke-UsbAdb -Arguments @('shell','ip -6 route show default') -AllowFailure
    $v4Readable = ($v4.ExitCode -eq 0)
    $v6Readable = ($v6.ExitCode -eq 0)
    $defaultFound = ($v4Readable -and ($v4.Text -match '(?m)^\s*default\b')) -or ($v6Readable -and ($v6.Text -match '(?m)^\s*default\b'))
    Require (-not $defaultFound) 'A default network route is visible. Disable networking and USB tethering before testing.'
    [pscustomobject]@{
        airplane_on=$true; wifi_off=$true; bluetooth_off=$true
        user_confirmed_usb_only_and_tethering_off=$true
        ipv4_default_route_probe_readable=$v4Readable
        ipv6_default_route_probe_readable=$v6Readable
        default_route_detected=$false
        route_probe_complete=($v4Readable -and $v6Readable)
        scope='Read-only settings and available route probes; not an emulator firewall or proof of complete isolation.'
    }
}
function Check-LocalPayloads {
    $manifestPath = Join-Path $PSScriptRoot 'evidence\RUNTIME-PAYLOADS.json'
    Require ((Get-Sha $manifestPath) -eq '9f91e9891152163aa421782b1c67dc4842f93dffc1274db8b4fb007d34272afe') 'Manifest SHA-256 does not match the authenticated preparation artifact.'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    Require ($manifest.abi -eq 'armeabi-v7a') 'Wrong ABI manifest.'
    Require ($manifest.candidate_sha256 -eq $script:ExpectedNew) 'Unexpected ARM candidate.'
    Require (($manifest.old.'libc++_shared.so' -eq $script:ExpectedOld) -and ($manifest.new.'libc++_shared.so' -eq $script:ExpectedNew)) 'Runtime hash pins do not match.'
    $oldNames = @($manifest.old.PSObject.Properties.Name | Sort-Object)
    $newNames = @($manifest.new.PSObject.Properties.Name | Sort-Object)
    Require ((($oldNames -join '|') -eq ($newNames -join '|')) -and ($oldNames.Count -eq 25)) 'Unexpected payload inventory.'
    $changed = @($oldNames | Where-Object { $manifest.old.$_ -ne $manifest.new.$_ })
    Require (($changed.Count -eq 1) -and ($changed[0] -eq 'libc++_shared.so')) 'Unexpected payload changes.'
    foreach ($mode in @('old','new')) {
        $dir = Join-Path $PSScriptRoot ("runtime\" + $mode)
        $props = $manifest.$mode.PSObject.Properties
        $actual = @(Get-ChildItem -LiteralPath $dir -File | Sort-Object Name)
        Require ((@($actual.Name) -join '|') -eq (@($props.Name | Sort-Object) -join '|')) "Unexpected $mode file set."
        foreach ($prop in $props) {
            Require ($prop.Name -match '^[A-Za-z0-9_.+-]+$') 'Unsafe payload filename.'
            Require ($prop.Value -match '^[a-f0-9]{64}$') 'Invalid manifest checksum.'
            Require ((Get-Sha (Join-Path $dir $prop.Name)) -eq $prop.Value) "Local SHA-256 mismatch: $mode/$($prop.Name)"
        }
    }
    $actualConsumers = @(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'runtime\consumers.txt'))
    Require ((($actualConsumers -join '|') -eq (@($manifest.consumers) -join '|')) -and ($actualConsumers.Count -eq 7)) 'Native consumer list changed.'
    foreach ($consumer in $actualConsumers) { Require ($consumer -match '^lib[A-Za-z0-9_.+-]+\.so$') 'Unexpected native consumer filename.' }
    return $manifest
}

# Check local inputs first. No phone changes before the user opts into the full test.
$manifest = Check-LocalPayloads
Write-Host 'Verified both exact native runtime hashes and all 50 payload files.'
if (-not (Test-Path -LiteralPath $AdbPath -PathType Leaf)) {
    throw 'ADB not found. Extract official Windows Platform-Tools into platform-tools next to this script, or use -AdbPath.'
}
$script:AdbExe = (Resolve-Path -LiteralPath $AdbPath).Path
Require ([IO.Path]::GetFileName($script:AdbExe) -ieq 'adb.exe') 'Select the official Windows adb.exe.'
$null = Invoke-UsbAdb -Arguments @('start-server')
$state = (Invoke-UsbAdb -Arguments @('get-state')).Text.Trim()
Require ($state -eq 'device') 'Connect and authorize exactly one USB Android device.'
$uid = Read-DeviceValue 'id -u'
Require ($uid -eq '2000') 'Use an ordinary unprivileged ADB shell. This kit will not use root.'
$machine = Read-DeviceValue 'uname -m'
$abi32 = Read-DeviceValue 'getprop ro.product.cpu.abilist32'
$apiText = Read-DeviceValue 'getprop ro.build.version.sdk'
$api = 0
Require ([int]::TryParse($apiText,[ref]$api)) 'Cannot determine Android API level.'
$abis = @($abi32.Split(',') | Where-Object { $_ -ne '' })
$compatible = ($machine -in @('armv7l','armv8l','aarch64')) -and ($abis -contains 'armeabi-v7a') -and ($api -ge 26)
Write-Host "Android API: $api | CPU architecture: $machine | 32-bit ABIs: $abi32"
if (-not $compatible) {
    Write-Host 'BLOCKED: the device does not advertise the required ARMv7 32-bit Android ABI and API 26+.'
    exit 2
}
Write-Host 'PASS: device advertises ARMv7 / 32-bit support.'
if (-not $RunTest) {
    Write-Host 'CHECK ONLY: no files were copied to the phone and no runtime test was performed.'
    Write-Host 'For the full test put the owned test device offline, then run with -RunTest -ConfirmOffline.'
    exit 0
}
Require ($ConfirmOffline.IsPresent) 'Full testing requires -ConfirmOffline after enabling airplane mode and turning off Wi-Fi, Bluetooth and USB tethering.'
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + ([Guid]::NewGuid().ToString('N').Substring(0,8))
$results = Join-Path $PSScriptRoot ("Nimivue-1799-Results-" + $stamp)
New-Item -ItemType Directory -Path $results | Out-Null
$remoteRoot = '/data/local/tmp/nimivue-1799-' + ([Guid]::NewGuid().ToString('N').Substring(0,16))
Require ($remoteRoot -match '^/data/local/tmp/nimivue-1799-[a-f0-9]{16}$') 'Unexpected test path.'
$created = $false
$passed = $false
$stage = 'offline-preflight'
$failure = $null
$cleanup = 'not-needed'
$offlineChecks = @()
$result = [ordered]@{
    experiment='17.9.9'; abi='armeabi-v7a'; baseline_commit='9b0403509894fee6c6c610611b18932809c92704'
    baseline_sha256=$ExpectedOld; candidate_sha256=$ExpectedNew; source_payload_zip_sha256=$SourceZipDigest
    android_api=$api; cpu_architecture=$machine; supports_requested_abi=$compatible; unprivileged_usb_shell=$true
    app_version_preserved='1.0.1 (2002)'; apk_modified=$false; publication_approved=$false
    scope='Owned physical device, standalone synthetic native fixture; independent review required. Not an automatic CI integration gate.'
}
try {
    $offlineChecks += Check-Offline
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'evidence\RUNTIME-PAYLOADS.json') -Destination $results
    $stage = 'timeout-tool-check'
    $null = Invoke-UsbAdb -Arguments @('shell','command -v timeout')
    $stage = 'create-private-test-directory'
    $null = Invoke-UsbAdb -Arguments @('shell', "test ! -e '$remoteRoot' && mkdir '$remoteRoot'")
    $created = $true
    $null = Invoke-UsbAdb -Arguments @('shell', "chmod 700 '$remoteRoot'")
    foreach ($mode in @('old','new')) {
        $stage = "$mode-copy-and-hash"
        $guest = "$remoteRoot/$mode"
        $null = Invoke-UsbAdb -Arguments @('shell',"mkdir '$guest' && chmod 700 '$guest'")
        $hashLines = @()
        foreach ($prop in $manifest.$mode.PSObject.Properties) {
            $name = [string]$prop.Name
            $path = Join-Path (Join-Path $PSScriptRoot ("runtime\" + $mode)) $name
            $null = Invoke-UsbAdb -Arguments @('push',$path,"$guest/$name")
            $response = Invoke-UsbAdb -Arguments @('shell',"sha256sum '$guest/$name'")
            $actual = ($response.Text.Trim() -split '\s+')[0].ToLowerInvariant()
            Require ($actual -ceq [string]$prop.Value) "Device SHA-256 mismatch: $mode/$name"
            $hashLines += "$actual  $name"
        }
        Write-TextFile (Join-Path $results "$mode-guest-sha256.txt") (($hashLines -join "`n") + "`n")
        $null = Invoke-UsbAdb -Arguments @('shell',"chmod 700 '$guest/runtime-fixture'")
        $stage = "$mode-offline-check"
        $offlineChecks += Check-Offline
        $stage = "$mode-native-runtime"
        Write-Host "Running $mode standalone native runtime fixtures..."
        # Fixed, hash-verified consumer filenames; no user-controlled shell expressions.
        $consumers = (@($manifest.consumers) -join ' ')
        # Preserve diagnostics for non-zero return status. The binary never accesses app data.
        $response = Invoke-UsbAdb -Arguments @('shell',"cd '$guest' && LD_LIBRARY_PATH='$guest' timeout 240 '$guest/runtime-fixture' '$guest' $consumers") -AllowFailure
        $text = $response.Text.TrimEnd([char[]]"`r`n") + "`n"
        Write-TextFile (Join-Path $results "$mode-runtime.txt") $text
        Require ($response.ExitCode -eq 0) "$mode native fixture returned a failure; inspect the runtime result."
        $lines = @($text -split "`n")
        foreach ($label in @('32-bit process','supported guest page size','selected C++ runtime loaded','cross-DSO string','cross-DSO exception','cross-DSO virtual dispatch and RTTI','vector sort and allocation','overlapping string insert','overlapping memmove','regex','thread and cross-DSO TLS destruction','file write','file read','filesystem operations','native runtime fixture complete')) {
            Require ($lines -ccontains ("PASS: " + $label)) "Missing runtime PASS: $mode/$label"
        }
        foreach ($consumer in @($manifest.consumers)) {
            Require ($lines -ccontains ("PASS: load " + $consumer)) "Missing native consumer PASS: $mode/$consumer"
        }
    }
    $stage = 'compare-original-and-candidate'
    $offlineChecks += Check-Offline
    $oldHash = Get-Sha (Join-Path $results 'old-runtime.txt')
    $newHash = Get-Sha (Join-Path $results 'new-runtime.txt')
    $result['old_output_sha256'] = $oldHash
    $result['new_output_sha256'] = $newHash
    Require ($oldHash -eq $newHash) 'Original and rebuilt native runtime outputs differ.'
    $lines = @(Get-Content -LiteralPath (Join-Path $results 'new-runtime.txt'))
    $pages = @($lines | Where-Object { $_ -match '^PAGE_SIZE=(4096|16384)$' })
    Require ($pages.Count -eq 1) 'Guest page size was not verified.'
    $result['page_size'] = [int]($pages[0].Split('=')[1])
    $result['consumer_count'] = @($manifest.consumers).Count
    $passed = $true
    $stage = 'completed'
} catch {
    $failure = $_.Exception.Message
    Write-Host "TEST NOT PASSED: $failure" -ForegroundColor Red
} finally {
    if ($created -and ($remoteRoot -match '^/data/local/tmp/nimivue-1799-[a-f0-9]{16}$')) {
        # Remove only the unique directory this script created. Never touch app/user paths.
        try {
            $response = Invoke-UsbAdb -Arguments @('shell',"rm -rf -- '$remoteRoot'") -AllowFailure
            if ($response.ExitCode -eq 0) { $cleanup = 'completed' } else { $cleanup = 'failed-reconnect-device' }
        } catch { $cleanup = 'failed-reconnect-device' }
    }
    $result['passed_native_fixtures'] = $passed
    $result['status'] = if ($passed) { 'PASS_PENDING_INDEPENDENT_REVIEW' } else { 'NOT_PASSED' }
    $result['stage'] = $stage
    $result['failure'] = $failure
    $result['cleanup'] = $cleanup
    $result['offline_checks'] = @($offlineChecks)
    $result['ci_integration_authorized'] = $false
    Write-JsonFile (Join-Path $results 'PHYSICAL-RUNTIME-RESULT.json') $result
    $zip = $results + '.zip'
    try {
        Compress-Archive -Path (Join-Path $results '*') -DestinationPath $zip -CompressionLevel Optimal
        Write-Host "Return this evidence ZIP: $zip"
    } catch {
        Write-Host "Could not create ZIP. Return this results folder instead: $results"
    }
    if ($cleanup -eq 'failed-reconnect-device') { Write-Host "Test directory cleanup failed; reconnect the same test device. Only test path created: $remoteRoot" }
}
if ($passed) {
    Write-Host 'PASS: original and candidate runtime fixture outputs match exactly. Send evidence for review; signing is still blocked.' -ForegroundColor Green
    exit 0
}
exit 1
