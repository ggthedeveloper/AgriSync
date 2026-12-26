import base64
import io
import json
from PIL import Image

from backend.advisory_engine import (
    analyze_image_quality_and_guidance,
    ask_rag_agronomist,
    get_cacp_msp_reference,
    get_verified_crop_advisory,
    retrieve_verified_context,
    search_verified_disease_symptoms,
)
from backend.database import (
    add_farm,
    create_user_with_farm,
    delete_farm,
    get_farm_by_id,
    get_govt_schemes,
    init_db,
)
from backend.live_data import (
    fetch_official_agmarknet_mandis,
    validate_agmarknet_records,
    validate_weather_payload,
)
from backend.security import (
    PBKDF2_ITERATIONS,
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


def test_wrong_district_state_combination_rejected():
    sample_records = [{
        "state": "Punjab",
        "district": "Ludhiana",
        "season": "Rabi",
        "crop": "Wheat",
        "soil": "Alluvial",
        "year": "2024-25",
        "geographical_coverage": "Ludhiana district, Punjab",
        "publication_ref": "PAU Rabi Package of Practices 2024-25",
        "source_url": "https://www.pau.edu/",
    }]
    res = get_verified_crop_advisory(
        district="Ludhiana", state="Kerala", season="Rabi", records_override=sample_records
    )
    assert res["available"] is False
    assert res["recommendations"] == []


def test_missing_requested_season_never_substitutes_other_season():
    sample_records = [{
        "state": "Punjab",
        "district": "Ludhiana",
        "season": "Rabi",
        "crop": "Wheat",
        "soil": "Alluvial",
        "year": "2024-25",
        "geographical_coverage": "Ludhiana district, Punjab",
        "publication_ref": "PAU Rabi Package of Practices 2024-25",
        "source_url": "https://www.pau.edu/",
    }]
    res = get_verified_crop_advisory(
        district="Ludhiana", state="Punjab", season="Zaid", records_override=sample_records
    )
    assert res["available"] is False
    assert res["recommendations"] == []


def test_unsupported_crop_recommendation_without_provenance_rejected():
    unverified = [{"state": "Andhra Pradesh", "district": "Guntur", "season": "Kharif", "crop": "Paddy"}]
    res = get_verified_crop_advisory(
        district="Guntur", state="Andhra Pradesh", season="Kharif", records_override=unverified
    )
    assert res["available"] is False
    assert res["recommendations"] == []


def test_outdated_or_unverified_msp_never_labeled_current(tmp_path):
    msp_file = tmp_path / "old_msp.json"
    msp_file.write_text(json.dumps({
        "source_name": "CACP GoI",
        "source_url": "https://desagri.gov.in/",
        "verified_current": False,
        "effective_year": "2022-23",
        "marketing_season": "Kharif",
        "items": [{"crop": "Paddy", "msp_inr_q": 2040}],
    }), encoding="utf-8")
    res = get_cacp_msp_reference(msp_path=msp_file)
    assert res["available"] is False
    assert res["items"] == []


def test_missing_api_price_fields_rejected():
    raw = [
        {"market": "Guntur", "district": "Guntur", "state": "AP", "commodity": "Paddy", "arrival_date": "26/12/2026", "min_price": 2200, "modal_price": 2300, "max_price": 2400},
        {"market": "Incomplete", "district": "X", "state": "Y", "commodity": "Paddy", "arrival_date": "", "min_price": None, "modal_price": 2100, "max_price": 2200},
        {"market": "Inverted", "district": "X", "state": "Y", "commodity": "Paddy", "arrival_date": "26/12/2026", "min_price": 3000, "modal_price": 2500, "max_price": 2000},
    ]
    valid = validate_agmarknet_records(raw)
    assert len(valid) == 1
    assert valid[0]["mandi"] == "Guntur"


def test_missing_weather_fields_never_defaulted_to_zero():
    incomplete = {"current": {"temperature_2m": 28, "relative_humidity_2m": None, "wind_speed_10m": 10, "weather_code": 1}, "daily": {"precipitation_probability_max": [20]}}
    res = validate_weather_payload(incomplete, {"name": "Guntur", "admin1": "Andhra Pradesh", "lat": 16.3, "lng": 80.4})
    assert res["available"] is False
    assert "missing" in res["message"].lower()


def test_untraceable_disease_chemical_dosages_disabled():
    res = search_verified_disease_symptoms(crop="Paddy", query="spindle-shaped")
    assert res["chemical_dosage_disabled"] is True
    assert all(item["chemical_dosage_disabled"] is True for item in res["items"])
    assert all(item["source_url"].startswith("https://") for item in res["items"])
    img_res = analyze_image_quality_and_guidance(_make_b64_png((64, 64), (10, 10, 10)))
    assert img_res["automated_diagnosis_enabled"] is False
    assert img_res["quality_ok"] is False


def test_irrelevant_rag_retrieval_refused(monkeypatch):
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: None)
    monkeypatch.setattr("backend.live_data.fetch_live_web_reference", lambda q: None)
    cites = retrieve_verified_context("best smartphone camera under 20000 rupees", {"district": "Guntur"})
    assert cites == []
    res = ask_rag_agronomist("spray pesticide dosage for smartphone camera", {})
    assert res["available"] is False
    assert "cannot suggest unverified chemical pesticide dosages" in res["answer"] or "Insufficient verified evidence" in res["answer"]


