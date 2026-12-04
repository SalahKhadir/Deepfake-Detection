# GenD development comparison

This experiment uses the existing `face-dev-01` split. The production ViT, backend API and historical reports keep their original configuration. Video scores use the mean of the production sampler's frame probabilities. The fixed threshold is 0.5 and the positive class is Fake.

## Local artifacts

Place only these files in the ignored `models/artifacts/gend-ab/` directory. The GenD checkpoint and YuNet weights are MIT-licensed. The OpenAI CLIP release supplies the structural and image processor configurations. The total is 1,216,165,777 bytes.

| Local file | Official artifact | Bytes | Expected SHA-256 |
| --- | --- | ---: | --- |
| `model.safetensors` | [GenD revision 891ce01](https://huggingface.co/yermandy/GenD_CLIP_L_14/blob/891ce014a0308386c4d7d25b3dcf436a22db5504/model.safetensors) | 1215928160 | `d76f0bdfd74a29fe1b1c1b84a80ac92486993e426878e8c7a3944281fbb96833` |
| `gend_config.json` | [GenD configuration](https://huggingface.co/yermandy/GenD_CLIP_L_14/blob/891ce014a0308386c4d7d25b3dcf436a22db5504/config.json) | 193 | `7f2761e13678191774a152121f1630d19baa33a74216dd264d54445d96b16229` |
| `face_detection_yunet_2023mar.onnx` | [OpenCV YuNet revision 3cc26e7](https://huggingface.co/opencv/face_detection_yunet/blob/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/face_detection_yunet_2023mar.onnx) | 232589 | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `clip_config.json` | [OpenAI CLIP configuration at 32bd642](https://huggingface.co/openai/clip-vit-large-patch14/blob/32bd64288804d66eefd0ccbe215aa642df71cc41/config.json) | 4519 | `8a09b467700c58138c29d53c605b34ebc69beaadd13274a8a2af8ad2c2f4032a` |
| `clip_preprocessor_config.json` | [OpenAI CLIP processor configuration](https://huggingface.co/openai/clip-vit-large-patch14/blob/32bd64288804d66eefd0ccbe215aa642df71cc41/preprocessor_config.json) | 316 | `910e70b3956ac9879ebc90b22fb3bc8a75b6a0677814500101a4c072bd7857bd` |

The adapter loads strictly on CPU in FP32. It loads all released tensors, including the projection supplied by the checkpoint. GenD's official forward uses the CLIP pooled token directly, L2 normalization, and its trained two-logit head with Fake at index 1. The smoke run compares normalization and logits against a local evaluation of the authors' forward, with the Transformers CLIP image processor and the same verified checkpoint. The public release supplies no fixed expected logits. [Official implementation](https://github.com/yermandy/GenD/blob/main/src/hf/modeling_gend.py) · [Label order in the authors' demo](https://github.com/yermandy/GenD/blob/main/app/run.py)

## Alignment and comparison

- A scores the original frame with the production ViT.
- B scores the aligned RGB crop with the production ViT.
- C scores the exact same crop with GenD. CLIP preprocessing uses bicubic resize, center crop to 224 × 224 and the published normalization.

The published GenD setup uses RetinaFace. This experiment substitutes OpenCV YuNet on CPU and retains the authors' five-landmark template, 1.3× framing, LMEDS partial-affine fit and bilinear warp. It chooses the largest valid box, with center distance, confidence and coordinates as deterministic tie breakers. YuNet uses a confidence threshold of 0.5, NMS of 0.3 and a maximum detector input side of 640 pixels. An unusable face or degenerate fit falls back to the original RGB frame for both B and C and is logged. The experiment uses the production video frame sampler. The paper's protocol uses 32 frames per video. [GenD paper](https://openaccess.thecvf.com/content/WACV2026/papers/Yermakov_Deepfake_Detection_that_Generalizes_Across_Benchmarks_WACV_2026_paper.pdf) · [Alignment implementation](https://github.com/yermandy/GenD/blob/main/detector.py) · [YuNet license](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet#license)

## Run offline on CPU

From the repository root in Windows PowerShell, use the existing Docker image and read-only mounts. Run smoke for both modalities first. After both runs pass, set `$phase = 'development'` and rerun the block for the full development set. Use a fresh output path for any repeat.

```powershell
$repo = (Get-Location).Path
$image = 'sha256:5089ef3af8332a9051f322d27e4aaa2a3d248c04d70f1ce4947ac6ca14b5850e'
$phase = 'smoke'
$flags = if ($phase -eq 'smoke') { @('--smoke') } else { @() }
$root = '/workspace/datasets/processed/hidf-v1/face-dev-01'
foreach ($media in 'image', 'video') {
    docker run --rm --pull=never --network none --memory 5g `
      --mount "type=bind,src=$repo,dst=/workspace,readonly" `
      --mount "type=bind,src=$repo/outputs,dst=/reports" `
      --workdir /workspace --env PYTHONPATH=/workspace/backend `
      $image python -B -m ml.evaluation.compare_gend `
      --manifest "$root/development.csv" --dataset-root $root --models-dir /workspace/models `
      --media-type $media --output-dir "/reports/hidf-v1-gend-dev-01/$phase/$media" @flags
    if ($LASTEXITCODE -ne 0) { throw "GenD $phase failed for $media" }
}
```

The smoke run scores a complete real/fake pair per modality, checks reference parity on each of its frames and stops on unexpected model errors or process peak RSS above 4096 MiB. The report lists loading time, per-arm latency, attempted coverage and the peak RSS of the shared process for each modality. Processing time estimates shared decode plus arm-specific work, counting face preprocessing in B and C. The smoke's separate parity pass is outside the timed comparison. AUROC uses half credit for tied scores. The confusion matrix uses true classes as rows and predictions as columns in real/fake order. Derived reports belong in ignored `outputs/`.
