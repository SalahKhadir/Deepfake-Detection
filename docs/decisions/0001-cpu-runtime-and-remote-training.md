# ADR 0001 · CPU inference runtime and remote training

**Status** Accepted for Phase 0

The application runtime must work on the project workstation's CPU. All model training and fine-tuning will run on remote GPUs, with the provider selected in Phase 1. The default development stack consists of the frontend and backend. A local Jupyter service is optional and outside the default stack.

Use the official PyTorch CPU index for the pinned torch and torchvision pair. The index is explicit in uv, so all other Python dependencies resolve from PyPI. The local backend lock covers Linux amd64 and arm64 wheels for Python 3.12. Runtime validation is on Linux amd64. The backend ships only the CPU deep learning and media dependencies required for future inference plus its existing service and development dependencies.

Keep GPU/provider-specific packages and scientific experiment dependencies in the remote workflow. Version experiment code, configurations, and split manifests in Git. Store resumable checkpoints and validated weights in approved external storage. Select model architecture, serialization, and provider during scientific design.

Synthetic smoke tests verify the installed CPU and media capabilities. Model selection, training, and application inference are subsequent work. The existing health endpoint reports application liveness.
