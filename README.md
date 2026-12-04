# MédiaTrace

**Détection automatique des deepfakes dans les images et les vidéos**

MédiaTrace is a French-language web application for inspecting images and short videos for signs of manipulation. The recommended CPU deployment uses GenD for images and the original pretrained Vision Transformer (ViT) for videos. The app displays Real/Fake scores, processing times, and, for video, the scores at sampled timestamps.

Developed for the Deep Learning module at EMSI Rabat by **Salah KHADIR** and **Soumia RACHIDI**.

## Run with Docker

Prerequisites are Git, Docker Engine with the Compose plugin, and a browser. The first build and model acquisition require internet access. The documented runtime was validated on Linux amd64. Node.js, Python, PyTorch, and FFmpeg come from the container images.

The configuration in `.env.example` selects GenD for images, ViT for videos, and two CPU inference threads. Install **both pinned artifact sets before starting** this configuration. The installer verifies file sizes and SHA-256 digests and reuses verified files. Compose mounts the local `models/` directory read-only at runtime. [Artifact details and troubleshooting](models/README.md)

Run these commands from the repository root. If you already have a local `.env`, copy the four `DEEPFAKE_API_*` settings from `.env.example` into it to preserve your other settings. The copy commands below create `.env` on a fresh checkout.

### Linux shell

```sh
docker compose build backend
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models:z" deepfake-detection-backend:latest \
  python -m app.inference.download --model vit
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models:z" deepfake-detection-backend:latest \
  python -m app.inference.download --model gend
test -e .env || cp .env.example .env
docker compose up --build -d --wait
docker compose ps
curl --fail-with-body http://localhost:8000/ready
curl --fail-with-body http://localhost:3000/api/ready
```

### Windows PowerShell

```powershell
docker compose build backend
$modelMount = "type=bind,src=$((Get-Location).Path)/models,dst=/models"
docker run --rm --mount $modelMount deepfake-detection-backend:latest python -m app.inference.download --model vit
docker run --rm --mount $modelMount deepfake-detection-backend:latest python -m app.inference.download --model gend
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
docker compose up --build -d --wait
docker compose ps
curl.exe --fail-with-body http://localhost:8000/ready
curl.exe --fail-with-body http://localhost:3000/api/ready
```

For this configuration, `/ready` returns HTTP 200 with `status: ready` and the GenD image-model metadata once both detectors have loaded. It returns HTTP 503 if either detector is unavailable. The browser checks the same status through `/api/ready`.

Open MédiaTrace and wait for **Modèle prêt**. Choose an image or video, select a file, and click **Lancer l’analyse**. For videos the browser can play, selecting a timestamp seeks the preview. [MédiaTrace](http://localhost:3000)

The backend defaults to ViT for both routes when the model selectors are unset. The local `.env` is ignored by Git. If you override `FRONTEND_PORT` or `BACKEND_PORT`, use the corresponding port in the readiness commands. Both ports bind to loopback. Stop the stack with `docker compose down`. [Swagger UI](http://localhost:8000/docs) · [Ports, hot reload, and SELinux notes](docs/architecture.md)

## How it works

The browser uses the Next.js App Router and React interface, written in strict TypeScript and styled with Tailwind CSS. It sends uploads to same-origin routes. Next.js forwards requests to FastAPI over the Compose network using the server-side `BACKEND_INTERNAL_URL`. FastAPI validates the requests, calls the CPU detector, and serializes results with Pydantic. The backend uses Pillow for image decoding and FFprobe and FFmpeg for video. [System, sequence, component, and CI diagrams](docs/diagrammes.md)

- **Images.** The API accepts JPEG, PNG, or WebP files up to 10 MiB. It decodes the image, corrects EXIF orientation, converts to RGB, then passes it to the configured image detector.
- **Videos.** The API accepts MP4, MOV, or WebM files up to 50 MiB and 60 seconds. It classifies up to 12 frames at evenly spaced times and averages each class's frame scores. The response includes the sampled timestamps and scores.
- **Classification.** The API reports Fake when the final Fake score is at least 0.5, and Real otherwise. The application displays both scores and the measured processing and inference times.

The team integrated the pinned ViT and GenD checkpoints and built the media processing, API, interface, and validation workflow. [Model versions and licenses](models/README.md)

## API at a glance

| Purpose | Via Next.js | Direct FastAPI |
| --- | --- | --- |
| Service liveness | `GET /api/health` | `GET /health` |
| Model readiness | `GET /api/ready` | `GET /ready` |
| Analyze an image | `POST /api/v1/analyze/image` | `POST /api/v1/analyze/image` |
| Analyze a video | `POST /api/v1/analyze/video` | `POST /api/v1/analyze/video` |
| API schema and docs | | `GET /openapi.json`, `GET /docs`, `GET /redoc` |

Both analysis endpoints accept `multipart/form-data` with one nonempty field named `file`. The [API contract](backend/README.md#analysis-api) has example requests, exact response fields, error codes, and decoded-media limits.

## Testing and scientific scope

GitHub Actions runs frontend lint, type checking, formatting and production build, plus backend lock, Ruff and pytest checks. Integration CI waits for both component jobs and checks Compose health and proxy connectivity. A separate browser check using a loaded checkpoint exercises actual inference. [Reproduce the checks locally](docs/ci.md) · [Post-merge run for the integrated delivery baseline](https://github.com/SalahKhadir/Deepfake-Detection/actions/runs/47207493905)

The scores are uncalibrated and the cutoff is provisional. Sampling can miss short manipulations, and video analysis considers frames independently without audio. Use the output as a screening signal. GenD passed the locked HiDF face-swap image evaluation. The corresponding video evaluation exceeded the false-positive limit. [Evaluation results and deployment scope](docs/gend-handover.md#scientific-scope)

- [Technical report foundation in French](docs/rapport/socle-technique.md)
- [Demonstration script in French](docs/rapport/demonstration.md)
- [Frontend development](frontend/README.md) · [Backend development](backend/README.md) · [Contribution workflow](CONTRIBUTING.md)
