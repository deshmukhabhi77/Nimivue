# Owner-only signing of verified ARM64 candidate. Windows PowerShell 5.1.
param(
    [Parameter(Mandatory=$true)][string]$UnsignedApk,
    [Parameter(Mandatory=$true)][string]$ExpectedApkSha256,
    [Parameter(Mandatory=$true)][string]$ExpectedCertSha256,
    [Parameter(Mandatory=$true)][string]$BuildTools,
    [string]$Keystore = (Join-Path $HOME '.nimivue-signing\nimivue-release.p12'),
    [string]$Alias = 'nimivue',
    [string]$OutputApk = (Join-Path (Get-Location) 'nimivue-1.0.0-arm64-private.apk')
)
$ErrorActionPreference = 'Stop'
function Assert-Exit($message) { if ($LASTEXITCODE -ne 0) { throw $message } }
function Normalize-Sha($value) {
    $v = ($value -replace '[:\s]', '').ToLowerInvariant()
    if ($v -notmatch '^[a-f0-9]{64}$') { throw 'Expected a SHA-256 digest.' }
    return $v
}
$expected = Normalize-Sha $ExpectedApkSha256
$cert = Normalize-Sha $ExpectedCertSha256
$inputPath = (Resolve-Path -LiteralPath $UnsignedApk).Path
$keyPath = (Resolve-Path -LiteralPath $Keystore).Path
$outputPath = [IO.Path]::GetFullPath($OutputApk)
if (Test-Path -LiteralPath $outputPath) { throw 'Will not overwrite any existing APK.' }
if ($inputPath -eq $outputPath) { throw 'Input and output must differ.' }
if ((Get-FileHash -LiteralPath $inputPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
    throw 'Unsigned APK hash does not match reviewed Actions evidence.'
}
$signer = Join-Path $BuildTools 'apksigner.bat'
$zipalign = Join-Path $BuildTools 'zipalign.exe'
$aapt = Join-Path $BuildTools 'aapt.exe'
function Check-ApkIdentity($apk) {
    $badging = (& $aapt dump badging $apk) -join [Environment]::NewLine
    Assert-Exit 'APK manifest read failed.'
    if ($badging -notmatch "package: name='com\.dhiyugata\.nimivue' versionCode='133' versionName='1\.0\.0'" -or
        $badging -notmatch "(?m)^application-label:'Nimivue'\s*$" -or
        $badging -match '(?m)^application-debuggable' -or
        $badging -notmatch "(?m)^native-code: 'arm64-v8a'\s*$") {
        throw 'Unexpected package, version, ABI, label or debuggable APK.'
    }
    & $zipalign -c -P 16 4 $apk
    Assert-Exit 'APK ZIP alignment failed.'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
function Native-Manifest($apk) {
    $archive = [IO.Compression.ZipFile]::OpenRead($apk)
    try {
        $rows = @()
        $names = @{}
        foreach ($entry in $archive.Entries) {
            if ($entry.FullName -notmatch '^lib/.*\.so$') { continue }
            if ($entry.FullName -notmatch '^lib/arm64-v8a/[^/]+\.so$' -or $names.ContainsKey($entry.FullName)) {
                throw 'Unexpected or duplicate native library.'
            }
            $names[$entry.FullName] = $true
            $stream = $entry.Open()
            $sha = [Security.Cryptography.SHA256]::Create()
            try { $hash = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
            finally { $stream.Dispose(); $sha.Dispose() }
            $rows += "$($entry.FullName) $($entry.Length) $hash"
        }
        if ($rows.Count -ne 23) { throw 'Native library inventory mismatch.' }
        return ($rows | Sort-Object)
    } finally { $archive.Dispose() }
}
Check-ApkIdentity $inputPath
$before = @(Native-Manifest $inputPath)
$temp = "$outputPath.$([Guid]::NewGuid().ToString('N')).tmp.apk"
try {
    Write-Host 'Enter keystore password at apksigner prompt. Existing permanent key only.'
    & $signer sign --ks $keyPath --ks-key-alias $Alias --out $temp $inputPath
    Assert-Exit 'Signing failed. No debug-key fallback.'
    Check-ApkIdentity $temp
    $result = (& $signer verify --verbose --print-certs $temp) -join [Environment]::NewLine
    Assert-Exit 'APK signature verification failed.'
    $certMatches = [regex]::Matches($result, '(?m)^Signer #\d+ certificate SHA-256 digest:\s*([a-fA-F0-9:]+)\s*$')
    if ($certMatches.Count -ne 1 -or (Normalize-Sha $certMatches[0].Groups[1].Value) -ne $cert) {
        throw 'Signing certificate mismatch. Do not install.'
    }
    $after = @(Native-Manifest $temp)
    if (Compare-Object $before $after) { throw 'Signing changed native library bytes.' }
    Move-Item -LiteralPath $temp -Destination $outputPath
    Get-FileHash -LiteralPath $outputPath -Algorithm SHA256
    Write-Host 'Signed owner-only test candidate verified. Do not publish.'
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force }
}
