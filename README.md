# Deepfake Detection

**Détection automatique des deepfakes dans les images et les vidéos**

This academic project will evaluate deep learning methods for detecting manipulated images and videos and present the results through a web interface.

- **Institution and module** — EMSI Rabat, Deep Learning
- **Team** — Salah KHADIR and Soumia RACHIDI
- **Target deadline** — End of December 2026

## Current status

Phase 0 (P0-01) establishes the local monorepo, contribution rules, and conventions for managing datasets and model artifacts. Application services, model training and inference, Docker Compose, and continuous integration are planned for later assignments.

## Planned architecture and stack

- **Frontend** — Next.js and React with strict TypeScript, Tailwind CSS, and shadcn/ui.
- **Backend** — A FastAPI service in Python with Pydantic validation and uv for dependency management.
- **Machine learning** — PyTorch and TorchVision for modeling, with OpenCV and FFmpeg for image and video processing. An optional JupyterLab container will support exploratory work.
- **Development and CI** — Docker and Docker Compose for local services, with GitHub Actions planned for automated validation.

## Repository organization

| Directory | Purpose |
| --- | --- |
| `frontend/` | Web interface |
| `backend/` | API and integration with the detection pipeline |
| `ml/` | Notebooks, training, evaluation, configuration, and experiments |
| [`datasets/`](datasets/README.md) | Local dataset directories and versioned split manifests |
| [`models/`](models/README.md) | Model artifact management |
| `docs/` | Architecture decisions and the academic report |
| `.github/workflows/` | Future CI workflows |

## Planned Docker-first workflow

Once Compose is configured, copy `.env.example` to `.env` and adjust the local ports if needed. The defaults are 3000 for the frontend, 8000 for the API, and 8888 for optional JupyterLab. Development runtimes and dependencies will live in containers. Git, Docker Engine, and Docker Compose are the expected host tools.

## Responsible use

Use media you are authorized to process and respect dataset licenses, consent, and privacy requirements. Detection scores are estimates. Review findings in context before making decisions that affect people.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
