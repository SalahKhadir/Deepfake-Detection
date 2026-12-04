# MédiaTrace GenD handover for Salah

Deploy **GenD for images and ViT for videos** after a local startup and rollback check. `.env.example` selects this configuration with GenD video disabled. The backend uses ViT for both routes when the selectors are unset.

## Install and activate

From the repository root, build the backend and install both pinned artifact sets before starting Compose. The [onboarding commands](../README.md#run-with-docker) cover installation, creating a local `.env`, and checking readiness. Installation uses the network when files are absent. At runtime, Docker mounts `models/` read-only and the backend verifies the local artifacts before loading them.

Copy `.env.example` to a new local `.env` or apply these settings to an existing `.env`.

```dotenv
DEEPFAKE_API_IMAGE_MODEL=gend
DEEPFAKE_API_VIDEO_MODEL=vit
DEEPFAKE_API_EXPERIMENTAL_GEND_VIDEO=false
DEEPFAKE_API_INFERENCE_THREADS=2
```

Start with one Uvicorn worker. For deployment, set the backend's Compose `command` as shown below to disable the development reloader.

```yaml
services:
  backend:
    command: ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

Recreate the backend with `docker compose up -d --build --force-recreate backend` using the deployment's Compose options. Check `/health` and then `/ready`. The latter reports GenD as the image model. The analysis response reports the model used for that request. Smoke-test the frontend with a synthetic fixture and confirm a second simultaneous analysis returns the existing busy response.

For submission and staging, keep weights, datasets, media, secrets and generated results outside Git. A local Docker benchmark measured **42.60 s to readiness**, **1,996 MiB peak worker RSS**, and **2.35 s mean HTTP latency over four sequential image requests** for the mixed configuration. Treat these as measurements of the test worker. Verify startup, memory and latency on the target host before enabling the configuration for users.

## Roll back

Set `DEEPFAKE_API_IMAGE_MODEL=vit` and `DEEPFAKE_API_VIDEO_MODEL=vit`, keep `DEEPFAKE_API_EXPERIMENTAL_GEND_VIDEO=false`, then run `docker compose up -d --force-recreate backend` using the same deployment options. Verify `/ready` reports the ViT. The verified ViT artifacts must remain installed. An unavailable model returns HTTP 503 without switching classifiers.

## Scientific scope

| Locked HiDF face-swap confirmation | Accuracy | Fake recall | False-positive rate | F1 | Processing P95 | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| GenD images, 50 samples | 82.0% | 80.0% | 16.0% | 81.6% | 2.13 s | Passed all criteria |
| GenD videos, 30 samples | 86.7% | 100% | 26.7% | 88.2% | 12.72 s | Failed the 20% FPR ceiling |

This is group-disjoint evidence within HiDF. The image task used frames from face-swap videos. A 100% video recall in this sample coexisted with 4 false positives across 15 real clips. In a separate HTTP stress check, a roughly 55-second clip took 27.85 s with the 12-frame sampler. The API scores should be treated as detector outputs with observed false alarms and misses.

**General AI-generated images remain unvalidated.** The study did not assess fully generated images, non-face edits, or generalization to other datasets or unseen generators. The deployment claim is limited to the measured face-swap task. [Locked protocol](../ml/evaluation/confirmation/README.md) · [Artifact versions and hashes](../backend/app/inference/gend_spec.py)
