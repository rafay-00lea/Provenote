# Provenote — Production Deployment Guide

This guide uses a professional, production-ready stack for **Provenote** (*"Know why you know."*):

- **Database:** **Neon** (managed PostgreSQL 16)
- **Backend API:** **Render** (Docker Web Service running FastAPI + Alembic)
- **Frontend UI:** **Vercel** (Global CDN + automatic HTTPS + SPA routing)

---

## Step 1 — Create PostgreSQL 16 Database on Neon

1. Sign in at [neon.tech](https://neon.tech) (use **Continue with GitHub**) and create a project named **`provenote`** (PostgreSQL **16**).
2. Copy the **Connection String** (example: `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`).
3. *(Optional)* Import your local Docker backup (`provenote_backup.sql`) into Neon from PowerShell:
   ```powershell
   psql "postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require" -f provenote_backup.sql
   ```
   *(If you don't have `psql` installed locally, you can run `alembic upgrade head` automatically on Render startup and start with a clean database.)*

---

## Step 2 — Deploy Backend API on Render

1. Sign in at [render.com](https://render.com) with GitHub.
2. Click **New + → Web Service** and connect **`rafay-00lea/Provenote`**.
3. Configure the service:
   - **Name:** `provenote-api`
   - **Branch:** `main`
   - **Root Directory:** `backend`
   - **Language / Runtime:** `Docker` (uses `backend/Dockerfile`)
   - **Health Check Path:** `/health`
4. Add **Environment Variables**:
   - `PROJECT_NAME` = `Provenote`
   - `DATABASE_URL` = *(paste your Neon Connection String)*
   - `SECRET_KEY` = *(generate a strong random 64-char secret, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`) *
   - `AI_PROVIDER` = `mock` *(or `openai` + set `OPENAI_API_KEY` if using live AI)*
   - `BACKEND_CORS_ORIGINS` = `http://localhost:5173` *(we will update this with your Vercel/custom domain URL in Step 4)*
5. *(Recommended for persistent file attachments)* Attach a **Persistent Disk** mounted at `/app/storage` and set `STORAGE_DIR=/app/storage`.
6. Click **Deploy Web Service**. Once live, open `https://<your-render-service>.onrender.com/health` and confirm `{"status":"healthy","project":"Provenote"}`.

---

## Step 3 — Deploy Frontend UI on Vercel

1. Sign in at [vercel.com](https://vercel.com) with GitHub.
2. Click **Add New → Project** and import **`rafay-00lea/Provenote`**.
3. Configure the project:
   - **Root Directory:** `frontend`
   - **Framework Preset:** `Vite`
4. Add **Environment Variable**:
   - `VITE_API_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash)*
5. Click **Deploy**. Vercel will build `frontend/` and give you `https://<your-app>.vercel.app`.

---

## Step 4 — Connect CORS & Your Custom Domain

1. **Update CORS on Render:**
   - In Render → **Environment** → set `BACKEND_CORS_ORIGINS` to:
     `https://<your-app>.vercel.app,https://<your-custom-domain>`
   - Save and let Render redeploy.
2. **Attach Your Purchased Domain on Vercel:**
   - In Vercel → **Settings → Domains** → add `yourdomain.com` (and `www.yourdomain.com`).
   - Add the **A** / **CNAME** DNS records Vercel shows at your domain registrar. Vercel provisions free automatic HTTPS/TLS.
3. *(Optional)* Add `api.yourdomain.com` as a Custom Domain on Render, point its `CNAME` DNS record to Render, and update `VITE_API_URL=https://api.yourdomain.com` on Vercel.
