# Contributing

## GitHub Flow

1. Start from an up-to-date `main` and create a short-lived branch such as `feat/api-health` or `docs/dataset-guidelines`.
2. Keep changes focused and use [Conventional Commits](https://www.conventionalcommits.org/), for example `docs: describe dataset provenance` or `fix(api): validate request size`.
3. Open a pull request against `main` once the GitHub repository is available. Describe the change, how you validated it, and any effects on data, models, or shared development setup.
4. Have the other team member review the change. Address review feedback and confirm that relevant local checks and any available CI checks pass before merging.

## Validation

Use the project's documented checks for the area you changed. During initialization, check the staged diff for whitespace errors and inspect the tracked paths. As tooling is added, run the relevant format, lint, test, or build commands through the documented Docker-first workflow. Record the commands and results in the pull request.

## Secrets, data, and model artifacts

- Keep real environment files and credentials local or in approved secret storage. Use `.env.example` for non-secret defaults.
- Keep raw and processed datasets and uploaded media out of Git. Commit only reproducible split manifests with identifiers that are safe to share.
- Keep trained weights, checkpoints, and generated experiment outputs in approved external storage. Commit the configuration and provenance needed to reproduce or identify the artifacts.

See the [dataset guide](datasets/README.md) and the [model artifact guide](models/README.md) for what to record.
