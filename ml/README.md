# Remote ML experimentation

Training and fine-tuning are prohibited on the local developer workstation. The local Docker backend provides CPU execution for future inference and synthetic runtime checks. The project has yet to select a dataset or model architecture, or train a deepfake detector.

## Remote environment

[Kaggle Notebooks](https://www.kaggle.com/docs/notebooks) and [Google Colab](https://research.google.com/colaboratory/faq.html) are candidate remote GPU providers. Provider selection is deferred to Phase 1. Free GPU availability, session duration, and quotas can vary.

After selecting the provider and model requirements, record the provider image, Python version, and GPU-compatible PyTorch and TorchVision versions. Choose compatible versions of OpenCV, NumPy, and Pillow for media and tensors. Scientific experiments may also use Pandas, scikit-learn, Matplotlib, and Seaborn where useful. Keep those dependencies in remote experiment configurations. Pin the remote GPU stack once the provider and experiment requirements are known.

## Reproducible experiments

1. Version notebooks, training and evaluation scripts, and experiment configurations. Record the Git commit, configuration, dependency versions, and random seeds for each run.
2. Verify dataset licenses, access terms, consent, and redistribution conditions before use. Record dataset versions and source provenance. Define training, validation, and independent test splits during scientific design, and track approved reproducible manifests.
3. Run training or fine-tuning remotely. Save resumable checkpoints to approved external storage and record the checkpoint identifier when resuming.
4. Record evaluation results with their dataset and split references. Export validated artifacts for local CPU inference using the [artifact checklist](../models/README.md).

| Directory | Intended use |
| --- | --- |
| `notebooks/` | Versioned notebooks for remote exploration and experiments |
| `training/` | Future remote training and fine-tuning scripts |
| `evaluation/` | Future evaluation scripts and protocols |
| `configs/` | Reproducible model, dataset, and experiment configurations |
| `experiments/` | Experiment definitions and metadata. Generated artifacts and logs stay outside Git. |

See the [dataset guide](../datasets/README.md) and the [CPU runtime decision](../docs/decisions/0001-cpu-runtime-and-remote-training.md).
