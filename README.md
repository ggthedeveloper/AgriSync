# 🌱 AgriSync — Trustworthy India-Wide Digital Agriculture Platform

AgriSync is a verification-first agriculture platform built with React + Vite and a Python HTTP + SQLite backend.

## Working Integrations vs. Unavailable Features

### Operational
- **Weather Forecast:** Open-Meteo Geocoding & Forecast API (`GET /api/weather/live`), clearly distinguished from official IMD severe weather alerts (`https://mausam.imd.gov.in/`).
- **Farmer Auth & Multi-Farm Persistence:** SQLite (`users`, `farms`) with PBKDF2-SHA256 (`600,000` iterations), signed expiring session tokens, and per-IP rate limiting.
- **Image Quality Check & Pathology References:** `PIL` image quality verification + audited DPPQS IPM document references (all unverified chemical dosages disabled).
- **Source-Grounded RAG Assistant:** Retrieves only indexed official documents with specific document URLs; refuses unsupported queries and returns `"Verified data currently unavailable."` if the backend is unreachable.
- **Government Schemes:** Audited PM-KISAN, PMFBY, KCC (RBI), and e-NAM references linked to specific official guidelines.

### Currently Unavailable (Explicitly Disabled)
- **District Crop & Soil Advisory:** `data/verified_crop_advisory.json` currently has **0** verified records; `/api/advisory` returns `"Verified data currently unavailable."` rather than guessing or substituting locations.
- **Current GoI MSP Reference:** `data/verified_msp.json` has `verified_current: false`; `/api/market/msp` returns unavailable until a verified current-year feed is ingested.
- **Live AGMARKNET Mandi Prices:** Requires `DATA_GOV_API_KEY` in backend environment; returns unavailable without it.
- **Automated Image Disease Diagnosis:** Intentionally disabled pending an independently validated dataset & model.

## Deployment Architecture
- **Vercel (`vercel.json`):** Hosts **only** the static React/Vite frontend (`dist/`). It does **not** run the Python backend.
- **Python Backend (`render.yaml` / `Procfile`):** Must be deployed separately (e.g., Render/Railway/VPS) with `PORT`, `AGRISYNC_DB_PATH`, `AGRISYNC_SECRET`, and `AGRISYNC_ALLOWED_ORIGINS` configured, and `VITE_API_BASE_URL` set when building the frontend.
