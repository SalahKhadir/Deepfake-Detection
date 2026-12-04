# Locked HiDF confirmation replay

[preregistration.json](preregistration.json) is the byte-preserved protocol from the original run. It records the thresholds, selection seed, historical provenance hashes, runtime and artifact versions. The replay uses the baseline backend from the recorded commit and the frozen experimental modules. It leaves both the historical outputs and the production worker untouched. The versioned visual exclusion list reproduces the two pre-inference exclusions. Both previously sampled subsets, the original HiDF archives and the pinned models must be available locally.

From the repository root in Windows PowerShell, prepare a fresh replay directory under ignored `outputs/`. The paths are scoped to the replay. The preregistered Docker image must already be present.

```powershell
$repo = (Get-Location).Path
$scripts = Join-Path $repo 'ml/evaluation/confirmation'
$replay = Join-Path $repo 'outputs/hidf-confirmation-replay-01'
New-Item -ItemType Directory -Path $replay -ErrorAction Stop | Out-Null
$src = Join-Path $replay 'snapshot'
$processed = Join-Path $replay 'processed'
$reports = Join-Path $replay 'reports'
New-Item -ItemType Directory -Path $src,$processed,$reports | Out-Null
python -B (Join-Path $scripts 'materialize.py') $src
if ($LASTEXITCODE) { throw 'Frozen source verification failed' }
Copy-Item "$scripts/preregistration.json","$scripts/visual-exclusions.json" -Destination $reports
$image = 'sha256:5089ef3af8332a9051f322d27e4aaa2a3d248c04d70f1ce4947ac6ca14b5850e'
$common = @(
  'run', '--rm', '--pull=never', '--network', 'none', '--memory', '5g'
  '--mount', "type=bind,src=$src,dst=/workspace"
  '--mount', "type=bind,src=$repo/datasets/raw,dst=/workspace/datasets/raw,readonly"
  '--mount', "type=bind,src=$repo/datasets/processed/hidf-v1/pilot,dst=/workspace/datasets/processed/hidf-v1/pilot,readonly"
  '--mount', "type=bind,src=$repo/datasets/processed/hidf-v1/face-dev-01,dst=/workspace/datasets/processed/hidf-v1/face-dev-01,readonly"
  '--mount', "type=bind,src=$repo/models,dst=/workspace/models,readonly"
  '--mount', "type=bind,src=$repo/outputs,dst=/workspace/outputs,readonly"
  '--mount', "type=bind,src=$scripts,dst=/runner,readonly"
  '--mount', "type=bind,src=$reports,dst=/reports"
  '--workdir', '/workspace', '--env', 'PYTHONPATH=/workspace/backend:/workspace'
)
docker @common $image python -B /runner/history.py
if ($LASTEXITCODE) { throw 'Historical provenance verification failed' }
New-Item -ItemType Directory -Path (Join-Path $processed 'hidf-v1') | Out-Null
docker @common --mount "type=bind,src=$processed,dst=/processed" $image python -B /runner/prepare_confirmation.py --visual-exclusions
if ($LASTEXITCODE) { throw 'Confirmation preparation failed' }
```

Review the contact sheets and compare the regenerated manifest SHA-256 `f63e904fed3d968a98fb692d46a7dd4083a55fdaeda445a990925b5edf2b4a11` and provenance SHA-256 `47b361549e8e3452c5f634de296e02237a60e03bbfa66bfd5b95e58534a0f4a2` in `reviewed-dataset-lock.json`. The following commands evaluate the regenerated corpus using a read-only bind. The runtime check uses the original GenD development report for the corresponding modality.

```powershell
$lock = (Get-FileHash "$reports/reviewed-dataset-lock.json").Hash.ToLowerInvariant()
foreach ($modality in 'image','video') {
  docker @common --mount "type=bind,src=$processed/hidf-v1/gend-confirm-01-reviewed,dst=/workspace/datasets/processed/hidf-v1/gend-confirm-01-reviewed,readonly" $image python -B /runner/evaluate_confirmation.py --media-type $modality --lock-sha256 $lock
  if ($LASTEXITCODE) { throw "Frozen evaluation failed for $modality" }
}
```

Each modality's `metrics.json` reports the three criteria separately. The replay can reproduce the data and scores with the pinned environment. CPU wall-clock timing depends on hardware and concurrent activity.
