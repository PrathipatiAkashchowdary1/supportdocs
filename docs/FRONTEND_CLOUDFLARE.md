# Deploying the frontend to Cloudflare Pages

The frontend is static files, so Cloudflare Pages hosts it for free. Everything it needs is already in the repository:

| File | What it does |
|---|---|
| `frontend/.env.production` | Public API address (`https://api.supportdocs.in`) baked into the build. Not a secret. Change it if the API moves. |
| `frontend/public/_redirects` | Sends every path to the app so a page refresh on `/admin/employees` works. |
| `frontend/public/_headers` | Security headers and long caching for `/assets/*`. |
| `frontend/wrangler.toml` | Project name and output folder for Cloudflare's tools. |
| `frontend/.node-version` | Node 20, used by Cloudflare's build. |

## Option 1: automatic deploys from GitHub (recommended)

1. Cloudflare dashboard: **Workers & Pages -> Create -> Pages -> Connect to Git**, pick this repository.
2. Settings:

| Setting | Value |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Root directory | `frontend` |
| Build command | `npm ci && npm run build` |
| Build output directory | `dist` |

No environment variables are needed. 3. Add `supportdocs.in` under **Custom domains**.

From then on, every push to `main` builds and deploys the site. Other branches get preview addresses.

## Option 2: one command from your computer

```powershell
cd frontend
npm ci          # first time only
npm run deploy
```

It builds, then uploads `dist` to the Pages project named `supportdocs` as a production deployment. The first run opens a browser so you can sign in to Cloudflare.
A project connected to Git (option 1) cannot also take direct uploads: use one option or the other for a given project.

## Checks after a deploy

* `https://supportdocs.in` loads, and `https://supportdocs.in/login` also loads when opened directly (not only by clicking).
* In the browser console there are no CORS errors. If there are, the API's `CORS_ORIGINS` (in `/etc/hr-letters/env` on the server) must list the exact site address.
* If the API address changed, edit `frontend/.env.production` and deploy again: the address is part of the build.
