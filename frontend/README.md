# Frontend development

The P0-02 scaffold serves one page with the project description and frontend status. The shared Docker Compose configuration is planned for P0-04. Media handling, backend integration, and inference are pending. All training and fine-tuning will run on remote GPU environments such as Kaggle or Google Colab. Local inference will use the CPU.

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
- `src/components/` and `src/types/` are reserved for shared components and types.
- `src/lib/utils.ts` exports the shadcn/ui class-name helper.
- `components.json` configures shadcn/ui to use the `@/*` alias and Lucide icons.

## Run in Docker

From the repository root:

```sh
docker build -t deepfake-frontend:dev frontend
docker run --rm --init \
  -p "127.0.0.1:${FRONTEND_PORT:-3000}:3000" \
  -v "$PWD/frontend/src:/app/src:ro,Z" \
  deepfake-frontend:dev
```

Open <http://localhost:3000>. To use a different host port, export `FRONTEND_PORT` before running the command. Next.js listens on `0.0.0.0:3000` inside the container.

Edit files in `frontend/src/` on the host and leave the browser open. The source bind mount enables hot reload. Dependencies installed by `npm ci` and generated Next.js files stay inside the container. Rebuild the image and restart the container after changing dependencies or top-level configuration.

On Fedora, the `Z` option applies a private SELinux label to the source mount when Docker SELinux labeling is enabled. Use it on this project subdirectory only. The source mount is read-only in the container, and the server runs as the image's `node` user.

## Validate

Run these from the repository root against the freshly built image:

```sh
docker run --rm deepfake-frontend:dev npm run lint
docker run --rm deepfake-frontend:dev npm run typecheck
docker run --rm deepfake-frontend:dev npm run format:check
docker run --rm deepfake-frontend:dev npm run build
```

`npm run format` applies Prettier when run against a writable checkout. `npm start` serves the production output after `npm run build` in the same filesystem.
