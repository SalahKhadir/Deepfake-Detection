# Backend development

The FastAPI scaffold serves a typed liveness endpoint, OpenAPI, Swagger UI, and ReDoc. Compose connects the Next.js server to FastAPI through the `backend` service name. PyTorch, TorchVision, OpenCV, and FFmpeg are deferred to P0-05. Training and fine-tuning will take place exclusively on remote GPUs. Local inference will use the CPU.

## Versions

| Role | Versions |
| --- | --- |
| Container runtime | Python 3.12.16 on Debian Bookworm Slim |
| Dependency manager | uv 0.13.7 |
| Application | FastAPI 0.165.0, Pydantic 2.14.4, Pydantic Settings 2.16.3, Uvicorn 0.55.0 |
| Development | Pytest 9.1.1, HTTPX 0.28.1, Ruff 0.16.10 |

The Dockerfile pins both images by digest. The `uv.lock` file pins the full dependency graph. Tests use HTTPX's in-process ASGI transport and run without a socket connection.

## Structure

- `app/main.py` configures the FastAPI application and includes the API router.
- `app/api/` defines the router and the liveness route.
- `app/core/config.py` defines the typed settings.
- `app/schemas/` defines the response model.
- `app/services/`, `app/preprocessing/`, and `app/inference/` reserve space for later work.
- `tests/` covers liveness, its OpenAPI schema, API documentation, and unknown routes.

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
