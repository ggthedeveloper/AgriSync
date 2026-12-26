# 🌱 AgriSync — Trustworthy India-Wide Digital Agriculture Platform

AgriSync is a verification-first agriculture platform for Indian farmers across all 28 States and 8 Union Territories, built with React + Vite and a Python SQLite backend.

## Trust & Verification Policy
- **No synthetic ML or fabricated data:** Automated image-based disease diagnosis and synthetic mandi price forecasting are intentionally disabled until independently validated datasets/models are integrated.
- **Live & Official Integrations:**
  - **Weather:** Open-Meteo Geocoding & Forecast API (`GET /api/weather/live`), clearly distinguished from official IMD alerts (`https://mausam.imd.gov.in/`).
  - **Mandi Prices:** Official `data.gov.in` AGMARKNET API (`DATA_GOV_API_KEY`) — never mixed with sample prices; displays `"Verified data currently unavailable."` when unconfigured.
  - **MSP & Schemes:** GoI CACP MSP reference & official portals (PM-KISAN, PMFBY, KCC, Soil Health Card, e-NAM).
  - **Crop Advisory:** Strict Indian district/season matching against ICAR/SAU records (`data/india_soil_crop_dataset.csv`) without silent location substitution.
  - **AI Assistant:** Source-grounded RAG over indexed AgriSync documents with explicit citations and refusal when evidence is insufficient.

## Running Locally
```bash
pip install -r requirements.txt
cp backend/.env.example backend/.env
python3 -m pytest -v
npm install && npm run build
python3 backend/server.py
```
Open `http://127.0.0.1:8503/`.
