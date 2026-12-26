# Changelog

## feature/india-ai-ml-backend

- Added real Indian ICAR/APMC/GoI datasets in `data/`.
- Added SQLite database persistence (`backend/database.py`).
- Added Deep Learning `MLPClassifier` leaf disease scanner, `RandomForest` + `GradientBoosting` crop/yield & mandi ML engines, and Gemini AI agronomist (`backend/ml_engine.py`, `backend/server.py`).
- Wired React frontend (`src/App.jsx`, `Advisor.jsx`, `Market.jsx`, `AIChatbot.jsx`) via Vite `/api` proxy.