def test_unauthorized_farm_access_isolated(tmp_path):
    db = tmp_path / "iso.db"
    init_db(db)
    u1 = create_user_with_farm("Farmer A", "9111111111", hash_password("pass123"), "en", {"name": "A Plot", "district": "Guntur"}, db_path=db)
    u2 = create_user_with_farm("Farmer B", "9222222222", hash_password("pass123"), "en", {"name": "B Plot", "district": "Karnal"}, db_path=db)
    u1_farm_id = u1["farms"][0]["id"]
    assert get_farm_by_id(u1_farm_id, u1["id"], db_path=db) is not None
    assert get_farm_by_id(u1_farm_id, u2["id"], db_path=db) is None
    assert delete_farm(u1_farm_id, u2["id"], db_path=db) is False


def test_authentication_and_session_expiration():
    h = hash_password("Kisan@2026")
    assert h.startswith(f"pbkdf2_sha256${PBKDF2_ITERATIONS}$")
    assert verify_password("Kisan@2026", h) is True
    assert verify_password("wrong", h) is False

    valid_tok = create_session_token(1, "9876543210", ttl_seconds=60)
    assert verify_session_token(valid_tok) == (1, "9876543210")
    assert verify_session_token(valid_tok + "x") is None

    expired_tok = create_session_token(1, "9876543210", ttl_seconds=-10)
    assert verify_session_token(expired_tok) is None


def test_rate_limiter_and_agmarknet_unavailable(monkeypatch):
    rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert rl.allow("10.0.0.1") is True
    assert rl.allow("10.0.0.1") is True
    assert rl.allow("10.0.0.1") is False

    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr("backend.live_data._load_env_var", lambda _k: None)
    res = fetch_official_agmarknet_mandis(state="Punjab")
    assert res["available"] is False
    assert res["records"] == []


def test_chatbot_has_no_hardcoded_faq_or_fallback_answers():
    from pathlib import Path
    code = Path("src/components/AIChatbot.jsx").read_text(encoding="utf-8")
    assert "faqResponses" not in code
    assert "generateResponse" not in code
    assert "Verified data currently unavailable" in code
    assert not Path("src/components/VoiceAssistant.jsx").exists()


def test_schemes_freshness_rejects_unverified_and_expired(tmp_path):
    from backend.advisory_engine import get_verified_schemes_response, load_diseases
    sch_file = tmp_path / "schemes.json"
    sch_file.write_text(json.dumps([
        {"id": "old", "name": "Expired Scheme", "effective_until": "2020-01-01", "verified_fresh": True, "last_verified_at": "2024-01-01", "portal": "https://pmkisan.gov.in/Documents/RevisedPMKISANOperationalGuidelines.pdf"},
        {"id": "unv", "name": "Unverified Scheme", "effective_until": "2028-01-01", "verified_fresh": False, "last_verified_at": "2026-12-26", "portal": "https://pmkisan.gov.in/Documents/RevisedPMKISANOperationalGuidelines.pdf"},
    ]), encoding="utf-8")
    resp = get_verified_schemes_response(schemes_path=sch_file)
    assert resp["available"] is False
    assert resp["schemes"] == []
    diseases = load_diseases()
    assert len(diseases) >= 3


