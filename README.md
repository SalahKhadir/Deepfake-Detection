# Deepfake Detection

**Détection automatique des deepfakes dans les images et les vidéos**

This academic project will evaluate deep learning methods for detecting manipulated images and videos and present the results through a web interface.

- **Institution and module** — EMSI Rabat, Deep Learning
- **Team** — Salah KHADIR and Soumia RACHIDI
- **Target deadline** — End of December 2026

## Current status

The Docker Compose stack includes a working CPU inference MVP. FastAPI analyzes image and video uploads using a pinned pretrained ViT detector. Next.js exposes same-origin analysis and readiness routes for the frontend integration. The existing status page continues to show backend connectivity.

## Architecture and stack

- **Frontend** — Next.js and React with strict TypeScript, Tailwind CSS, shadcn/ui, and Lucide React. The project status page reports backend connectivity.
- **Backend** — FastAPI on Python 3.12, with Pydantic validation and uv for dependency management. The API serves analysis, readiness, liveness and interactive documentation.
- **Machine learning** — The local Docker image includes CPU PyTorch, TorchVision, headless OpenCV, NumPy, Pillow, FFmpeg, and FFprobe. Inference runs on the CPU. The team used an upstream checkpoint and did no training for this MVP.
- **Development and CI** — Docker and Docker Compose for local services. The GitHub Actions workflow validates both components and their integration. GitHub runs the workflow for pushes to main and pull requests targeting main.

## Repository organization

| Directory | Purpose |
| --- | --- |
| [`frontend/`](frontend/README.md) | Web scaffold and Docker development instructions |
| [`backend/`](backend/README.md) | API scaffold, tests, and Docker development instructions |
| [`ml/`](ml/README.md) | Remote GPU experiment workflow and workspace |
| [`datasets/`](datasets/README.md) | Local dataset directories and versioned split manifests |
| [`models/`](models/README.md) | Model artifact management |
| [`docs/`](docs/architecture.md) | Local architecture, decisions, and academic report |
| [`.github/workflows/`](.github/workflows/ci.yml) | Frontend, backend, and Compose CI |

## Docker-first workflow

From the repository root, with Docker Engine and the Compose plugin:

```sh
docker compose build backend
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models:z" deepfake-detection-backend \
  python -m app.inference.download
docker compose up --build -d --wait
curl --fail-with-body http://localhost:8000/ready
```

The first model acquisition requires internet access. The pinned artifact stays under the ignored `models/artifacts/` directory and can be reused offline. See the [model guide](models/README.md) for provenance and the [API guide](backend/README.md#analysis-api) for upload commands, response fields and limits.

Open the [project page](http://localhost:3000), [backend liveness endpoint](http://localhost:8000/health), or [Swagger UI](http://localhost:8000/docs). Compose uses defaults without an environment file. For overrides, export `FRONTEND_PORT` or `BACKEND_PORT`, or copy `.env.example` to `.env` and edit those values. Both host ports bind to loopback. Port 8888 is reserved for optional JupyterLab work outside this stack.

Edit `frontend/src/` or `backend/app/` for hot reload. Rebuild and recreate after dependency or top-level configuration changes with `docker compose up --build -d --wait`. Stop the project with `docker compose down`.

See the [architecture guide](docs/architecture.md) for network boundaries, checks, port conflicts, and Fedora SELinux behavior. The [frontend guide](frontend/README.md) and [backend guide](backend/README.md) record pinned versions and service-specific commands.

## Teammate onboarding

Accept the GitHub invitation and sign in to the account with access before cloning the private repository. Git, Docker Engine, and the Compose plugin are the primary host prerequisites. The images provide Node.js, Python, PyTorch, and FFmpeg.

```sh
git clone https://github.com/SalahKhadir/Deepfake-Detection.git
cd Deepfake-Detection
docker compose up --build -d --wait
docker compose ps
```

Follow the model download steps above to enable inference. Both workstations use the same public Apache 2.0 checkpoint. Both developers must complete P0-08 independently and record their workstation results. Linux amd64 is validated. ARM64 wheels are available in the lockfile, with runtime validation still required on ARM64.

## Continuous integration

The [CI guide](docs/ci.md) describes the three jobs, Docker commands for reproducing checks locally, cache behavior, and how to diagnose failures. See the [published main run](https://github.com/SalahKhadir/Deepfake-Detection/actions/runs/47003997546) for hosted results.

## Responsible use

Use media you are authorized to process and respect dataset licenses, consent, and privacy requirements. Video results aggregate sampled frame scores. Results are indicative and should never serve as definitive forensic evidence. Scientific accuracy requires genuinely labeled test media.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
