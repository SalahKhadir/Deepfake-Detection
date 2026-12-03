# Datasets

Obtain datasets from approved sources and follow their access, license, consent, and redistribution terms. Store source copies under `raw/` and derived data under `processed/`. Both directories exclude their data from Git.

Version reproducible manifests in `splits/`. Record the dataset source and version, the split procedure and seed where applicable, and the train, validation, and test assignments using safe identifiers. Use dataset-relative paths where needed and keep personal identifiers, credentials, and private access links out of manifests.

Dataset selection and split policy belong to the scientific design phase. Keep the independent test split outside training and model selection. Use sanctioned copies in the remote experiment environment, and commit only approved manifests and configuration to this repository.