def test_real_pdf_chunk_retrieval_and_page_level_citations():
    from backend.advisory_engine import load_doc_chunks, retrieve_verified_context
    chunks = load_doc_chunks()
    assert len(chunks) >= 150
    cites = retrieve_verified_context("rice leaf blast management", {})
    assert len(cites) >= 1
    assert isinstance(cites[0]["page_number"], int) and cites[0]["page_number"] >= 1
    assert cites[0]["source_url"].endswith(".pdf")
    assert len(cites[0]["excerpt"]) >= 40


def test_sqlite_restart_persistence(tmp_path):
    from backend.database import get_user_by_id, save_chat_log, get_connection
    db = tmp_path / "restart.db"
    init_db(db)
    u = create_user_with_farm("Sita", "9333333333", hash_password("pass1234"), "hi", {"name": "East Plot", "district": "Patna", "state": "Bihar"}, db_path=db)
    save_chat_log("rice blast", "Extractive passage", "extractive-pdf-rag", user_id=u["id"], db_path=db)
    # Simulate process restart: re-run init_db and query from fresh connection
    init_db(db)
    u_after = get_user_by_id(u["id"], db_path=db)
    assert u_after is not None and u_after["farms"][0]["district"] == "Patna"
    conn = get_connection(db)
    chats = conn.execute("SELECT * FROM chat_logs WHERE user_id = ?", (u["id"],)).fetchall()
    conn.close()
    assert len(chats) == 1


def test_community_posts_and_health_logs_sqlite_persistence(tmp_path):
    from backend.database import add_community_comment, add_health_log, create_community_post, like_community_post, list_community_posts, list_health_logs
    db = tmp_path / "comm.db"
    init_db(db)
    assert list_community_posts(db_path=db) == []  # No pre-provided demo posts
    post = create_community_post("Anil", "Karnal", "Wheat", "Irrigation completed", db_path=db)
    assert like_community_post(post["id"], db_path=db) == 1
    assert add_community_comment(post["id"], "Sunita", "Good timing", db_path=db) is True
    posts = list_community_posts(db_path=db)
    assert len(posts) == 1 and posts[0]["comments"][0]["a"] == "Sunita"

    u = create_user_with_farm("Anil", "9444444444", hash_password("pass1234"), "en", {"name": "Plot 1", "district": "Karnal"}, db_path=db)
    add_health_log(u["id"], "120/80", "98", "2026-12-26", "PHC checkup", db_path=db)
    assert len(list_health_logs(u["id"], db_path=db)) == 1
    assert list_health_logs(99999, db_path=db) == []  # User isolation


def test_hindi_bilingual_retrieval_and_unmapped_refusal(monkeypatch):
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: None)
    from backend.advisory_engine import ask_rag_agronomist, tokenize_bilingual_query
    tokens, unmapped, bad_crop = tokenize_bilingual_query("धान पत्ती ब्लास्ट प्रबंधन")
    assert bad_crop is False
    assert {"rice", "leaf", "blast", "management"}.issubset(set(tokens))
    res = ask_rag_agronomist("धान पत्ती ब्लास्ट प्रबंधन", {}, language="hi")
    assert res["available"] is True
    assert res["evidence_only"] is True
    assert all(c["supported_crop"] == "rice" and isinstance(c["page_number"], int) for c in res["citations"])
    # Verified Hindi translation disabled -> explicit limitation & verbatim English passages preserved
    assert "Verified Hindi translation is not available" in res["answer"]
    assert res["model"] == "extractive-pdf-rag"


def test_wrong_crop_and_unmapped_hindi_rejected(monkeypatch):
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: None)
    monkeypatch.setattr("backend.live_data.fetch_live_web_reference", lambda q: None)
    from backend.advisory_engine import ask_rag_agronomist, retrieve_verified_context
    # Unsupported crop in English and Hindi must return zero citations (never leak Rice IPM)
    assert retrieve_verified_context("tomato early blight management", {}) == []
    assert retrieve_verified_context("टमाटर रोग नियंत्रण", {}) == []
    res = ask_rag_agronomist("टमाटर रोग प्रबंधन", {}, language="hi")
    assert res["available"] is False
    # Supported crop isolation: wheat rust must only return wheat citations
    wheat_cites = retrieve_verified_context("wheat stripe rust", {})
    assert len(wheat_cites) >= 1
    assert all(c["supported_crop"] == "wheat" for c in wheat_cites)


