# Deployment Guide

## Important Architecture Note
- **Vercel** hosts only the static Vite frontend (`dist/`). It does **not** deploy or run `backend/server.py`.
- Deploy the Python backend separately using `render.yaml` or `Procfile` on a persistent Python host with disk storage for `AGRISYNC_DB_PATH`.

## Required Environment Variables
### Backend
- `AGRISYNC_SECRET` — Strong random secret for signing session tokens.
- `AGRISYNC_DB_PATH` — Persistent disk path for SQLite (e.g., `/var/data/agrisync.db`).
- `AGRISYNC_ALLOWED_ORIGINS` — Comma-separated allowed frontend origins (e.g., `https://gg-agri-sync.vercel.app`).
- `GEMINI_API_KEY` — Optional, for Gemini RAG phrasing.
- `DATA_GOV_API_KEY` — Optional, for live `data.gov.in` AGMARKNET mandi rates.

### Frontend (Vercel / Static Build)
- `VITE_API_BASE_URL` — HTTPS URL of the deployed Python backend (leave empty for same-origin serving via `backend/server.py`).
