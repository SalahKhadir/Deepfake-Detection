# Train the MédiaTrace face classifier on Kaggle

Import `ml/training/mediatrace_training.ipynb` into a new Kaggle notebook. It fine-tunes ImageNet EfficientNet-B0 on face crops and exports a CPU-loadable binary classifier. The training target is a single image. A video score in MédiaTrace is an average over sampled frames.

## Start a run

1. In Kaggle, create a notebook and use **File → Import Notebook** to upload the IPYNB. The notebook contains its own training and preprocessing code.
2. Use **Add Input** to attach both datasets by their owner and slug. The Dagnelies publisher requires acceptance of the original DFDC competition rules before use. Keep HiDF, including the 30-sample baseline, outside this run. [Chuneeb dataset](https://www.kaggle.com/datasets/chuneeb/deepfake-detection-dataset-2026) · [Dagnelies dataset](https://www.kaggle.com/datasets/dagnelies/deepfake-faces) · [DFDC rules](https://www.kaggle.com/competitions/deepfake-detection-challenge/rules)
3. Select a GPU accelerator in session settings. Enable Internet for the first official torchvision weights download, or attach the matching ImageNet V1 checkpoint as a private input and set `OFFLINE_WEIGHTS` to its path. The notebook checks the expected torchvision filename hash prefix. URL image downloads have a separate, empty-by-default host allowlist.
4. Run through **Audit split membership, dimensions, failures and visual examples**. Check the mount paths, label cross-tab, crop examples and exclusions. The audit decodes the bundled images on CPU and can take time before the GPU becomes busy. If the directory name is ambiguous, set `ROOT_OVERRIDE` to the exact dataset root printed under mounted inputs. An unsupported schema is reported and excluded.
5. Run the remaining cells. The smoke run exercises head training, backbone fine-tuning and validation on the GPU. Its weights are discarded. If CUDA runs out of memory, restart with `BATCH=16` or `8`. Adjust `TUNE_EPOCHS` for the session budget. Select `ARCH='resnet18'` only if EfficientNet cannot execute. A fresh training run requires official pretrained weights for the selected architecture.
6. Save the executed version with outputs. Download `/kaggle/working/mediatrace-model.zip` after the CPU check passes. Keep the audit and checkpoints privately with the run if the dataset terms permit. Preserve the Kaggle environment version, dataset versions, configuration and manifest alongside the model.

## What the source metadata establishes

These are findings from the public file listings and CSVs. Eligibility, readability, crops and split sizes are measured again from the attached version.

| Source | Observed metadata | Treatment |
| --- | --- | --- |
| Chuneeb | The listing returned one file, `FINAL_DATASET.csv`. Its 6,557 records include `image_id`, `image_url`, `label`, `label_numeric`, `source`, `fake_method`, and `dataset_split`. All 2,790 REAL rows encode 1 and all 3,767 FAKE rows encode 0. | Convert from verified text labels to Real=0 and Fake=1. Preserve the published train/val/test assignments for eligible, nonconflicting groups. |
| Dagnelies | The listing includes `faces_224/<video stem>.jpg`. The inspected `metadata.csv` has 95,634 distinct `videoname` entries and columns `original_width`, `original_height`, `label`, and `original`. All 79,341 FAKE entries name an original video. The 16,293 REAL entries have an empty original. There is no split or identity column in this CSV. | Join by unambiguous stem. Link a clip and all of its variants even if its original image is absent. The publisher describes resized extracted DFDC faces. The notebook lists actual media extensions and previews pixels. |

**Chuneeb provenance changes the training decision.** Every FAKE record in the inspected CSV names StyleGAN3. Its URL hosts are DiceBear (2,499), Multiavatar (1,000), randomuser.me (198) and pravatar.cc (70). The links alone do not establish that a returned image is the claimed GAN face. The default run records these exclusions and uses eligible Dagnelies faces. To include Chuneeb, verify individual IDs, content, class and source-use terms, enter their string IDs in `REVIEWED_A_IDS`, and allow only the required hosts in `DOWNLOAD_HOSTS`. Review both classes for source bias. Downloads have bounded retries, time and size limits, image decoding, a session budget and a URL-keyed cache. Failures appear in the exclusions CSV. Treat the dataset card's CC0 declaration and upstream image permissions separately. [Chuneeb card](https://www.kaggle.com/datasets/chuneeb/deepfake-detection-dataset-2026) · [Dagnelies card](https://www.kaggle.com/datasets/dagnelies/deepfake-faces)

## Notebook organization and split rules

| Cells | Output or decision |
| --- | --- |
| Environment and discovery | Device, available memory, framework versions, directory and extension counts, metadata tables, label mappings and observed split values. |
| RGB decoding, URL acquisition and metadata matching | EXIF-oriented RGB, readable-file counts, image dimensions, validated labels, crop boxes and exclusions. |
| Grouping and visual audit | Full manifest, exact and near-match statistics, class counts by source and split, group-overlap assertions and training examples. |
| Model inputs and GPU smoke run | Class weights derived from the training partition, augmented training batches and deterministic evaluation inputs. |
| Two-phase training | Per-epoch losses, accuracy, validation balanced accuracy, fake precision/recall/F1, learning rate, resumable snapshots and an independent best checkpoint. |
| Internal test and export | Per-image probabilities, combined and source-specific metrics, plots, CPU reconstruction and checksummed download. |

The split unit is a connected group of video IDs, original-video references, available identity/manipulation IDs, shared URL references or matching images. Decoded RGB hashes detect exact copies across both sources. A 64-bit difference hash links full-image matches at Hamming distance zero or one. Links are computed before duplicate removal. Conflicting exact labels are excluded. A component spanning multiple official splits is excluded. Remaining unassigned components enter a seeded seven-fold stratified group split, with five folds for training and one each for validation and testing. The group-disjointness and unique-pixel assertions must pass.

The hash check can miss re-crops and larger edits. Separate videos can contain the same unidentified person. Face-detection failures and the original dataset's extraction process can bias coverage. Report exclusions and dataset-specific results alongside accuracy. An absent source has a test count of zero. Publication metadata counts include files that may subsequently fail decoding or face detection. No cross-corpus HiDF performance is measured by this notebook.

## Training and recovery

The default seed is 42 and batch size is 32. The first three epochs update the two-output head using AdamW at 0.001. The next ten epochs at most unfreeze EfficientNet's last three feature blocks at 0.0001. Frozen blocks stay in evaluation mode, including their BatchNorm statistics. CUDA training uses automatic mixed precision. Cross-entropy uses inverse-frequency weights when the training majority-to-minority ratio reaches 1.5. The scheduler reduces the learning rate on validation loss plateaus. Fine-tuning stops after three epochs without improvement. Minimum validation loss across both phases selects the checkpoint. Fake probability ≥ 0.5 is fixed before test evaluation.

Each completed epoch writes `/kaggle/working/checkpoints/epoch-NNN.pt` atomically. The highest completed epoch in **that run** is its latest snapshot. It includes the current weights, optimizer, scheduler, scaler, history, early-stopping state and best weights to date. `best.pt` is independently usable for evaluation. Use a fresh session/output directory for each experiment.

To resume, save a completed epoch file as private Kaggle output, attach it in the new session, and set `RESUME` to that file's mounted path. Reattach the same dataset versions and use the same configuration, review decisions and crop implementation. Rerun the cells from the top. The notebook reaudits the data, verifies its manifest fingerprint and recipe, restores the best weights, and continues at the next epoch. Each epoch seeds its own sampling and augmentation. The fine-tuning epoch ceiling may be extended. A changed batch size starts a new experiment. Session-local URL cache entries disappear unless retained separately.

## Model download and evaluation

The export directory is `/kaggle/working/mediatrace-model/`. The ZIP contains the Safetensors weights, model and preprocessing JSON, the exact OpenCV cascade XML, training history, manifest summary, metrics, predictions, training curves, confusion matrix, ROC and precision-recall plots, and `SHA256SUMS`. After extracting, run `sha256sum -c SHA256SUMS` from the export directory. The notebook reloads the bundle on CPU with `weights=None`, compares its deterministic crop tensor and both class probabilities against the selected GPU model, and records the measured difference.

The detailed manifest and exclusion records live under `/kaggle/working/mediatrace-audit/`. Use them to trace a prediction back to its group, original video and source. Keep checkpoints, datasets, cache and exports outside Git.

## Integration with the existing FastAPI service

After a successful export, implement the `Classifier.classify(PIL.Image) -> Scores` protocol in `backend/app/inference/analysis.py`. Load the bundle once at startup. Use the exported versions and SHA256SUMS to verify compatibility. For the default architecture, the CPU loader is:

```python
import json
import torch
from safetensors.torch import load_file
from torchvision.models import efficientnet_b0

cfg = json.loads((bundle / "model_config.json").read_text())
assert cfg["architecture"] == "efficientnet_b0"
model = efficientnet_b0(weights=None)
model.classifier[1] = torch.nn.Linear(model.classifier[1].in_features, cfg["num_classes"])
model.load_state_dict(load_file(str(bundle / "model.safetensors"), device="cpu"), strict=True)
model.eval()
```

Use the notebook's `face_box` function and the exported cascade XML. MédiaTrace already EXIF-orients and RGB-decodes image uploads. For both images and sampled video frames, detect on grayscale at up to 480 pixels on the long side, select the largest frontal face, expand its square by 1.3 and clip to bounds exactly as in the notebook. Reject a missing face with a handled `MediaError` (HTTP 422). Resize the crop to 224 × 224 with PIL bilinear interpolation, convert to CHW float in [0,1], and normalize using the exported mean and standard deviation. Under `torch.inference_mode()`, compute `real, fake = model(tensor.unsqueeze(0)).softmax(1)[0].tolist()` and return `Scores(real=real, fake=fake)`. Pin Safetensors as a direct backend dependency when adding the adapter.

Register a separate selection in `backend/app/inference/routing.py` and in the image/video model settings in `backend/app/core/config.py`. Return `SelectedDetector(classifier, ModelInfo(name=..., architecture=cfg["architecture"]))` with a model name identifying the specific trained artifact. Analysis responses already receive the selected route's metadata. The current readiness schema reports the image model only. Preserve the ViT routing option and baseline artifacts.

The existing `video_samples` and `decode_frame` functions in `backend/app/preprocessing/media.py` feed RGB frames to the classifier. The analysis service averages frame probabilities and uses the same 0.5 threshold. A frame without an eligible crop must surface as a handled failure under this policy. Validate image and video behavior separately on the reserved external data before selecting this model for production.
