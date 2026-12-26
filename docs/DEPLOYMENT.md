# Deployment Guide

## Architecture & Persistent Storage
- **Vercel (`vercel.json`):** Hosts **only** the static Vite frontend (`dist/`). It does **not** run `backend/server.py`.
- **Render (`render.yaml`):** Configured with `plan: starter` and an attached `1 GB` persistent disk (`mountPath: /var/data`) for `AGRISYNC_DB_PATH=/var/data/agrisync.db`.
- **Why not Free Tier for SQLite?** Render's free tier uses an ephemeral filesystem that wipes SQLite farmer/farm records on every restart or redeploy.
- **Estimated Render Cost:** Starter Web Service (~\$7/month) + 1 GB Persistent Disk (~\$0.25/month).

## Environment Variables
- `AGRISYNC_SECRET`, `AGRISYNC_DB_PATH`, `AGRISYNC_ALLOWED_ORIGINS`, optional `GEMINI_API_KEY`, optional `DATA_GOV_API_KEY`.
- Frontend build: `VITE_API_BASE_URL=https://<your-backend-host>`.
