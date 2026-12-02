# Deepfake Detection

**Détection automatique des deepfakes dans les images et les vidéos**

This academic project will evaluate deep learning methods for detecting manipulated images and videos and present the results through a web interface.

- **Institution and module** — EMSI Rabat, Deep Learning
- **Team** — Salah KHADIR and Soumia RACHIDI
- **Target deadline** — End of December 2026

## Current status

Phase 0 now includes a Docker Compose workflow for Next.js and FastAPI. The project status page checks live backend connectivity, supports retry, and stays available during backend outages. FastAPI serves liveness and API documentation. Media handling and inference are planned for later assignments.

## Architecture and stack

- **Frontend** — Next.js and React with strict TypeScript, Tailwind CSS, shadcn/ui, and Lucide React. The project status page reports backend connectivity.
- **Backend** — FastAPI on Python 3.12, with Pydantic validation and uv for dependency management. The scaffold serves `GET /health`, Swagger UI, ReDoc, and OpenAPI.
- **Machine learning** — PyTorch, TorchVision, OpenCV, and FFmpeg are deferred to P0-05. Training and fine-tuning will run exclusively in remote GPU environments such as Kaggle or Google Colab. The local application will perform CPU inference only. An optional JupyterLab container may support exploratory work.
- **Development and CI** — Docker and Docker Compose for local services, with GitHub Actions planned for automated validation.

## Repository organization

| Directory | Purpose |
| --- | --- |
| [`frontend/`](frontend/README.md) | Web scaffold and Docker development instructions |
| [`backend/`](backend/README.md) | API scaffold, tests, and Docker development instructions |
| `ml/` | Notebooks, training, evaluation, configuration, and experiments |
| [`datasets/`](datasets/README.md) | Local dataset directories and versioned split manifests |
| [`models/`](models/README.md) | Model artifact management |
| [`docs/`](docs/architecture.md) | Local architecture, decisions, and academic report |
| `.github/workflows/` | Future CI workflows |

## Docker-first workflow

From the repository root, with Docker Engine and the Compose plugin:

```sh
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose logs -f frontend backend
```

Open the [project page](http://localhost:3000), [backend liveness endpoint](http://localhost:8000/health), or [Swagger UI](http://localhost:8000/docs). Compose uses defaults without an environment file. For overrides, export `FRONTEND_PORT` or `BACKEND_PORT`, or copy `.env.example` to `.env` and edit those values. Both host ports bind to loopback. Port 8888 is reserved for optional JupyterLab work outside this stack.

Edit `frontend/src/` or `backend/app/` for hot reload. Rebuild and recreate after dependency or top-level configuration changes with `docker compose up --build -d --wait`. Stop the project with `docker compose down`.

See the [architecture guide](docs/architecture.md) for network boundaries, checks, port conflicts, and Fedora SELinux behavior. The [frontend guide](frontend/README.md) and [backend guide](backend/README.md) record pinned versions and service-specific commands.

## Responsible use

Use media you are authorized to process and respect dataset licenses, consent, and privacy requirements. Detection scores are estimates. Review findings in context before making decisions that affect people.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
