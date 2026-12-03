# Contributing

## GitHub workflow

1. Use GitHub Issues to record the objective, deliverable, and acceptance criteria before starting work.
2. Start from the latest `main`, the stable default branch, and create a short-lived branch such as `feat/api-health` or `docs/dataset-guidelines`. Push feature branches and use pull requests for changes to `main`.
3. Keep commits focused and use [Conventional Commits](https://www.conventionalcommits.org/), such as `docs: describe dataset provenance` or `fix(api): validate request size`.
4. Open a pull request against `main`. Link the issue, describe the change and its limits, and record validation. Have the other team member review it. Merge after peer approval and successful Frontend CI, Backend CI, and Integration CI. Prefer squash merging.
5. Resolve conflicts by merging current `origin/main` into the feature branch. Commit the resolution, rerun the checks, and push normally to preserve shared history.

## Validation

Review the staged diff and run `git diff --check`. Follow the [CI guide](docs/ci.md) for the frontend, backend, and Compose checks. Record the commands, outcomes, and any checks still pending in the pull request.

## Secrets, data, and model artifacts

- Keep real environment files and credentials local or in approved secret storage. Use `.env.example` for non-secret defaults.
- Keep raw and processed datasets, uploaded media, and generated outputs out of Git. Track approved reproducible split manifests and metadata only.
- Keep trained weights and checkpoints in approved external storage. Track the configuration and provenance needed to identify and reproduce the artifacts.
- Train and fine-tune only in approved remote GPU environments. Local inference is CPU-only.

See the [dataset guide](datasets/README.md), [model artifact guide](models/README.md), and [remote ML workflow](ml/README.md).
