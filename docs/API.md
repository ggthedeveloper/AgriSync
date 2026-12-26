# AgriSync REST API

- `GET /api/health` — Returns backend engine and active DL/ML model status.
- `GET /api/market/mandis` — Returns Indian APMC mandi prices from SQLite with ML 7-day forecast.
- `GET /api/market/schemes` — Returns Government of India farmer schemes from SQLite.
- `POST /api/diagnose` — Accepts `{ "image_base64": "..." }`, runs DL leaf inference, persists to SQLite.
- `GET /api/diagnose/history` — Returns recent persisted leaf diagnoses.
- `POST /api/recommend-crops` — Runs ML crop suitability + yield + profit estimation.
- `POST /api/chat` — Answers farmer questions via Gemini grounded in farm & mandi context.
