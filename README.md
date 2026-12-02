# Deepfake Detection

**Détection automatique des deepfakes dans les images et les vidéos**

This academic project will evaluate deep learning methods for detecting manipulated images and videos and present the results through a web interface.

- **Institution and module** — EMSI Rabat, Deep Learning
- **Team** — Salah KHADIR and Soumia RACHIDI
- **Target deadline** — End of December 2026

## Current status

Phase 0 has established the local monorepo, contribution rules, and conventions for datasets and model artifacts. The Next.js frontend and FastAPI backend have each been validated in standalone Docker containers. The frontend serves a project status page. The backend serves liveness and API documentation. Integrated Compose networking is scheduled for P0-04.

## Architecture and stack

- **Frontend** — Next.js and React with strict TypeScript, Tailwind CSS, shadcn/ui, and Lucide React. The scaffold currently serves a project status page.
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
| `docs/` | Architecture decisions and the academic report |
| `.github/workflows/` | Future CI workflows |

## Docker-first workflow

See the [frontend guide](frontend/README.md) and [backend guide](backend/README.md) for exact dependency versions, Docker startup commands, hot reload, and validation. Both services run independently with Git and Docker Engine as host tools.

Once the integrated Compose workflow is configured, copy `.env.example` to `.env` and adjust the local ports if needed. The defaults are 3000 for the frontend, 8000 for the API, and 8888 for optional JupyterLab. Development runtimes and dependencies will live in containers. Git, Docker Engine, and Docker Compose are the expected host tools.

## Responsible use

Use media you are authorized to process and respect dataset licenses, consent, and privacy requirements. Detection scores are estimates. Review findings in context before making decisions that affect people.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
