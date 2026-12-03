# Continuous integration

[Continuous Integration](../.github/workflows/ci.yml) runs on pushes to `main`, pull requests targeting `main`, and manual dispatch. Superseded runs in the same workflow, event, and ref group are cancelled. The jobs use GitHub-hosted Ubuntu 24.04 amd64 runners.

| Job | Checks | Dependencies |
| --- | --- | --- |
| `frontend-ci` | Locked frontend image, ESLint, TypeScript, Prettier, and production build | Runs independently |
| `backend-ci` | Locked CPU backend image, Ruff, API tests, and synthetic ML and media tests | Runs independently |
| `integration-ci` | Compose configuration, both service health checks, frontend HTML, FastAPI liveness, and Next.js-to-FastAPI connectivity | Waits for both component jobs |

## Before merging

Run the relevant local checks and record the results in the pull request. Once GitHub-hosted CI is enabled and verified, require all three jobs to pass before merging to `main`.

From the repository root, build the existing Dockerfiles and load the resulting single-platform images:

```sh
docker buildx build --platform linux/amd64 --load -t deepfake-detection-ci-frontend:latest ./frontend
docker buildx build --platform linux/amd64 --load -t deepfake-detection-ci-backend:latest ./backend
```

Run the component checks in separate containers with networking disabled:

```sh
docker run --rm --network none deepfake-detection-ci-frontend:latest sh -ec '
  npm run lint
  npm run typecheck
  npm run format:check
  npm run build
'

docker run --rm --network none deepfake-detection-ci-backend:latest sh -ec '
  uv lock --check
  uv run --locked ruff check .
  uv run --locked ruff format --check .
  uv run --locked pytest -q
'
```

The integration helper uses Bash, curl, and Python 3 from the runner. From the repository root, run:

```sh
bash .github/scripts/compose-smoke.sh
```

It uses the separate `deepfake-detection-ci` Compose project and the preloaded images. It ignores the repository's local `.env`, waits up to 120 seconds for both services, and checks HTTP 200 and the exact health JSON from both APIs. It prints Compose status and recent service logs on failure and runs scoped `docker compose down` on exit. Stop any development stack before using the default loopback ports, or set unused host ports with `FRONTEND_PORT=3001 BACKEND_PORT=8001 bash .github/scripts/compose-smoke.sh`.

## Caching and resources

The Docker Buildx `docker-container` driver supports the GitHub Actions cache v2 backend. Frontend and backend builds use the `deepfake-frontend` and `deepfake-backend` scopes and retain the dependency layers from the Dockerfiles. Component jobs import and export their own scope. Exports are best-effort and capped at five minutes. The Docker build action obtains the runner's cache service credentials, so the workflow uses only `contents: read` and requires no repository secrets.

Each hosted job has its own image store. The integration job rebuilds both images using cache imports and loads them locally with `load: true`. Compose then starts them with `--no-build --pull never`. An empty or unavailable cache can require another cold build. The backend image is about 2.28 GB, so cold builds and duplicate image stores increase disk use and runner time. Review cache hit rates, runner disk space, and private-repository Actions usage if jobs slow down. See [Docker's GitHub Actions cache guidance](https://docs.docker.com/build/cache/backends/gha/).

## Diagnostics and scope

Start with the first failed step in the Actions job. For a build failure, distinguish dependency or registry errors from cache warnings. For a component failure, rerun its Docker command above. For an integration failure, inspect the health status and recent service logs printed before cleanup.

CI verifies the application and CPU runtime with synthetic inputs. Model training and fine-tuning belong in the remote experiment workflow because they need a separately selected GPU environment, approved data, and scientific evaluation. This phase establishes validation. Deployment and image publishing are deferred.

P0-06 covers local workflow syntax and static checks, equivalent Docker builds, component checks, and the Compose smoke test. GitHub-hosted execution and remote cache behavior are pending the first authorized run in P0-07. The inspected private GitHub repository currently defaults to `chore/compose-integration`; reconcile the default branch with the intended `main` workflow in P0-07 under separate authorization.
