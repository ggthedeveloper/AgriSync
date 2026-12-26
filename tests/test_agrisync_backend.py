import base64
import io
from PIL import Image

from backend.advisory_engine import (
    analyze_image_quality_and_guidance,
    ask_rag_agronomist,
    get_cacp_msp_reference,
    get_verified_crop_advisory,
    list_verified_regions,
    retrieve_verified_context,
    search_verified_disease_symptoms,
)
from backend.database import (
    add_farm,
    create_user_with_farm,
    get_govt_schemes,
    get_user_by_id,
    get_user_by_phone,
    init_db,
)
from backend.live_data import fetch_official_agmarknet_mandis
from backend.security import (
    SlidingWindowRateLimiter,
    create_session_token,
    hash_password,
    verify_password,
    verify_session_token,
)


def _make_b64_png(size=(256, 256), rgb=(60, 140, 60)):
    img = Image.new("RGB", size, rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_password_hashing_and_verification():
    h = hash_password("Kisan@2026")
    assert verify_password("Kisan@2026", h) is True
    assert verify_password("wrong", h) is False


def test_session_token_roundtrip():
    tok = create_session_token(7, "9876543210")
    assert verify_session_token(tok) == (7, "9876543210")
    assert verify_session_token(tok + "tamper") is None


def test_rate_limiter_blocks_excess_requests():
    rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert rl.allow("127.0.0.1") is True
    assert rl.allow("127.0.0.1") is True
    assert rl.allow("127.0.0.1") is False


def test_user_registration_and_multi_farm_sqlite(tmp_path):
    db = tmp_path / "prod.db"
    init_db(db)
    user = create_user_with_farm(
        "Ramesh", "9876543210", hash_password("secret123"), "hi",
        {"name": "North Plot", "district": "Karnal", "state": "Haryana", "acres": 4, "soil_type": "Alluvial"},
        db_path=db,
    )
    assert user["name"] == "Ramesh"
    assert len(user["farms"]) == 1
    add_farm(user["id"], {"name": "South Plot", "district": "Karnal", "acres": 2.5}, db_path=db)
    reloaded = get_user_by_id(user["id"], db_path=db)
    assert len(reloaded["farms"]) == 2
    assert get_user_by_phone("9876543210", db_path=db)["id"] == user["id"]


def test_verified_regions_cover_india():
    regions = list_verified_regions()
    states = {r["state"] for r in regions}
    assert len(states) >= 34


def test_advisory_strict_district_match_and_no_silent_substitution():
    ok = get_verified_crop_advisory(district="Shimla", season="Kharif", soil="Mountain")
    assert ok["available"] is True
    assert any(r["crop"] == "Apple" for r in ok["recommendations"])

    missing = get_verified_crop_advisory(district="NonExistentTown123", season="Kharif")
    assert missing["available"] is False
    assert "Verified data currently unavailable" in missing["message"]
    assert missing["recommendations"] == []


def test_cacp_msp_reference_has_source_attribution():
    msp = get_cacp_msp_reference()
    assert msp["available"] is True
    assert "CACP" in msp["source"]
    assert len(msp["items"]) >= 10


def test_agmarknet_returns_unavailable_without_key_never_fake_prices(monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr("backend.live_data._load_env_var", lambda _k: None)
    res = fetch_official_agmarknet_mandis(state="Punjab")
    assert res["available"] is False
    assert "Verified data currently unavailable" in res["message"]
    assert res["records"] == []


def test_image_quality_check_disables_automated_diagnosis():
    res = analyze_image_quality_and_guidance(_make_b64_png((64, 64), (10, 10, 10)))
    assert res["automated_diagnosis_enabled"] is False
    assert res["quality_ok"] is False
    assert len(res["quality_issues"]) >= 1
    assert "disabled" in res["limitation_notice"].lower()


def test_disease_symptom_search_returns_icar_reference():
    res = search_verified_disease_symptoms(crop="Paddy", query="diamond")
    assert res["available"] is True
    assert "ICAR" in res["source"]
    assert any("Blast" in item["disease"] for item in res["items"])


def test_rag_refuses_ungrounded_query(monkeypatch):
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: None)
    res = ask_rag_agronomist("quantum cryptocurrency trading on mars", {})
    assert res["available"] is False
    assert "Insufficient verified evidence" in res["answer"]


def test_rag_returns_citations_for_grounded_query(monkeypatch):
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: None)
    cites = retrieve_verified_context("PM-KISAN scheme for Paddy", {"district": "Guntur", "season": "Kharif"})
    assert len(cites) >= 1
    res = ask_rag_agronomist("PM-KISAN scheme for Paddy", {"district": "Guntur", "season": "Kharif"}, language="hi")
    assert res["available"] is True
    assert len(res["citations"]) >= 1


def test_schemes_seeded_with_official_portals(tmp_path):
    db = tmp_path / "sch.db"
    init_db(db)
    schemes = get_govt_schemes(db_path=db)
    assert len(schemes) >= 5
    assert all(s["portal"].startswith("https://") for s in schemes)
