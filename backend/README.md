# Backend development

The FastAPI scaffold serves a typed liveness endpoint, OpenAPI, Swagger UI, and ReDoc. Compose connects the Next.js server to FastAPI through the `backend` service name. The image includes a CPU-only deep learning and media runtime. Model selection and application inference are future work. Training and fine-tuning will take place exclusively on remote GPUs.

## Versions

| Role | Versions |
| --- | --- |
| Container runtime | Python 3.12.16 on Debian Bookworm Slim |
| Dependency manager | uv 0.13.7 |
| Application | FastAPI 0.165.0, Pydantic 2.14.4, Pydantic Settings 2.16.3, Uvicorn 0.55.0 |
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

The smoke tests run offline with synthetic inputs. They cover CPU matrix multiplication, a fixed-weight linear layer in inference mode, a TorchVision RGB transform, a PNG round trip with OpenCV and Pillow, and FFV1 in Matroska. The video has four 32×24 frames at 4 fps, with metadata verified by FFprobe and a frame decoded by OpenCV. These checks cover that media sample and the runtime. Model availability and broader codec support are future work.

## Structure

- `app/main.py` configures the FastAPI application and includes the API router.
- `app/api/` defines the router and the liveness route.
- `app/core/config.py` defines the typed settings.
- `app/schemas/` defines the response model.
- `app/services/`, `app/preprocessing/`, and `app/inference/` reserve space for later work.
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

## Run in Docker

From the repository root, run `docker compose up --build -d --wait` to start both services. Use `docker compose ps` to check health and `docker compose logs -f backend` to view API logs. The Next.js server uses `http://backend:8000` inside Compose. `BACKEND_PORT` changes the host-facing port only.

For a standalone API container:

```sh
docker build -t deepfake-backend:dev backend
docker run --rm --init \
  -p "127.0.0.1:${BACKEND_PORT:-8000}:8000" \
  -v "$PWD/backend/app:/app/app:ro,Z" \
  deepfake-backend:dev
```

Uvicorn listens on `0.0.0.0:8000` in the container. Export `BACKEND_PORT` to select a different host port. The standalone workflow requires Docker Engine. The image builds the virtual environment at `/opt/venv` from the lockfile and starts Uvicorn directly as the non-root `app` user. Edit Python files in `backend/app/` on the host to trigger Uvicorn's reload. Rebuild after changing dependencies, tests, or Docker configuration.

On Fedora, `Z` requests a private label when Docker-managed SELinux labeling is enabled. Keep the mount scoped to this project subdirectory. The Compose and standalone bind mounts were validated with Fedora SELinux enforcing. Docker-managed relabeling was inactive on the tested daemon. See the [architecture guide](../docs/architecture.md) for diagnostic steps.

## HTTP endpoints

| URL | Behavior |
| --- | --- |
| <http://localhost:8000/health> | HTTP 200 with `{"status":"ok","service":"deepfake-detection-api"}`. Reports API process liveness only. |
| <http://localhost:8000/docs> | Swagger UI |
| <http://localhost:8000/redoc> | ReDoc |
| <http://localhost:8000/openapi.json> | OpenAPI schema, including the typed health response |

The Docker health check probes `/health` using the Python standard library.

## Validate

Run `docker compose build backend` from the repository root, then run:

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