def test_document_metadata_validation_rejects_incomplete_chunks(tmp_path):
    from backend.advisory_engine import load_doc_chunks
    f = tmp_path / "chunks.json"
    f.write_text(json.dumps([
        {"doc_id": "d1", "doc_title": "Valid", "page_number": 2, "publication_date": "2014", "effective_year": "unknown", "supported_crop": "rice", "geographical_coverage": "India", "source_url": "https://ppqs.gov.in/sites/default/files/rice.pdf", "text": "x" * 60},
        {"doc_id": "d2", "doc_title": "Missing Date", "page_number": 2, "publication_date": "", "effective_year": "unknown", "supported_crop": "rice", "geographical_coverage": "India", "source_url": "https://ppqs.gov.in/sites/default/files/rice.pdf", "text": "x" * 60},
        {"doc_id": "d3", "doc_title": "Missing Crop", "page_number": 2, "publication_date": "2014", "effective_year": "unknown", "supported_crop": "", "geographical_coverage": "India", "source_url": "https://ppqs.gov.in/sites/default/files/rice.pdf", "text": "x" * 60},
    ]), encoding="utf-8")
    loaded = load_doc_chunks(chunks_path=f)
    assert len(loaded) == 1 and loaded[0]["doc_id"] == "d1"


def test_scheme_freshness_rejects_stale_verification_timestamp(tmp_path):
    from backend.advisory_engine import load_schemes
    f = tmp_path / "stale.json"
    f.write_text(json.dumps([
        {
            "id": "pm_kisan",
            "name": "PM-KISAN",
            "effective_from": "2019-02-24",
            "effective_until": "2029-03-31",
            "last_verified_at": "2025-01-01T00:00:00+00:00",
            "verified_fresh": True,
            "portal": "https://pmkisan.gov.in/Documents/RevisedPMKISANOperationalGuidelines.pdf",
        }
    ]), encoding="utf-8")
    assert load_schemes(schemes_path=f, max_age_days=90) == []


def test_scheme_query_never_leaks_ipm_foreword(monkeypatch):
    from backend.advisory_engine import ask_rag_agronomist, retrieve_verified_context
    assert retrieve_verified_context("government scheme for farmers?", {}) == []
    monkeypatch.setattr("backend.live_data.fetch_live_web_reference", lambda q: {
        "title": "Pradhan Mantri Kisan Samman Nidhi",
        "summary": "Income support scheme for farmer families in India.",
        "source_name": "Wikipedia: Pradhan Mantri Kisan Samman Nidhi",
        "source_url": "https://en.wikipedia.org/wiki/Pradhan_Mantri_Kisan_Samman_Nidhi",
        "retrieved_at": "2026-12-26T12:00:00+00:00",
    })
    res = ask_rag_agronomist("government scheme for farmers?", {}, language="en")
    assert res["available"] is True
    assert res["model"] in {"live-web-reference", "gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite"}
    assert "wheat.pdf" not in res["answer"]
    assert "wheat.pdf" not in res["answer"]


def test_greeting_returns_helpful_welcome():
    from backend.advisory_engine import ask_rag_agronomist
    res = ask_rag_agronomist("hi", {"loc": "Guntur"}, language="en")
    assert res["available"] is True
    assert res["model"] == "greeting-assistant"
    assert "Guntur" in res["answer"]


def test_live_voice_history_passed_to_gemini_and_chemical_guard_preserved(monkeypatch):
    from backend.advisory_engine import ask_rag_agronomist
    captured = {}

    def fake_gemini(prompt, timeout=12):
        captured["prompt"] = prompt
        return ("Yes, wheat grows well in cool rabi months in Punjab.", "gemini-3.5-flash-lite")

    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: "test-key")
    monkeypatch.setattr("backend.advisory_engine._call_gemini", fake_gemini)
    monkeypatch.setattr("backend.live_data.fetch_live_web_reference", lambda q: {
        "title": "Economy of India",
        "summary": "The economy of India...",
        "source_name": "Wikipedia: Economy of India",
        "source_url": "https://en.wikipedia.org/wiki/Economy_of_India",
        "retrieved_at": "2026-12-26T12:00:00+00:00",
    })

    history = [
        {"role": "user", "text": "Which season suits wheat in Punjab?"},
        {"role": "bot", "text": "Rabi season from November to April."},
    ]
    res = ask_rag_agronomist("tell me more", {"loc": "Ludhiana"}, language="en", history=history, voice_mode=True)
    assert res["available"] is True
    assert "LIVE 1-on-1 voice call" in captured["prompt"]
    assert "Which season suits wheat in Punjab?" in captured["prompt"]
    assert res["citations"] == []

    # Chemical spray dosage safety guard must still refuse unverified dosage queries
    chem_res = ask_rag_agronomist("what pesticide spray dosage for tomato", {}, history=history, voice_mode=True)
    assert chem_res["available"] is False
    assert chem_res["model"] == "chemical-safety-guard"


