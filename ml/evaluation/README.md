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
