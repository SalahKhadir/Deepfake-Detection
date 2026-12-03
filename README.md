# MédiaTrace

**Détection automatique des deepfakes dans les images et les vidéos**

MédiaTrace is a French-language web application for inspecting images and short videos for signs of manipulation. It runs a pinned pretrained Vision Transformer locally on the CPU and displays the model's Real/Fake scores, processing times, and, for video, the scores at sampled timestamps.

Developed for the Deep Learning module at EMSI Rabat by **Salah KHADIR** and **Soumia RACHIDI**.

## Run with Docker

Prerequisites are Git, Docker Engine with the Compose plugin, and a browser. The first build and model acquisition require internet access. The documented runtime was validated on Linux amd64. Node.js, Python, PyTorch, and FFmpeg come from the container images.

From the repository root, obtain the pinned model:

```sh
docker compose build backend
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models:z" deepfake-detection-backend \
  python -m app.inference.download
```

The downloader verifies file sizes and SHA-256 digests and reuses verified files on subsequent runs. It stores the roughly 343 MB weight file and two configuration files under the ignored `models/artifacts/` directory. Compose mounts `models/` read-only in the backend, which loads the checkpoint at startup. [Artifact details and troubleshooting](models/README.md#mvp-detector)

```sh
docker compose up --build -d --wait
docker compose ps
curl --fail-with-body http://localhost:3000/api/ready
```

Open [MédiaTrace](http://localhost:3000) and wait for **Modèle prêt**. Choose an image or video, select a file, and click **Lancer l’analyse**. For videos the browser can play, a timestamp in the frame list seeks the preview. Docker health verifies service liveness. The separate readiness response confirms the model is loaded.

The defaults require no `.env` file. Override `FRONTEND_PORT` or `BACKEND_PORT` if a host port is occupied. Both ports bind to loopback. The API documentation is available in [Swagger UI](http://localhost:8000/docs). Stop the stack with `docker compose down`. [Ports, hot reload, and SELinux notes](docs/architecture.md)

## How it works

The browser uses the Next.js App Router and React interface, written in strict TypeScript and styled with Tailwind CSS. It sends uploads to same-origin routes. Next.js forwards requests to FastAPI over the Compose network using the server-side `BACKEND_INTERNAL_URL`. FastAPI validates the requests, calls the CPU detector, and serializes results with Pydantic. The backend uses Pillow for image decoding and FFprobe and FFmpeg for video. [System, sequence, component, and CI diagrams](docs/diagrammes.md)

- **Images.** The API accepts JPEG, PNG, or WebP files up to 10 MiB. It decodes the image, corrects EXIF orientation, converts to RGB, then uses the checkpoint's processor to resize and normalize the input for the ViT.
- **Videos.** The API accepts MP4, MOV, or WebM files up to 50 MiB and 60 seconds. It classifies up to 12 frames at evenly spaced times and averages each class's frame scores. The response includes the sampled timestamps and scores.
- **Classification.** The API reports Fake when the final Fake score is at least 0.5, and Real otherwise. The application displays both scores and the measured processing and inference times.

The team integrated the publisher's Apache 2.0 checkpoint and built the media processing, API, interface, and validation workflow. The app uses model `dima806/deepfake_vs_real_image_detection` at revision `29e4cf9efc543845610045f6ba7e88e5cf9d9301`. [Pinned model on Hugging Face](https://huggingface.co/dima806/deepfake_vs_real_image_detection/tree/29e4cf9efc543845610045f6ba7e88e5cf9d9301)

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

The scores are uncalibrated and the cutoff is provisional. Sampling can miss short manipulations, and video analysis considers frames independently without audio. Use the output as a screening signal. Scientific evaluation on labeled media is pending, and synthetic smoke tests only verify the application workflow.

- [Technical report foundation in French](docs/rapport/socle-technique.md)
- [Demonstration script in French](docs/rapport/demonstration.md)
- [Frontend development](frontend/README.md) · [Backend development](backend/README.md) · [Contribution workflow](CONTRIBUTING.md)
