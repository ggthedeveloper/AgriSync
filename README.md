# 🌱 AgriSync — Trustworthy India-Wide Digital Agriculture Platform

AgriSync is a verification-first digital agriculture platform built with **React + Vite** and a **Python HTTP + SQLite** backend. Every external measurement, document citation, and recommendation carries explicit source attribution, retrieval timestamps, and honest unavailability states—zero synthetic fallback records.

---

## 📸 Application Screenshots

### 1. Landing & Farmer Authentication
Clean mobile-first dark onboarding for farmer sign-in and farm profile registration with multi-language selector (`EN`, `తె`, `हि`, `मर`, `த`).

![AgriSync Landing & Authentication](docs/screenshots/landing-auth.png)

### 2. Farmer Dashboard & Live Weather
Registered farm overview paired with live **Open-Meteo** district forecast, humidity/wind/rain probability, retrieval timestamp, and direct link to official **IMD** alerts.

![AgriSync Farmer Dashboard](docs/screenshots/dashboard.png)

### 3. Crop Diagnosis & Verified Symptom Reference
`PIL`-powered leaf photo quality checker (`resolution`, `brightness`, `sharpness`) paired with audited **DPPQS IPM** pathology guides (automated image diagnosis and unverified pesticide dosages remain intentionally disabled for farmer safety).

![AgriSync Crop Diagnosis](docs/screenshots/crop-diagnosis.png)

### 4. Multilingual AI Assistant (10 Indian Languages)
Source-grounded chat and voice assistant across **10 Indian languages** (`English`, `हिन्दी`, `తెలుగు`, `मराठी`, `தமிழ்`, `ಕನ್ನಡ`, `বাংলা`, `ગુજરાતી`, `ਪੰਜਾਬੀ`, `മലയാളം`) with clickable **DPPQS PDF** page-level citations and live Open-Meteo weather lookup.

![AgriSync AI Chat Assistant](docs/screenshots/ai-assistant-chat.png)

### 5. Live 1-on-1 Voice Conversation Mode
Hands-free conversational voice session with multi-turn context (`POST /api/chat`), pulsing voice orb, barge-in interrupt support, **MediaRecorder + Gemini multimodal audio transcription** fallback (`POST /api/voice-turn` via `gemini-3.5-flash-lite`) when browser Web Speech API lacks service access, and localized regional voice UI.

| Live 1-on-1 Call (English) | Live 1-on-1 Call (Telugu / Multilingual) |
|---|---|
| ![Live 1-on-1 English](docs/screenshots/ai-live-voice-en.png) | ![Live 1-on-1 Multilingual](docs/screenshots/ai-live-voice-multilingual.png) |

---

## 🔍 Working Integrations vs. Explicitly Disabled Features

### Operational
- **Live District Weather (`GET /api/weather/live`):** Powered by **Open-Meteo** Geocoding & Forecast API with retrieval timestamps and explicit **IMD** (`https://mausam.imd.gov.in/`) distinction notice.
- **Multilingual AI & Live 1-on-1 Voice (`POST /api/chat`, `POST /api/voice-turn`):**
  - Supports **10 Indian languages** (`en`, `hi`, `te`, `mr`, `ta`, `kn`, `bn`, `gu`, `pa`, `ml`) with Web Speech API + automatic **MediaRecorder + Gemini Audio** (`gemini-3.5-flash-lite`) transcription & Web Audio silence detection fallback.
  - Retrieves grounded passages from official indexed **DPPQS IPM PDF packages** (Rice, Cotton, Wheat) with exact page numbers and source URLs, keeps chemical spray safety guards active (`chemical-safety-guard`), and answers general/weather/scheme questions via `GEMINI_API_KEY`.
- **Farmer Auth, Multi-Farm & Persistence:** SQLite (`users`, `farms`, `chat_logs`, `community_posts`, `health_logs`) with **PBKDF2-SHA256** (`600,000` iterations), signed expiring session tokens, per-user farm isolation, and per-IP rate limiting.
- **Image Quality Check & Symptom References (`POST /api/diagnose`):** Evaluates photo clarity via `PIL` + `NumPy` and displays verified DPPQS/ICAR symptom references.
- **Freshness-Checked Schemes (`GET /api/market/schemes`):** Enforces valid effective dates, official document URLs, and a 90-day verification age limit (`MAX_SCHEME_VERIFICATION_AGE_DAYS = 90`).

### Explicitly Unavailable (Zero Fabrication)
- **District Crop & Soil Advisory (`GET /api/advisory`):** `data/verified_crop_advisory.json` currently has **0** verified provenance records; returns `"Verified data currently unavailable."` rather than substituting another district or state.
- **Current GoI MSP Reference (`GET /api/market/msp`):** `data/verified_msp.json` has `verified_current: false`; returns unavailable until a verified current-year GoI rate feed is loaded.
- **Live AGMARKNET Mandi Prices (`GET /api/market/mandis`):** Requires `DATA_GOV_API_KEY` in `backend/.env`; returns an honest unavailable state when unconfigured.
- **Automated Leaf Disease Classification:** Intentionally disabled until an independently validated dataset and model are established.

---

## 🚀 Local Setup & Verification

### 1. Backend Environment
Create `backend/.env` (gitignored) from `backend/.env.example`:
```env
GEMINI_API_KEY=your_gemini_api_key
# Optional for live mandi feeds:
# DATA_GOV_API_KEY=your_data_gov_api_key
```

### 2. Install & Run
```bash
# Install dependencies & build frontend
npm install
npm run build
pip install -r requirements.txt

# Start AgriSync backend + static frontend server
python3 backend/server.py
```
Open `http://127.0.0.1:8503/` in your browser.

### 3. Run Automated Tests
```bash
python3 -m pytest -v
```

---

## 📚 Additional Documentation & Deployment
- **API Reference:** [docs/API.md](docs/API.md)
- **Datasets & Provenance:** [docs/DATASETS.md](docs/DATASETS.md)
- **Deployment Guide:** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
- **Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md)

### Deployment Architecture
- **Vercel (`vercel.json`):** Hosts **only** the static React/Vite frontend (`dist/`). It does **not** run the Python backend.
- **Python Backend (`render.yaml` / `Procfile`):** Deploy persistently with `PORT`, `AGRISYNC_DB_PATH` (on persistent storage), `AGRISYNC_SECRET`, `GEMINI_API_KEY`, and `AGRISYNC_ALLOWED_ORIGINS` configured, and build the frontend with `VITE_API_BASE_URL` pointing to the backend URL.