def test_multilingual_chat_and_voice_greetings_weather_and_rag(monkeypatch):
    from backend.advisory_engine import ask_rag_agronomist, retrieve_verified_context
    # Localized greetings
    hi_greet = ask_rag_agronomist("नमस्ते", {"loc": "Lucknow"}, language="hi")
    assert hi_greet["model"] == "greeting-assistant" and "Lucknow" in hi_greet["answer"]
    ta_greet = ask_rag_agronomist("வணக்கம்", {"loc": "Thanjavur"}, language="ta")
    assert ta_greet["model"] == "greeting-assistant" and "Thanjavur" in ta_greet["answer"]

    # Regional script crop RAG mapping (Telugu & Tamil rice disease queries)
    te_cites = retrieve_verified_context("వరి ఆకు మచ్చ నివారణ", {})
    assert len(te_cites) >= 1 and te_cites[0]["supported_crop"] == "rice"
    ta_cites = retrieve_verified_context("நெல் குலை நோய் மேலாண்மை", {})
    assert len(ta_cites) >= 1 and ta_cites[0]["supported_crop"] == "rice"

    # Gemini receives explicit native language instruction for multilingual replies
    captured = {}
    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: "test-key")
    monkeypatch.setattr("backend.advisory_engine._call_gemini", lambda p, timeout=12: (captured.setdefault("prompts", []).append(p) or ("தமிழில் பதில்", "gemini-3.5-flash-lite")))
    monkeypatch.setattr("backend.live_data.fetch_live_weather", lambda loc, state="": {
        "available": True, "loc": loc, "state": "Tamil Nadu", "t": 31, "c": "Clear", "h": 65, "w": 12, "r": 10, "retrieved_at": "2026-12-26T12:00:00+00:00"
    })

    w_res = ask_rag_agronomist("இன்றைய வானிலை", {"loc": "Thanjavur"}, language="ta", voice_mode=True)
    assert w_res["model"] == "live-open-meteo"
    assert "Tamil (தமிழ் script)" in captured["prompts"][0]
    assert "31°C" in captured["prompts"][0]

    # Punjabi Gurmukhi greeting + missing-location weather guard + query city extraction
    pa_greet = ask_rag_agronomist("ਸਤ ਸ੍ਰੀ ਅਕਾਲ", {"loc": "Ludhiana"}, language="pa")
    assert pa_greet["model"] == "greeting-assistant" and "Ludhiana" in pa_greet["answer"]

    no_loc_weather = ask_rag_agronomist("weather today", {}, language="en")
    assert no_loc_weather["model"] == "live-weather-guard" and no_loc_weather["available"] is False

    city_weather = ask_rag_agronomist("weather in Pune", {}, language="en")
    assert city_weather["model"] == "live-open-meteo" and city_weather["available"] is True


def test_transcribe_audio_with_gemini_handles_silence_and_speech(monkeypatch):
    import base64
    from backend.advisory_engine import transcribe_audio_with_gemini
    sample_b64 = base64.b64encode(b"\x00" * 200).decode()

    class FakeResp:
        def __init__(self, txt):
            self.txt = txt
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"candidates": [{"content": {"parts": [{"text": self.txt}]}}]}).encode()

    monkeypatch.setattr("backend.advisory_engine._load_gemini_key", lambda: "test-key")
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=16: FakeResp("[SILENCE]"))
    assert transcribe_audio_with_gemini(sample_b64, "audio/webm;codecs=opus", "en") == ""

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=16: FakeResp("what is wheat msp"))
    assert transcribe_audio_with_gemini(sample_b64, "audio/webm", "hi") == "what is wheat msp"

    assert transcribe_audio_with_gemini("not-valid-base64!!!", "audio/webm", "en") is None
