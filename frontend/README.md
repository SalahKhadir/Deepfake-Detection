# Frontend development

MédiaTrace is the French-language workspace for deepfake analysis. The home page checks model readiness, previews a selected image or video, and displays the model classification, scores and timings. Video reports show sampled-frame scores and can seek a playable preview.

## Versions

| Tool or package                                    | Version                                                                  |
| -------------------------------------------------- | ------------------------------------------------------------------------ |
| Docker base                                        | Node.js 22.23.5 and npm 10.9.9 on Debian Bookworm Slim, pinned by digest |
| Next.js and `@next/eslint-plugin-next`             | 16.5.0                                                                   |
| React and React DOM                                | 19.3.1                                                                   |
| TypeScript and Node/React/React DOM types          | 5.9.3 / 22.20.7 / 19.3.3 / 19.3.0                                        |
| Tailwind CSS and `@tailwindcss/postcss`            | 4.3.5                                                                    |
| PostCSS                                            | 8.5.34                                                                   |
| shadcn/ui CLI and base styles                      | 4.23.1                                                                   |
| Lucide React                                       | 1.86.0                                                                   |
| `cn` and `tw-animate-css`                          | 0.5.2 / 1.4.0                                                            |
| ESLint, `@eslint/js`, and `eslint-config-prettier` | 10.16.0 / 10.0.1 / 10.1.9                                                |
| TypeScript ESLint and React Hooks plugin           | 8.74.0 / 7.1.1                                                           |
| Prettier                                           | 3.10.1                                                                   |

Node 22 satisfies the Next.js and ESLint runtime requirements. React and React DOM share the same version, and TypeScript 5.9 falls within the TypeScript ESLint peer range. The npm lockfile pins the transitive dependencies. The ESLint 10 flat config combines the official Next.js Core Web Vitals, TypeScript, and React Hooks rules. It uses the Next.js plugin directly because some dependencies of the full Next.js preset still declare ESLint 9 peer ranges. `eslint-config-prettier` disables overlapping formatting rules.

## Structure

- `src/app/` contains the home page, root layout, styles, and existing same-origin API proxy routes.
- `src/components/detection-workspace.tsx` manages model readiness, media selection and running an analysis.
- `src/components/media-preview.tsx` renders the local preview and media metadata.
- `src/components/analysis-results.tsx` displays the classification, scores, timings and sampled frames.
- `src/components/methodology.tsx` describes the model, inference pipeline and limitations.
- `src/lib/detection-api.ts` validates API responses. `src/lib/media.ts` handles client-side file checks and display formatting.
- `components.json` configures shadcn/ui to use the `@/*` alias and Lucide icons.

## Run in Docker

Follow the [onboarding guide](../README.md#run-with-docker) to install both pinned artifact sets and prepare the local `.env`. Then run these commands from the repository root.

```sh
docker compose up --build -d --wait
docker compose ps
docker compose logs -f frontend
```

Open <http://localhost:3000>. Set `FRONTEND_PORT` to change the published port. Next.js listens on `0.0.0.0:3000` in the container. Its server reads `BACKEND_INTERNAL_URL` from the runtime environment, with Compose defaulting to `http://backend:8000`. Browser requests use same-origin API paths.

Edit `frontend/src/` on the host for hot reload. The read-only mount leaves `node_modules` and writable `.next` output inside the container. Rebuild the image and recreate the service after changing dependencies or top-level frontend configuration. For Fedora behavior, see the [architecture guide](../docs/architecture.md).

## Health responses

- `GET /` is the frontend's Docker liveness probe. The page remains available during backend outages.
- `GET /api/health` returns HTTP 200 with `{"status":"ok","service":"deepfake-detection-api"}` after a valid backend response. It returns HTTP 503 with `{"status":"unavailable"}` when the upstream check fails. The upstream request has a two-second timeout. Responses use `Cache-Control: no-store`.

## Demonstrate MédiaTrace

After starting Compose, open the frontend and wait for **Modèle prêt**. Choose **Analyse d’image**, select a JPEG, PNG or WebP, and select **Lancer l’analyse**. Then choose **Analyse de vidéo**, select an MP4, MOV or WebM, and run another analysis. Video results show up to 12 sampled timestamps. Select a timestamp to seek when the local video preview supports playback. **Méthodologie** describes how to interpret the scores.

The browser uses `GET /api/ready` for model readiness and falls back to `GET /api/health` when it needs to determine whether the backend is reachable. Analysis requests send one multipart field named `file` to `POST /api/v1/analyze/image` or `POST /api/v1/analyze/video`. The proxy streams requests to FastAPI and allows up to 60 seconds for image requests and 180 seconds for video requests. See the [backend API contract](../backend/README.md#analysis-api) for response fields and media limits.

## Validate

Build with `docker compose build frontend`, then run the checks in isolated containers:

```sh
docker run --rm --network none deepfake-detection-frontend npm run lint
docker run --rm --network none deepfake-detection-frontend npm run typecheck
docker run --rm --network none deepfake-detection-frontend npm run format:check
docker run --rm --network none deepfake-detection-frontend npm run build
```

These containers have independent build output and the production build can run without FastAPI. `npm run format` applies Prettier against a writable checkout. `npm start` serves the production output after `npm run build` in the same filesystem.
