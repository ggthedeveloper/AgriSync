# AgriSync REST API Reference

- `GET /api/health` — Engine status and explicit capability flags (`automated_image_diagnosis: false`, `synthetic_forecasting: false`).
- `GET /api/health/sources` — Live configuration status of SQLite, Open-Meteo, `data.gov.in` AGMARKNET, Gemini RAG, and ICAR regional coverage.
- `POST /api/auth/register` / `POST /api/auth/login` / `GET /api/auth/me` — Farmer registration, PBKDF2 login, and Bearer token verification.
- `GET /api/farms` / `POST /api/farms` — Multi-farm management per authenticated farmer.
- `GET /api/weather/live?loc=<district>` — Open-Meteo Indian geocoding + forecast (explicitly distinguished from official IMD alerts).
- `POST /api/advisory` — Strict district/season ICAR/SAU regional crop advisory (no silent substitution).
- `GET /api/market/mandis` — Live `data.gov.in` AGMARKNET prices (or explicit unavailable state when unconfigured).
- `GET /api/market/msp` — GoI CACP MSP reference rates.
- `GET /api/market/schemes` — Verified Government of India farmer welfare schemes.
- `POST /api/diagnose` / `GET /api/diseases` — PIL image quality check + ICAR symptom-information assistant (automated visual diagnosis disabled).
- `POST /api/chat` — Multilingual (`en`, `hi`, etc.) source-grounded RAG assistant with citations.
