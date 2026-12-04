# Offline evaluation

Run the pinned CPU detector against locally available, approved media. The evaluator reuses the backend decoder, model, threshold, and video aggregation. It loads the verified checkpoint from the model directory and runs one sample at a time.

## Manifest

Use a UTF-8 CSV with `sample_id`, `relative_path`, `media_type`, `ground_truth`, `source`, and `split`. `sample_id` must be unique across the manifest. Use `image` or `video` for `media_type` and `real` or `fake` for `ground_truth`. Both fields accept uppercase. Set `source` to a dataset name and version and use consistent split names. `group_id` is optional. Use it to identify related media, such as an original video and its manipulated variants. Keep whole groups in the same split when preparing the manifest.

Use dataset-relative paths with `/` separators. Absolute paths, parent traversal, and symlinks that resolve outside the dataset root are rejected. Each resolved media path must be unique across the entire manifest, including aliases that resolve to the same path. The evaluator rejects a nonempty `group_id` found in more than one split. Blank group IDs are allowed. Validation covers all splits before inference starts on the selected split. Extra columns are ignored. [example_manifest.csv](example_manifest.csv) illustrates the schema with placeholder paths.

These checks use resolved paths and declared group IDs. Copies and near-duplicates at different paths, or related media without a shared group ID, can still cross splits. Review the corpus provenance independently. The checks cannot establish independence from the pretrained model's original training dataset.

## Run

From the repository root, use an existing backend image with the locked dependencies and FFmpeg. The example mounts the checkout read-only and writes to a fresh report directory under the ignored `outputs/` directory. It assumes the checkpoint already exists under `models/artifacts/` in the layout described in the [model guide](../../models/README.md). Adjust the manifest and dataset paths for your approved corpus.

### Linux shell

```sh
mkdir -p outputs
docker run --rm --pull=never --network none \
  --mount "type=bind,src=$PWD,dst=/workspace,readonly" \
  --mount "type=bind,src=$PWD/outputs,dst=/reports" \
  --workdir /workspace --env PYTHONPATH=/workspace/backend \
  deepfake-detection-backend:latest python -m ml.evaluation.evaluate \
  --manifest /workspace/datasets/splits/test.csv \
  --dataset-root /workspace/datasets/raw \
  --models-dir /workspace/models \
  --output-dir /reports/baseline --split test
```

### Windows PowerShell

```powershell
$repo = (Get-Location).Path
$reports = Join-Path $repo 'outputs'
New-Item -ItemType Directory -Force -Path $reports | Out-Null

$dockerArgs = @(
  'run', '--rm', '--pull=never', '--network', 'none'
  '--mount', "type=bind,src=$repo,dst=/workspace,readonly"
  '--mount', "type=bind,src=$reports,dst=/reports"
  '--workdir', '/workspace', '--env', 'PYTHONPATH=/workspace/backend'
  'deepfake-detection-backend:latest', 'python', '-m', 'ml.evaluation.evaluate'
  '--manifest', '/workspace/datasets/splits/test.csv'
  '--dataset-root', '/workspace/datasets/raw'
  '--models-dir', '/workspace/models'
  '--output-dir', '/reports/baseline', '--split', 'test'
)
docker @dockerArgs
```

The default split is `test`. The evaluator honors the backend `DEEPFAKE_API_*` media and inference settings in its process environment. Keep the dataset stable during a run. For comparison across environments, record the Git commit, local Docker image ID, FFmpeg version, and the dataset version alongside the reports.

## Reports

- `predictions.csv` contains one row per selected sample in manifest order, with both class scores, the backend prediction, and the backend timings `processing_time_ms` and `inference_time_ms` on success. A failed row has empty score, prediction, and timing fields, with an error type and message. Missing or unreadable media count as failures.
- `metrics.json` contains the manifest SHA-256, selected split, checkpoint name and revision, weights SHA-256, package versions, effective limits, CPU thread count, fixed threshold (`fake_score >= 0.5`) and video aggregation. It reports separate image and video metrics, with `fake` as the positive class and one prediction per video.
- Each modality has a `latency` object with `mean`, `median`, `min`, `max`, and `p95` for each timing, in milliseconds. `processing_time_ms` covers backend media preparation, decoding, inference and aggregation. `inference_time_ms` covers model preprocessing and CPU inference, summed across sampled frames for a video. Statistics use successful samples only and are all JSON `null` when there are none. P95 uses nearest rank, the value at position `ceil(0.95 × n)` in the sorted timings, counting from 1.
- The confusion matrix uses `[real, fake]` for both axes, with ground truth on rows and predictions on columns. Accuracy, Precision, Recall and F1 use successfully scored samples. Coverage divides scored samples by attempted samples. Undefined ratios are JSON `null`, including coverage when a modality has no samples.

An invalid manifest, unavailable checkpoint, or existing output directory stops the run. A completed run writes both reports and exits with code `1` if every selected sample failed, or `0` if at least one was scored. Review coverage and failures before comparing metrics. Check split independence and upstream dataset overlap when preparing the corpus.

## Prepare the HiDF v1 pilot

