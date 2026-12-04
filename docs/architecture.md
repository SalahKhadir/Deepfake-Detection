# Local development architecture

## Request path and ports

The browser opens MédiaTrace at `http://localhost:3000`. It checks the model with the same-origin `/api/ready` route and sends image and video uploads to `/api/v1/analyze/image` and `/api/v1/analyze/video`. Next.js reads `BACKEND_INTERNAL_URL` at request time and forwards the requests to FastAPI. Compose resolves `backend` by service name. [Architecture and sequence diagrams](diagrammes.md)

| Service | Compose port | Default host binding |
| --- | --- | --- |
| Next.js | `frontend:3000` | `127.0.0.1:3000` |
| FastAPI | `backend:8000` | `127.0.0.1:8000` |

Compose can start without a `.env` file. The [recommended example configuration](../README.md#run-with-docker) uses GenD for images and ViT for videos and requires both artifact sets. Override `FRONTEND_PORT`, `BACKEND_PORT`, or `BACKEND_INTERNAL_URL` using the shell environment or a local `.env`. Host port overrides leave the internal service ports unchanged. Compose reads the detector settings from the local `.env` and forwards them to the backend. Shell values take precedence. [Backend settings and defaults](../backend/README.md#settings)

## Health and outages

- FastAPI's Docker probe checks `GET /health` for application liveness.
- Next.js's Docker probe checks `GET /` for frontend liveness. Compose waits for backend health before initially starting Next.js.
- FastAPI loads the configured models at startup. `GET /ready`, exposed to the browser at `GET /api/ready`, returns HTTP 200 with the image model information when all selected models are available. It returns HTTP 503 when a selected model is unavailable.
- When the readiness check cannot establish whether FastAPI is reachable, the browser falls back to `GET /api/health`. Next.js returns HTTP 200 with `{"status":"ok","service":"deepfake-detection-api"}` for a validated liveness response, or HTTP 503 with `{"status":"unavailable"}` on failure. The page stays available and offers retry.

## Source and dependencies

Compose mounts `frontend/src` and `backend/app` read-only inside non-root containers. Edits to files in those directories reload automatically. The frontend image installs from `package-lock.json` with `npm ci` and keeps `node_modules` and writable `.next` output inside the container. The backend image installs with `uv sync --locked` and keeps the virtual environment in `/opt/venv`. Rebuild and recreate services after changing dependencies, top-level framework settings, or Dockerfiles. Compose environment changes require recreation with `docker compose up -d --wait`.

The backend image now includes a CPU-only PyTorch and TorchVision runtime, headless OpenCV, NumPy, Pillow, and Debian FFmpeg and FFprobe. uv assigns only the two PyTorch packages to the official CPU index. PyPI supplies the other Python packages. The Docker workflow targets Linux amd64 and arm64 wheels. Runtime validation covered Linux amd64. The backend guide records the exact versions, tested media, and image size.

The backend loads the pinned artifacts from the read-only `models/` mount and performs inference locally on the CPU. If a checkpoint fails to load, the service can still report liveness while reporting the model as unavailable. Synthetic runtime tests cover CPU execution and media operations independently of the checkpoints. [Model acquisition and provenance](../models/README.md) · [API limits and response fields](../backend/README.md#analysis-api)

## Operations and troubleshooting

```sh
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose logs -f frontend backend
docker compose down
```

Run quality checks using the isolated image commands in the [frontend guide](../frontend/README.md#validate) and [backend guide](../backend/README.md#validate).

If a port is busy, inspect it with `ss -ltn '( sport = :3000 or sport = :8000 )'`. Pick unused host ports, for example `FRONTEND_PORT=3001 BACKEND_PORT=8001 docker compose up -d --wait`, and use the new host ports in the browser.

On Fedora, confirm host enforcement with `getenforce`. The Compose bind mounts request private labels through `selinux: Z`. On the tested workstation, SELinux was enforcing and both mounts and hot reload worked. Docker reported no SELinux security option and empty process and mount labels, so Docker-managed isolation was inactive.

Check the daemon with `docker info --format '{{json .SecurityOptions}}'` and inspect labels with `docker inspect --format '{{json .ProcessLabel}} {{json .MountLabel}}' "$(docker compose ps -q frontend)"`. For daemon-managed isolation, have the workstation administrator review Docker's [SELinux support option](https://docs.docker.com/reference/cli/dockerd/) and verify nonempty labels and scoped bind-mount access after an approved configuration change.
