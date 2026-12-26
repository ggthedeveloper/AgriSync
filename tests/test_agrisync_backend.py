import io
from PIL import Image
from backend.config import DATA_DIR, DEFAULT_HOST, DEFAULT_PORT, GEMINI_MODELS
from backend.database import (
    get_govt_schemes,
    get_mandi_prices,
    get_recent_diagnoses,
    init_db,
    save_advisory,
    save_chat_log,
    save_diagnosis,
)
from backend.ml_engine import (
    CROP_ML_ENGINE,
    LEAF_DL_MODEL,
    MANDI_FORECASTER,
    _local_agronomist_fallback,
    ask_gemini_agronomist,
    decode_base64_image,
    extract_leaf_features,
)


def _make_png_bytes(rgb):
    img = Image.new("RGB", (64, 64), rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def test_config_paths_exist():
    assert DATA_DIR.is_dir()
    assert DEFAULT_HOST == "127.0.0.1"
    assert DEFAULT_PORT == 8503
    assert len(GEMINI_MODELS) >= 1

def test_soil_crop_csv_exists_and_nonempty():
    csv_file = DATA_DIR / "india_soil_crop_dataset.csv"
    assert csv_file.is_file()
    lines = csv_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) >= 20

def test_mandi_prices_csv_exists_and_nonempty():
    csv_file = DATA_DIR / "india_mandi_prices.csv"
    assert csv_file.is_file()
    lines = csv_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) >= 10

def test_crop_diseases_json_valid():
    import json
    items = json.loads((DATA_DIR / "india_crop_diseases.json").read_text(encoding="utf-8"))
    assert len(items) >= 6
    assert all("disease" in x and "treatment" in x for x in items)

def test_govt_schemes_json_valid():
    import json
    items = json.loads((DATA_DIR / "india_govt_schemes.json").read_text(encoding="utf-8"))
    assert len(items) >= 5
    assert any(x["id"] == "pm_kisan" for x in items)