The [HiDF v1 release](https://zenodo.org/records/16140829) is licensed CC BY-NC 4.0. After approval, run `.\ml\evaluation\download_hidf.ps1` in PowerShell on `feat/backend-evaluation`. It fetches the two video archives and official metadata only, totaling 1,559,823,811 bytes. Verified files are reused. An interrupted transfer retains its `.part` file and resumes by offset on rerun if the server supports it. A size or MD5 mismatch keeps the file for inspection. The script never automatically restarts a rejected partial transfer.

Prepare the corpus in the existing backend image. The checkout and verified source files are read-only in the container. Only the ignored processed-data directory is writable.

```powershell
$repo = (Get-Location).Path
$processed = Join-Path $repo 'datasets/processed'
New-Item -ItemType Directory -Force -Path $processed | Out-Null
$argsForDocker = @(
  'run', '--rm', '--pull=never', '--network', 'none'
  '--mount', "type=bind,src=$repo,dst=/workspace,readonly"
  '--mount', "type=bind,src=$processed,dst=/processed"
  '--workdir', '/workspace', '--env', 'PYTHONPATH=/workspace/backend'
  'deepfake-detection-backend:latest', 'python', '-m', 'ml.evaluation.prepare_hidf'
  '--archives-dir', '/workspace/datasets/raw/hidf-v1'
  '--output-dir', '/processed/hidf-v1/pilot'
)
docker @argsForDocker
```

The preparer verifies the official files before opening the archives. It assigns labels from the archives and joins each fake's documented base and donor IDs against the matching metadata roles. Pairing requires one unambiguous real member and verified metadata for both IDs. Connected components keep shared bases and donor image IDs together. Video and image IDs are separate namespaces. Optional `--reviewed-links` accepts a CSV with `kind,id,link`, where `kind` is `base` or `donor` and a shared `link` joins records whose source or identity has been independently verified.

The default seed is `mediatrace-hidf-v1`. The sampler ranks groups and their variants by SHA-256. It fills paired video and image quotas from separate groups, logs failed candidates, and advances in the same order for replacements. Images use a common seek up to 1 s for each pair, with a shared fallback at 0 s. A run can finish below its target while retaining equal class counts within each modality. `--image-pairs` and `--video-pairs` allow smaller targets. An existing pilot directory is preserved. Use a new output directory for every revised run.

Open the local `review.html` before inference. Verify facial visibility, the visual manipulation in the selected fake frames, official labels and provenance, and every cross-group flag in `near_duplicates.csv`. The 64-bit difference hash compares representative frames. It can miss similar content. Put rejected group IDs in a text file and rerun with `--exclude-groups` and a new output directory. When using identity links to regroup the corpus, review the new group IDs and flags again.

The pilot directory contains `test.csv`, `summary.json`, `provenance.csv`, `exclusions.csv` and the local media. Pass the pilot directory itself as `--dataset-root` when the evaluation is authorized. Keep the source archives, raw metadata and media out of Git. The image task measures frames from HiDF video face swaps. HiDF does not provide a complete identity or source map, and the pretrained checkpoint's training inventory is unavailable. Grouping and deduplication reduce overlap within the pilot. The dataset and model provenance leave possible overlap with pretraining or fine-tuning media.

## Paired face-crop development experiment

Use a fresh output directory and the verified local archives. With the preparation command above, replace the pilot `--output-dir` argument and add these arguments.

```powershell
'--output-dir', '/processed/hidf-v1/face-dev-01'
'--split', 'development'
'--exclude-provenance', '/workspace/datasets/processed/hidf-v1/pilot/provenance.csv'
'--seed', 'mediatrace-hidf-face-dev-v1'
'--image-pairs', '12', '--video-pairs', '6'
```

The development run writes `development.csv` and excludes candidate groups sharing known group, base or donor IDs with the historical pilot. It also rejects reuse of any exact archived source or prepared sample from the supplied provenance. Review the selected media locally before inference. Official archive labels supply ground truth. Appearance, source hashes and known identifiers provide limited evidence about identity and training-set overlap.

From the repository root, use the same read-only workspace and writable `outputs/` mounts as in the PowerShell evaluation command above.

```powershell
$repo = (Get-Location).Path
$reports = Join-Path $repo 'outputs'
New-Item -ItemType Directory -Force -Path $reports | Out-Null
$dockerArgs = @(
  'run', '--rm', '--pull=never', '--network', 'none'
  '--mount', "type=bind,src=$repo,dst=/workspace,readonly"
  '--mount', "type=bind,src=$reports,dst=/reports"
  '--workdir', '/workspace', '--env', 'PYTHONPATH=/workspace/backend'
  'deepfake-detection-backend:latest', 'python', '-B', '-m', 'ml.evaluation.compare_face_crop'
  '--manifest', '/workspace/datasets/processed/hidf-v1/face-dev-01/development.csv'
  '--dataset-root', '/workspace/datasets/processed/hidf-v1/face-dev-01'
  '--models-dir', '/workspace/models', '--split', 'development'
  '--output-dir', '/reports/hidf-v1-face-dev-ab-01'
)
docker @dockerArgs
```

Both arms score the same decoded image or the same frames at the production timestamps, with the pinned ViT, threshold 0.5, and mean video aggregation. The bundled OpenCV frontal Haar cascade uses grayscale, `scaleFactor=1.1`, `minNeighbors=5` and a minimum size of 24 × 24 pixels. It selects the largest valid box, then the nearest to the image center, then the first in lexicographic coordinate order. The square crop adds 20% of the face box's larger side on each side as bounds allow. A missing face, cascade error or geometrically unusable crop falls back to the full frame. A single synthetic warmup and alternating arm order help reduce measurement order effects.

`predictions.csv` contains one row per sample and arm. `frames.csv` contains matched scores, source-pixel boxes and fallback reasons. `metrics.json` records coverage, paired outcome changes, model and cascade identifiers, and each arm's metrics. Per-arm processing time estimates combine shared decode and orchestration with the measured arm work, including face detection and crop in the focused arm. Inference timing includes the ViT's input processing. These timings describe the paired CPU experiment and do not measure HTTP request latency. Use development results to decide whether to schedule an untouched confirmation run, with the preprocessing settings fixed before sampling it.
