# AgriSync Production Architecture

AgriSync is a trust-first digital agriculture platform built on React + Vite and a Python HTTP + SQLite backend.

## Core Design Principles

- **Zero Fabricated Data:** No synthetic ML training, no sample mandi prices mixed into live feeds, and no silent district/state substitution.
- **Explicit Source & Timestamp Attribution:** Every weather, MSP, scheme, and advisory payload includes `source` and `retrieved_at`.
- **Honest Unavailable States:** Missing external API keys or unsupported districts explicitly return `"Verified data currently unavailable."`

## Backend Modules (`backend/`)

- `backend/security.py`: PBKDF2-SHA256 password hashing (120,000 iterations), HMAC-SHA256 signed session tokens, and per-IP sliding-window rate limiting.
- `backend/database.py`: SQLite schema (`users`, `farms`, `live_mandi_cache`, `govt_schemes`, `chat_logs`) with foreign keys.
- `backend/live_data.py`: Open-Meteo geocoding & meteorological forecast client (clearly distinguished from official IMD alerts) and official `data.gov.in` AGMARKNET client.
- `backend/advisory_engine.py`: Strict district/season ICAR/SAU crop advisory, CACP MSP reference, PIL image quality verification + ICAR symptom reference (automated image diagnosis intentionally disabled), and source-grounded RAG over indexed verified documents.
- `backend/server.py`: REST API + static `dist/` server with structured logging and `/api/health/sources`.
