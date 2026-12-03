# Frontend development

The project status page makes a same-origin request to `/api/health` on load and on retry. It shows whether FastAPI is reachable. The Next.js server also forwards image and video uploads and checks detector readiness.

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

- `src/app/` contains the App Router page, root layout, and global Tailwind and shadcn/ui styles.
- `src/app/api/health/route.ts` checks FastAPI from the Next.js server.
- `src/components/backend-status.tsx` displays the connection state and provides retry.
- `src/lib/backend-health.ts` validates the expected liveness response shape.
- `src/types/` is reserved for shared types.
- `src/lib/utils.ts` exports the shadcn/ui class-name helper.
- `components.json` configures shadcn/ui to use the `@/*` alias and Lucide icons.

## Run in Docker

From the repository root:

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

## Wire an upload form

Call `GET /api/ready` before enabling analysis. Append the selected file to a browser `FormData` instance under `file` and POST it to `/api/v1/analyze/image` or `/api/v1/analyze/video`. Let the browser generate the multipart Content-Type and boundary. On a non-2xx response, show the JSON `detail` and allow a retry on 503. The proxy streams the request to FastAPI, allowing up to 60 seconds for an image and 180 seconds for a video. Use the [API contract](../backend/README.md#analysis-api) for file limits and response fields.

```ts
const data = new FormData();
data.append("file", selectedFile);
const response = await fetch("/api/v1/analyze/image", {
  method: "POST",
  body: data,
});
const analysis = await response.json();
```

## Validate

Build with `docker compose build frontend`, then run the checks in isolated containers:

```sh
docker run --rm --network none deepfake-detection-frontend npm run lint
docker run --rm --network none deepfake-detection-frontend npm run typecheck
docker run --rm --network none deepfake-detection-frontend npm run format:check
docker run --rm --network none deepfake-detection-frontend npm run build
```

These containers have independent build output and the production build can run without FastAPI. `npm run format` applies Prettier against a writable checkout. `npm start` serves the production output after `npm run build` in the same filesystem.
