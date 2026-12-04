# Backend development

FastAPI runs pinned CPU detectors and defaults to the original pretrained ViT. Compose connects Next.js to the backend through the `backend` service name. The API serves image and video analysis, model readiness, liveness, OpenAPI, Swagger UI and ReDoc.

## Versions

| Role | Versions |
| --- | --- |
| Container runtime | Python 3.12.16 on Debian Bookworm Slim |
| Dependency manager | uv 0.13.7 |
| Application | FastAPI 0.165.0, Pydantic 2.14.4, Pydantic Settings 2.16.3, Uvicorn 0.55.0 |
| Inference and uploads | Transformers 4.57.6, python-multipart 0.0.34 |
| Development | Pytest 9.1.1, HTTPX 0.28.1, Ruff 0.16.10 |

The Dockerfile pins Python and uv by digest. The lockfile records exact Python packages and platform-specific distribution hashes. API tests use HTTPX's in-process ASGI transport.

## CPU and media runtime

| Package | Locked version |
| --- | --- |
| PyTorch | `2.14.1+cpu` |
| TorchVision | `0.29.1+cpu` |
| Headless OpenCV | `4.14.0.94` |
| NumPy | `2.5.5` |
| Pillow | `12.3.0` |

[PyTorch's CPU installation matrix](https://pytorch.org/get-started/previous-versions/#v2141) pairs PyTorch 2.14.1 with TorchVision 0.29.1. uv explicitly assigns those packages to `https://download.pytorch.org/whl/cpu`. Other Python packages come from PyPI. Docker installs from the lock with `--no-build` to use published wheels.

The lock covers Linux amd64 (x86-64) and Linux arm64 (AArch64) containers with Python 3.12. Both architectures have locked wheels for the five ML packages. Build and runtime testing was performed on amd64. Treat arm64 as wheel-checked until a teammate validates it on an arm64 Docker host. Run the containerized workflow on other host operating systems.

The installed torch build reported `USE_CUDA=0`, `USE_ROCM=OFF`, and `USE_XPU=OFF`. The Python environment contains no accelerator runtime packages. Debian's FFmpeg package brings required system multimedia dependencies such as Mesa DRI, VA-API, and an OpenCL loader. The development containers expose no GPU devices.

FFmpeg and FFprobe both reported `5.1.9-0+deb12u1` on amd64, from Debian package `ffmpeg 7:5.1.9-0+deb12u1`. The Dockerfile installs the Debian package without recommendations and clears the apt lists. FFmpeg and its Debian dependency versions are resolved from the live Bookworm repositories, so the resulting image is not guaranteed to be bit-for-bit reproducible.

Docker's reported local image size on amd64 grew from **307,703,447 bytes** to **2,276,603,696 bytes** (about **308 MB** to **2.28 GB**). This is the image-size metric from `docker image inspect`, which differs from registry transfer size and incremental disk usage.

The smoke tests run offline with synthetic inputs. They cover CPU matrix multiplication, a fixed-weight linear layer in inference mode, a TorchVision RGB transform, a PNG round trip with OpenCV and Pillow, and FFV1 in Matroska. The video has four 32×24 frames at 4 fps, with metadata verified by FFprobe and a frame decoded by OpenCV. These checks cover that media sample and the runtime.

## Structure

- `app/main.py` configures the FastAPI application and loads the detector in the worker lifespan and includes the API router.
- `app/api/` defines the routes for analysis, readiness and liveness.
- `app/core/config.py` defines the typed settings.
- `app/schemas/` defines the typed API responses.
- `app/preprocessing/` validates and decodes media.
- `app/inference/` acquires model artifacts, classifies RGB images and aggregates frame scores.
- `tests/test_analysis.py` exercises uploads and real media decoding offline with a stub classifier.
- `tests/test_health.py` covers liveness, its OpenAPI schema, API documentation, and unknown routes.
- `tests/test_ml_runtime.py` verifies CPU and media runtime capabilities using synthetic inputs. The tests are independent of later scientific model evaluations.

## Settings

The application starts with defaults. To override a setting, set the corresponding variable in the Compose environment or pass it with `docker run --env` for a standalone container.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DEEPFAKE_API_NAME` | `Deepfake Detection API` | OpenAPI and documentation title |
| `DEEPFAKE_API_VERSION` | `0.1.0` | OpenAPI version metadata |
| `DEEPFAKE_API_ENVIRONMENT` | `development` | Environment label. Accepts `development`, `test`, or `production`. |
| `DEEPFAKE_API_DEBUG` | `false` | FastAPI debug mode |
| `DEEPFAKE_API_IMAGE_MAX_BYTES` | 10,485,760 | Image file limit in bytes |
| `DEEPFAKE_API_IMAGE_MAX_PIXELS` | 25,000,000 | Decoded image pixel limit |
| `DEEPFAKE_API_VIDEO_MAX_BYTES` | 52,428,800 | Video file limit in bytes |
| `DEEPFAKE_API_VIDEO_MAX_SECONDS` | 60 | Video duration limit |
| `DEEPFAKE_API_VIDEO_MAX_FRAMES` | 12 | Frame sampling cap, configurable from 1 to 12 |
| `DEEPFAKE_API_VIDEO_MAX_PIXELS` | 8,294,400 | Video stream pixel limit |
| `DEEPFAKE_API_INFERENCE_THREADS` | 2 | PyTorch intra-op CPU threads per worker |

## Run in Docker

Follow the [onboarding commands](../README.md#run-with-docker) to install both pinned artifact sets and activate the mixed configuration before starting Compose. Use `docker compose ps` to check health and `docker compose logs -f backend` to view API logs. The Next.js server uses `http://backend:8000` inside Compose. `BACKEND_PORT` changes the host-facing port only.

For a standalone API container:

```sh
docker build -t deepfake-backend:dev backend
docker run --rm --init \
  -p "127.0.0.1:${BACKEND_PORT:-8000}:8000" \
  -v "$PWD/backend/app:/app/app:ro,Z" \
  -v "$PWD/models:/models:ro,z" \
  deepfake-backend:dev
```

Uvicorn listens on `0.0.0.0:8000` in the container. Export `BACKEND_PORT` to select a different host port. The standalone workflow requires Docker Engine. The image builds the virtual environment at `/opt/venv` from the lockfile and starts Uvicorn directly as the non-root `app` user. Edit Python files in `backend/app/` on the host to trigger Uvicorn's reload. Rebuild after changing dependencies, tests, or Docker configuration.

On Fedora, `Z` requests a private label when Docker-managed SELinux labeling is enabled. Keep the mount scoped to this project subdirectory. The Compose and standalone bind mounts were validated with Fedora SELinux enforcing. Docker-managed relabeling was inactive on the tested daemon. See the [architecture guide](../docs/architecture.md) for diagnostic steps.

## HTTP endpoints

| URL | Behavior |
| --- | --- |
| <http://localhost:8000/health> | HTTP 200 with `{"status":"ok","service":"deepfake-detection-api"}`. Reports API process liveness only. |
| <http://localhost:8000/ready> | HTTP 200 with `status: ready` and model metadata after successfully loading verified artifacts. HTTP 503 otherwise. |
| <http://localhost:8000/docs> | Swagger UI |
| <http://localhost:8000/redoc> | ReDoc |
| <http://localhost:8000/openapi.json> | OpenAPI schema, including the typed health response |

The Docker health check probes `/health` using the Python standard library.

## Analysis API

| Backend | Same-origin Next.js | Method and media |
| --- | --- | --- |
| `/api/v1/analyze/image` | `/api/v1/analyze/image` | POST JPEG, PNG or WebP, up to 10 MiB |
| `/api/v1/analyze/video` | `/api/v1/analyze/video` | POST MP4, MOV or WebM, up to 50 MiB and 60 seconds |
| `/ready` | `/api/ready` | GET model readiness |

Send one multipart file under the field name `file`. Use the frontend port for same-origin requests, or use the backend port for the direct API.

```sh
curl --fail-with-body -F 'file=@./image.jpg' http://localhost:3000/api/v1/analyze/image
curl --fail-with-body -F 'file=@./clip.mp4' http://localhost:3000/api/v1/analyze/video
```

The JSON response contains:

| Field | Shape |
| --- | --- |
| `media_type`, `prediction` | `image` or `video`, and `real` or `fake` |
| `scores` | `{ "real": number, "fake": number }`, each in [0, 1] |
| `model` | `{ "name": string, "architecture": string }` |
| `processing_time_ms` | Backend decode, inference and aggregation time, in whole milliseconds |
| `inference_time_ms` | Time spent in model-specific preprocessing and CPU inference, in whole milliseconds |
| `frames_analyzed` | 1 for images, actual sample count for videos |
| `frames` | Empty array for an image. Each video entry includes `frame_index`, `timestamp_seconds`, `fake_score` and `real_score`. |

Errors return JSON with a string field `detail`. HTTP 400 indicates corrupt or undecodable media, 413 indicates a byte, duration or pixel limit, 415 indicates a recognized unsupported format, 422 indicates an invalid or incomplete multipart request, and 503 indicates model or proxy unavailability or a busy worker.

The backend checks decoded content, applies image EXIF orientation and converts to RGB. The pinned processor resizes and normalizes the RGB pixels for the CPU ViT. For a video, FFprobe checks the first actual video stream and FFmpeg seeks to approximately evenly spaced sample times from the start of the clip. The reported timestamp is the requested seek time. The backend uses the arithmetic mean of the sampled scores. An upload must finish within 30 seconds, and each worker handles one analysis upload at a time. A concurrent request receives HTTP 503. Use a fresh file request when retrying.

The team uses an upstream pretrained checkpoint. Softmax class scores and the default fake threshold of 0.5 are uncalibrated. Frame sampling can miss brief manipulations. The model scores whole RGB inputs and has no temporal or audio analysis. Results are indicative and should never serve as definitive forensic evidence. Measure scientific accuracy with genuinely labeled test media.

## Validate

The tests below run without weights. For a genuine model smoke test, mount the verified artifacts, check readiness, and use the image and video commands above. Run `docker compose build backend` from the repository root, then run:

```sh
docker run --rm --network none deepfake-detection-backend uv lock --check
docker run --rm --network none deepfake-detection-backend uv run --locked ruff check .
docker run --rm --network none deepfake-detection-backend uv run --locked ruff format --check .
docker run --rm --network none deepfake-detection-backend uv run --locked pytest -q
```

## Update dependencies

Edit `backend/pyproject.toml` and regenerate the lockfile with the same Python and uv versions as the development image. The temporary mount below confines writes to the dependency files and copies back the lockfile only when resolution succeeds.

```sh
(
  set -eu
  backend_lock_dir="$(mktemp -d)"
  trap 'rm -rf -- "$backend_lock_dir"' EXIT
  cp backend/pyproject.toml backend/uv.lock "$backend_lock_dir/"
  docker run --rm --user "$(id -u):$(id -g)" \
    --env UV_CACHE_DIR=/tmp/uv-cache \
    -v "$backend_lock_dir:/work:Z" -w /work \
    deepfake-detection-backend uv lock
  cp "$backend_lock_dir/uv.lock" backend/uv.lock
)
```

Review and commit `pyproject.toml` and `uv.lock` together. Rebuild the image and repeat the validation commands.

## GenD deployment controls

- `DEEPFAKE_API_IMAGE_MODEL=gend` selects GenD for images. `.env.example` selects GenD and the application default is `vit` when the variable is unset.
- `DEEPFAKE_API_VIDEO_MODEL=vit` is the recommended video setting. Selecting `gend` additionally requires `DEEPFAKE_API_EXPERIMENTAL_GEND_VIDEO=true`. Invalid combinations fail configuration validation.
- Roll back by setting both models to `vit`, clearing the experimental flag and recreating the backend service. Retain the verified ViT artifacts on disk.

Copy `.env.example` to a new local `.env` or apply its four detector settings to an existing `.env`. Install both ViT and GenD artifacts before using this configuration. The backend loads each selected model once per worker. The example sets `DEEPFAKE_API_INFERENCE_THREADS=2`. Start with one worker. The shared inference lock preserves the existing busy HTTP 503 response across both modalities. Use a load test to choose worker count and memory limits for the target hardware.

For the production service, use the worker command `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. This avoids the Compose development reloader. The local measurements below use this single-worker topology.

`/health` measures liveness. `/ready` returns 503 when either configured model could not load, and reports the image model when both are available. Analysis endpoints report the selected model for that modality and return 503 when it could not load. Inference failures never trigger a model substitution. A missing face or unusable alignment uses GenD on the full RGB frame. The corresponding log contains only the fallback reason.

GenD uses CLIP ViT-L/14 and a binary LinearNorm head, with YuNet five-landmark alignment, the validated 1.3× framing and CPU FP32. The threshold remains 0.5. The existing FFmpeg sampler and mean frame-score aggregation apply to experimental video inference.

The locked HiDF confirmation used 25 real/fake image pairs and 15 real/fake video pairs. Images passed with 82% accuracy, 80% Fake Recall, 16% FPR and 2.13 s processing P95. Videos reached 86.7% accuracy and 100% Fake Recall with a 12.72 s processing P95, and **failed** the FPR criterion at 26.7%. These results apply to the group-disjoint HiDF confirmation. Video is an experimental opt-in. See the [locked confirmation replay](../ml/evaluation/confirmation/README.md) and [artifact installation](../models/README.md#gend-artifacts).

The image results cover frames from face-swap videos within HiDF. General AI-generated images, non-face edits and cross-dataset generalization remain unvalidated. See the [deployment handover](../docs/gend-handover.md).

### Local deployment measurements

One Uvicorn worker, 2 PyTorch threads, Docker `--network none`, a 5 GiB container limit and the verified read-only model mount. RSS is the Linux worker process measurement. Startup includes artifact verification, model loading and the GenD warmup.

| Configuration | Time to ready | Peak worker RSS | HTTP observations |
| --- | ---: | ---: | --- |
| GenD images, ViT videos | 42.60 s | 1,996 MiB | Four sequential images, 1.95–2.93 s (mean 2.35 s); simultaneous images, HTTP 200 in 2.48 s and HTTP 503 in 9 ms |
| GenD for both routes, experimental | 33.06 s | 1,627 MiB | Two short videos, 8.41 s and 9.35 s; 55.17 s test clip, 4,141,037 bytes, 12 frames, HTTP 200 in 27.85 s |

The image and experimental video regressions each replayed two development samples. Both class scores, labels, video timestamps and per-frame Fake scores matched with zero observed difference at an absolute score tolerance of `1e-6`. The longer clip loops an existing sample. Its latency characterizes this input and worker, with additional headroom needed for larger dimensions and concurrent services. The image healthcheck grants a 120 s startup grace period.
