# Deepfake Detection

**Détection automatique des deepfakes dans les images et les vidéos**

This academic project will evaluate deep learning methods for detecting manipulated images and videos and present the results through a web interface.

- **Institution and module** — EMSI Rabat, Deep Learning
- **Team** — Salah KHADIR and Soumia RACHIDI
- **Target deadline** — End of December 2026

## Current status

Phase 0 has established the local monorepo, contribution rules, and conventions for datasets and model artifacts. P0-02 adds the Next.js frontend scaffold, quality checks, and a frontend-only Docker development image. The API, model inference, integrated Docker Compose configuration, and continuous integration are planned for later assignments.

## Architecture and stack

- **Frontend** — Next.js and React with strict TypeScript, Tailwind CSS, shadcn/ui, and Lucide React. The scaffold currently serves a project status page.
- **Backend** — A FastAPI service in Python with Pydantic validation and uv for dependency management.
- **Machine learning** — PyTorch and TorchVision for modeling, with OpenCV and FFmpeg for image and video processing. Training and fine-tuning will run exclusively in remote GPU environments such as Kaggle or Google Colab. The local application will perform CPU inference only. An optional JupyterLab container may support exploratory work.
- **Development and CI** — Docker and Docker Compose for local services, with GitHub Actions planned for automated validation.

## Repository organization

| Directory | Purpose |
| --- | --- |
| [`frontend/`](frontend/README.md) | Web scaffold and Docker development instructions |
| `backend/` | API and integration with the detection pipeline |
| `ml/` | Notebooks, training, evaluation, configuration, and experiments |
| [`datasets/`](datasets/README.md) | Local dataset directories and versioned split manifests |
| [`models/`](models/README.md) | Model artifact management |
| `docs/` | Architecture decisions and the academic report |
| `.github/workflows/` | Future CI workflows |

## Docker-first workflow

See the [frontend guide](frontend/README.md) for the exact dependency versions, Docker build and startup commands, hot reload, and validation. The frontend workflow requires Git and Docker Engine.

Once the integrated Compose workflow is configured, copy `.env.example` to `.env` and adjust the local ports if needed. The defaults are 3000 for the frontend, 8000 for the API, and 8888 for optional JupyterLab. Development runtimes and dependencies will live in containers. Git, Docker Engine, and Docker Compose are the expected host tools.

## Responsible use

Use media you are authorized to process and respect dataset licenses, consent, and privacy requirements. Detection scores are estimates. Review findings in context before making decisions that affect people.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.