def test_sqlite_init_and_mandi_seeding(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    mandis = get_mandi_prices(db_path=db)
    assert len(mandis) >= 10

def test_sqlite_mandi_crop_filter(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    paddy = get_mandi_prices(crop="Paddy", db_path=db)
    assert len(paddy) >= 2
    assert all(r["crop"].lower() == "paddy" for r in paddy)

def test_sqlite_schemes_seeding(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    schemes = get_govt_schemes(db_path=db)
    assert len(schemes) >= 5

def test_sqlite_diagnosis_persistence(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    row_id = save_diagnosis({
        "crop": "Paddy",
        "disease": "Rice Leaf Blast",
        "severity": "High",
        "confidence": 91.2,
        "symptoms": "Diamond lesions",
        "treatment": "Tricyclazole",
    }, db_path=db)
    assert row_id >= 1
    recent = get_recent_diagnoses(limit=5, db_path=db)
    assert len(recent) == 1 and recent[0]["crop"] == "Paddy"

def test_sqlite_advisory_persistence(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    row_id = save_advisory("Guntur", "Black", "Kharif", "Cotton", 88.0, db_path=db)
    assert row_id >= 1

def test_sqlite_chat_log_persistence(tmp_path):
    db = tmp_path / "test.db"
    init_db(db)
    row_id = save_chat_log("Best Kharif crop?", "Cotton or Paddy.", "gemini-3.5-flash-lite", db_path=db)
    assert row_id >= 1

def test_extract_leaf_features_shape():
    feats = extract_leaf_features(_make_png_bytes((40, 150, 45)))
    assert feats.shape == (8,)

def test_extract_leaf_features_green_exg_positive():
    feats = extract_leaf_features(_make_png_bytes((30, 180, 30)))
    assert feats[3] > 0.3

def test_dl_leaf_model_predicts_healthy_green_leaf():
    res = LEAF_DL_MODEL.predict_from_bytes(_make_png_bytes((55, 145, 55)))
    assert res["model"] == "MLPClassifier-128-64-32"
    assert 0.0 <= res["confidence"] <= 100.0

def test_dl_leaf_model_predicts_chlorotic_yellow_leaf():
    res = LEAF_DL_MODEL.predict_from_bytes(_make_png_bytes((150, 140, 40)))
    assert res["id"] in LEAF_DL_MODEL.classes
    assert res["treatment"]

def test_dl_leaf_model_returns_vision_metrics():
    res = LEAF_DL_MODEL.predict_from_bytes(_make_png_bytes((90, 110, 50)))
    assert "greenness_exg" in res["features"]
    assert "chlorosis_ratio" in res["features"]
    assert "necrosis_ratio" in res["features"]

def test_decode_base64_image_handles_data_url():
    import base64
    raw = _make_png_bytes((40, 120, 40))
    data_url = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    assert decode_base64_image(data_url) == raw

def test_crop_ml_engine_returns_top_k_recommendations():
    recs = CROP_ML_ENGINE.recommend(soil="Black", season="Kharif", acres=10.0, top_k=5)
    assert len(recs) == 5
    assert recs[0]["suitability_pct"] >= recs[-1]["suitability_pct"]

def test_crop_ml_engine_rabi_wheat_alluvial():
    recs = CROP_ML_ENGINE.recommend(soil="Alluvial", season="Rabi", temp=18.5, rainfall=150.0, top_k=5)
    crops = [r["crop"] for r in recs]
    assert "Wheat" in crops

def test_crop_ml_engine_profit_scales_with_acres():
    r1 = CROP_ML_ENGINE.recommend(acres=1.0, top_k=1)[0]
    r5 = CROP_ML_ENGINE.recommend(acres=5.0, top_k=1)[0]
    assert r5["est_total_inr"] > r1["est_total_inr"]

def test_crop_ml_engine_yield_and_msp_positive():
    recs = CROP_ML_ENGINE.recommend(soil="Red", season="Kharif", top_k=3)
    assert all(r["predicted_yield_q_ha"] > 0 and r["msp_inr_q"] > 0 for r in recs)

def test_mandi_forecaster_returns_valid_outlook():
    res = MANDI_FORECASTER.forecast(modal_price=2350, msp=2300, arrivals_tonnes=1200, trend_7d=2.5)
    assert res["outlook"] in {"Bullish", "Stable", "Soft"}
    assert res["projected_modal_inr"] > 0

def test_mandi_forecaster_soft_on_negative_trend():
    res = MANDI_FORECASTER.forecast(modal_price=5000, msp=4500, arrivals_tonnes=2300, trend_7d=-3.8)
    assert res["expected_change_pct"] < 1.0

def test_local_agronomist_fallback_mentions_district():
    txt = _local_agronomist_fallback({"loc": "Guntur", "soil": "Black", "season": "Kharif"}, "When to irrigate?")
    assert "Guntur" in txt and "1800-180-1551" in txt

def test_ask_gemini_agronomist_missing_key_falls_back(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("backend.ml_engine._load_gemini_key", lambda: None)
    res = ask_gemini_agronomist({"loc": "Karnal", "soil": "Alluvial"}, "Wheat rust control?")
    assert res["available"] is False
    assert "Karnal" in res["answer"]


def test_all_indian_regions_present_in_dataset():
    regions = CROP_ML_ENGINE.list_regions()
    states = {r["state"] for r in regions}
    assert len(states) >= 34


def test_location_personalized_shimla_recommends_apple():
    recs = CROP_ML_ENGINE.recommend(loc="Shimla", season="Kharif", top_k=3)
    assert recs[0]["regional_match"] is True
    assert any(r["crop"] == "Apple" for r in recs)


def test_location_personalized_kochi_recommends_paddy():
    recs = CROP_ML_ENGINE.recommend(loc="Kochi", season="Kharif", top_k=3)
    assert recs[0]["regional_match"] is True
    assert any(r["crop"] == "Paddy" for r in recs)


def test_sqlite_mandis_prioritize_user_location(tmp_path):
    db = tmp_path / "loc.db"
    init_db(db)
    mandis = get_mandi_prices(loc="Shimla", db_path=db)
    assert mandis[0]["district"] == "Shimla"


def test_official_agmarknet_handles_missing_key(monkeypatch):
    from backend.live_data import fetch_official_agmarknet_mandis
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr("backend.live_data._load_env_var", lambda _k: None)
    res = fetch_official_agmarknet_mandis(state="Punjab")
    assert res["live"] is False
    assert "SQLite" in res["source"]
