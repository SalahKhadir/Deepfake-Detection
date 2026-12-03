# Run only after approval of these HiDF v1 files and their non-commercial use terms.
$ErrorActionPreference = 'Stop'
$repo = git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0 -or (git branch --show-current) -ne 'feat/backend-evaluation') {
    throw 'Run from the Deepfake-Detection checkout on feat/backend-evaluation.'
}
$raw = Join-Path $repo 'datasets/raw/hidf-v1'
New-Item -ItemType Directory -Force -Path $raw | Out-Null
$base = 'https://zenodo.org/records/16140829/files'
$files = @(
    @{Name='Real-vid.zip'; Bytes=842885152; MD5='ee53b75850a7f54b45d61a78085eda0a'}
    @{Name='Fake-vid.zip'; Bytes=715291222; MD5='708890ccaedc3a6cccee0c1d3e64a711'}
    @{Name='metadata.csv'; Bytes=1647437; MD5='36357e2e43ee9155e314c051c6eb45a8'}
)
foreach ($file in $files) {
    $finalPath = Join-Path $raw $file.Name
    $partialPath = "$finalPath.part"
    $complete = Test-Path -LiteralPath $finalPath
    $checkPath = if ($complete) { $finalPath } else { $partialPath }
    $have = if (Test-Path -LiteralPath $checkPath) { (Get-Item -LiteralPath $checkPath).Length } else { 0 }
    if (-not $complete -and $have -lt $file.Bytes) {
        Write-Output ("Downloading " + $file.Name + " from byte " + $have)
        $curlArgs = @(
            '--disable', '--fail', '--silent', '--show-error', '--location'
            '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '30'
            '--speed-limit', '1024', '--speed-time', '120', '--max-filesize', [string]$file.Bytes
            '--continue-at', '-', '--output', $partialPath, "$base/$($file.Name)?download=1"
        )
        curl.exe @curlArgs
        if ($LASTEXITCODE -ne 0) { throw "Download interrupted for $($file.Name), curl exit $LASTEXITCODE. Partial file retained." }
    }
    if ((Get-Item -LiteralPath $checkPath).Length -ne $file.Bytes) { throw "Size mismatch for $($file.Name)" }
    $md5 = (Get-FileHash -Algorithm MD5 -LiteralPath $checkPath).Hash.ToLowerInvariant()
    if ($md5 -ne $file.MD5) { throw "MD5 mismatch for $($file.Name). Kept file for inspection." }
    if (-not $complete) { Move-Item -LiteralPath $partialPath -Destination $finalPath }
    Write-Output ("Verified " + $file.Name + " " + $file.Bytes + " " + $md5)
}
