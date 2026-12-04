# Model artifacts

The recommended [Compose setup](../README.md#run-with-docker) needs both the ViT and GenD artifact sets installed before startup. A ViT-only configuration needs the ViT artifacts.

## MVP detector

The team uses the published `dima806/deepfake_vs_real_image_detection` checkpoint under Apache 2.0, pinned to `29e4cf9efc543845610045f6ba7e88e5cf9d9301`. The publisher identifies the associated Kaggle notebook as the model's training source. The team did not train or fine-tune the detector. [Pinned model and license](https://huggingface.co/dima806/deepfake_vs_real_image_detection/tree/29e4cf9efc543845610045f6ba7e88e5cf9d9301) · [Publisher's notebook](https://www.kaggle.com/code/dima806/deepfake-vs-real-faces-detection-vit)

From the repository root with Docker Engine and Compose:

```sh
docker compose build backend
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models:z" deepfake-detection-backend \
  python -m app.inference.download --model vit
```

The public download requires about 343 MB and uses ordinary HTTPS. The downloader verifies the size and SHA-256 of the safetensors weights and two JSON configs before installing them under the ignored `models/artifacts/` path. It reuses verified files on subsequent runs. The app mounts `models/` read-only and loads each selected model once per worker. If the backend was already running when the artifacts arrived, run `docker compose restart backend` and check `/ready` again.

| Property | Verified value |
| --- | --- |
| Architecture | `ViTForImageClassification` |
| Input | RGB, resized to 224 × 224 with bilinear interpolation, divided by 255 and normalized with channel means and standard deviations of 0.5 |
| Labels | 0 = Real and 1 = Fake |
| Weight file | `model.safetensors` |
| Weight SHA-256 | `b38e7d3de2be44b224cb4cffe881a0c4b75f7283c5d4a2017fbadd58bd41fdef` |

The downloaded files persist on the host across container restarts. The app loads only verified local files and inference works offline. Keep weights, intermediate checkpoints, credentials and signed URLs outside Git. See the [artifact manifest](../backend/app/inference/model_spec.py) for the exact hashes of all three files.
## GenD artifacts

From the repository root in Windows PowerShell, install the approved artifacts explicitly. This installer uses the network. The server loads and verifies local files at startup. Docker Compose mounts `models/` read-only for normal runtime.

```powershell
docker compose build backend
$modelMount = "type=bind,src=$((Get-Location).Path)/models,dst=/models"
docker run --rm --mount $modelMount deepfake-detection-backend:latest python -m app.inference.download --model gend
```

The installer reuses verified files and publishes a replacement only after checking the exact size and SHA-256. GenD uses approximately 1.22 GB inside the ignored `models/artifacts/gend-ab/` directory. Its [checkpoint](https://huggingface.co/yermandy/GenD_CLIP_L_14/tree/891ce014a0308386c4d7d25b3dcf436a22db5504) and [YuNet 2023mar](https://huggingface.co/opencv/face_detection_yunet/tree/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310) are MIT-licensed. Exact revisions, filenames and hashes are pinned in [gend_spec.py](../backend/app/inference/gend_spec.py). Use `--model vit` with the same mount to install ViT on Windows and follow the [root README](../README.md#run-with-docker) to activate and verify the mixed configuration.
