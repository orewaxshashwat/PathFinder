# PathFinder 2.0 — Deployment Guide (M6e)

PathFinder 2.0 uses a **split deployment**:

- **Frontend (`apps/web`) → Vercel** (Next.js 15.5, React 19, Three.js GLSL, `@xyflow/react`)
- **Backend (`apps/api` + `crates/pathfinder_core`) → Container host with persistent disk** (Railway, Render, or Fly.io)

> Why not put `apps/api` on serverless Vercel Functions? Our backend relies on persistent local disk (`SQLite WAL`, `ChromaDB`, LangGraph `AsyncSqliteSaver`), background `asyncio.Task` execution, an in-memory SSE `RunEventBus`, and a `20 MB` upload cap (serverless Functions cap request bodies at `4.5 MB` and recycle local disk).

---

## 1. Deploy Frontend (`apps/web`) on Vercel — Works Right Now!

You don't need to wait for your `.xyz` domain or backend to deploy the showcase:

1. Go to [vercel.com/new](https://vercel.com/new) and import `orewaxshashwat/PathFinder`.
2. **Important:** Set **Root Directory** to `apps/web` (leave build/install defaults — Vercel auto-detects Next.js and `npm` from `apps/web/package-lock.json`).
3. Add environment variable (for Production + Preview once the backend URL exists):
   - `NEXT_PUBLIC_API_BASE_URL` = `https://api.<yourdomain>.xyz` *(or your Railway URL temporarily)*
   - **Never** put `GOOGLE_API_KEY`, `GROQ_API_KEY`, `TINYFISH_API_KEY`, or GitHub PATs in `NEXT_PUBLIC_*`.
4. Click **Deploy** — you immediately get a live `https://<project>.vercel.app` URL.

---

## 2. Deploy Backend (`apps/api` + Rust `PyO3 v2`) on Render Free (\$0)

1. Go to [dashboard.render.com](https://dashboard.render.com) → **New → Web Service** (or **Blueprint** to auto-load [`render.yaml`](../render.yaml)).
2. Connect `orewaxshashwat/PathFinder` (`main` branch).
3. Settings:
   - **Runtime:** `Docker` (reads repo-root [`Dockerfile`](../Dockerfile))
   - **Instance Type:** `Free` (`512 MB` RAM, sleeps after 15 min idle, ephemeral `/data`)
   - **Health Check Path:** `/health`
4. Set Environment Variables:

| Variable | Value / Example |
| :--- | :--- |
| `APP_ENV` | `production` |
| `DATA_DIR` | `/data` |
| `SQLITE_PATH` | `/data/pathfinder.db` |
| `CHECKPOINT_SQLITE_PATH` | `/data/checkpoints.db` |
| `CHROMA_DIR` | `/data/chroma` |
| `ENABLE_OLLAMA_FALLBACK` | `false` |
| `CORS_ORIGINS` | `["https://<project>.vercel.app","https://<yourdomain>.xyz","https://www.<yourdomain>.xyz","http://localhost:3000"]` |
| `GOOGLE_API_KEY` | *(Optional — rotate any expired `401` local key first!)* |
| `GROQ_API_KEY` | *(Optional server fallback key)* |
| `OPENROUTER_API_KEY` | *(Optional server fallback key)* |
| `TINYFISH_API_KEY` | *(Optional web discovery key)* |

*(Users can always supply their own **RAM-only BYOK keys & GitHub PATs** inside `/workbench` → **Keys**.)*

> **Upgrading Later (Zero Vendor Lock-In):**
> - **Railway** (easiest persistent `/data` volume, ~\$5/mo Hobby): already configured via [`railway.json`](../railway.json). Mount a volume at `/data`; if logs show `PermissionError`, add `RAILWAY_RUN_UID=0`.
> - **Oracle Cloud Always Free VM** (\$0 forever, `24 GB` RAM + `200 GB` disk): run the exact same `Dockerfile` with Docker Compose + Caddy for HTTPS.
> - **Switching backend hosts with `.xyz`:** just update the `api` `CNAME` record in `gen.xyz` — no Vercel rebuild needed!

---

## 3. Connect Your `.xyz` Domain (Once `gen.xyz` Activates)

Do **not** transfer the domain — just add DNS records in `gen.xyz`'s DNS panel:

1. **Frontend (Vercel):**
   - In Vercel → Project Settings → **Domains**, add `<yourdomain>.xyz` (or `pathfinder.<yourdomain>.xyz` if keeping root for a portfolio).
   - Copy the **exact** `A` / `CNAME` / `TXT` records Vercel displays into `gen.xyz` DNS.
   - Keep any existing `MX` or email verification `TXT` records untouched.
2. **Backend (Railway / Render / Fly.io):**
   - Add custom domain `api.<yourdomain>.xyz` (or `api-pathfinder.<yourdomain>.xyz`) in the backend host dashboard.
   - Copy the exact `CNAME` target it gives you into `gen.xyz` DNS.
3. Update both sides with the final URLs:
   - Vercel env: `NEXT_PUBLIC_API_BASE_URL=https://api.<yourdomain>.xyz` *(triggers a quick redeploy because `NEXT_PUBLIC_*` is inlined at build time).*
   - Backend env: confirm `CORS_ORIGINS` includes `https://<yourdomain>.xyz`.

---

## 4. Post-Deploy Smoke Test Checklist

- [ ] `https://api.<yourdomain>.xyz/health` returns `200 OK` with `"sqlite": true, "chroma": true`.
- [ ] `https://<yourdomain>.xyz` loads `/` cleanly with WebGL shaders and Light ↔ Dark `#18191c` theme switch (`0` console errors).
- [ ] `https://<yourdomain>.xyz/workbench` shows green **`OK · V2.0.0`** in the top bar.
- [ ] Test a real public repo + `.txt` upload run and confirm `repo_profiled` reports **`rust-pyo3-v2`**, `Blast Radius` renders nodes/edges, and `Export PDF` / `Export BibTeX` download cleanly.
- [ ] Restart/redeploy the backend once and verify run history persists from `/data`.
