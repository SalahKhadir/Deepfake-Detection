# Local development architecture

## Request path and ports

The browser opens Next.js at `http://localhost:3000`. The project page checks connectivity by making a same-origin request to `/api/health`. The Next.js server reads `BACKEND_INTERNAL_URL` at request time and sends a GET to FastAPI's `/health` through Compose's default network. Compose resolves `backend` by service name. The backend URL is server-side configuration.

| Service | Compose port | Default host binding |
| --- | --- | --- |
| Next.js | `frontend:3000` | `127.0.0.1:3000` |
| FastAPI | `backend:8000` | `127.0.0.1:8000` |

Compose starts with no `.env` file. Override `FRONTEND_PORT`, `BACKEND_PORT`, or `BACKEND_INTERNAL_URL` using the shell environment or a local `.env`. Host port overrides leave the internal service ports unchanged. Existing `DEEPFAKE_API_*` settings can also be supplied through the Compose environment. See the [backend settings](../backend/README.md#settings) for their defaults.

## Health and outages

- FastAPI's Docker probe checks `GET /health` for application liveness.
- Next.js's Docker probe checks `GET /` for frontend liveness. Compose waits for backend health before initially starting Next.js.
- The browser uses `GET /api/health` for actual backend connectivity. Next.js returns HTTP 200 with `{"status":"ok","service":"deepfake-detection-api"}` for a validated backend response. A failed or invalid response returns HTTP 503 with `{"status":"unavailable"}`. The upstream check has a two-second timeout, and the response is never cached. The page stays available and offers retry.
- Model readiness and inference are planned for later assignments.

## Source and dependencies

Compose mounts `frontend/src` and `backend/app` read-only inside non-root containers. Edits to files in those directories reload automatically. The frontend image installs from `package-lock.json` with `npm ci` and keeps `node_modules` and writable `.next` output inside the container. The backend image installs with `uv sync --locked` and keeps the virtual environment in `/opt/venv`. Rebuild and recreate services after changing dependencies, top-level framework settings, or Dockerfiles. Compose environment changes require recreation with `docker compose up -d --wait`.

The backend image now includes a CPU-only PyTorch and TorchVision runtime, headless OpenCV, NumPy, Pillow, and Debian FFmpeg and FFprobe. uv assigns only the two PyTorch packages to the official CPU index. PyPI supplies the other Python packages. The Docker workflow targets Linux amd64 and arm64 wheels. Runtime validation covered Linux amd64. The backend guide records the exact versions, tested media, and image size.

The FastAPI startup path and liveness probe are independent of the ML libraries. Synthetic runtime tests cover CPU execution and selected media operations. A trained deepfake detection model and an application inference pipeline are future work.

All training and fine-tuning will take place on remote GPUs. The local application will use the CPU for inference. See the [architecture decision](decisions/0001-cpu-runtime-and-remote-training.md) and [ML workflow](../ml/README.md).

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
