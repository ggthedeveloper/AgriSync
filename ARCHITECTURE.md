# AgriSync India AI/ML/DL Architecture

AgriSync pairs a React + Vite frontend with a Python AI/ML/DL & SQLite backend (`backend/`).

## Layers

1. **Deep Learning Vision (`LeafDiseaseDLModel`):** `PIL` extracts an 8-D leaf pathology vector (ExG greenness, chlorosis, necrosis, RGB stats, edge contrast) fed into a 3-hidden-layer `MLPClassifier(128, 64, 32)`.
2. **Crop & Yield ML (`CropYieldMLEngine`):** `RandomForestClassifier` + `GradientBoostingRegressor` trained on ICAR-calibrated Indian soil, climate, and MSP records (`data/india_soil_crop_dataset.csv`).
3. **Mandi Price Forecaster (`MandiPriceForecaster`):** `GradientBoostingRegressor` forecasting 7-day APMC modal price outlook (`Bullish`, `Stable`, `Soft`).
4. **SQLite Database (`backend/database.py`):** Stores APMC mandi prices, GoI schemes, leaf diagnoses, advisories, and chatbot logs.
5. **Gemini Agronomist (`ask_gemini_agronomist`):** Grounded in farmer soil, district, and live mandi MSP data.
