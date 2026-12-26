from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

try:
    from backend.config import DATA_DIR, GEMINI_MODELS, UNAVAILABLE_MSG
except ImportError:
    from config import DATA_DIR, GEMINI_MODELS, UNAVAILABLE_MSG

MAX_SCHEME_VERIFICATION_AGE_DAYS = 90
SUPPORTED_CROPS = {"rice", "cotton", "wheat"}
UNSUPPORTED_CROPS = {
    "tomato", "potato", "onion", "mango", "banana", "apple", "sugarcane", "maize",
    "chilli", "soybean", "groundnut", "mustard", "bajra", "jowar", "turmeric", "ginger",
    "tea", "coffee", "cardamom", "coconut", "brinjal", "okra", "paddy-unsupported-test",
    "टमाटर", "आलू", "प्याज", "आम", "केला", "सेब", "गन्ना", "मक्का", "मिर्च", "सोयाबीन", "मूंगफली", "सरसों", "बाजरा",
}
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "what", "when", "where", "which",
    "how", "can", "should", "from", "about", "into", "your", "have", "best", "crop",
    "farm", "farming", "india", "indian", "please", "tell", "give", "need", "help",
    "government", "farmers", "farmer", "ministry", "department", "program", "programme",
    "क्या", "कैसे", "कब", "में", "के", "की", "का", "को", "से", "है", "हैं", "और", "बताएं", "दें",
}
SCHEME_QUERY_TOKENS = {
    "scheme", "schemes", "yojana", "pm-kisan", "pmkisan", "pmfby", "kcc", "subsidy", "benefit", "benefits",
    "योजना", "सब्सिडी", "పథకం", "திட்டம்", "ಯೋಜನೆ", "প্রকল্প", "યોજના", "ਸਕੀਮ", "പദ്ധതി",
}
GENERIC_NON_EVIDENCE_TOKENS = {"water", "soil", "rain", "weather", "price", "loan", "subsidy", "market"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_specific_doc_url(url: str) -> bool:
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    rest = url[len("https://"):]
    return "/" in rest and len(rest.split("/", 1)[1].strip("/")) > 0


def _has_valid_provenance(rec: Dict[str, Any]) -> bool:
    required = ("source_url", "publication_ref", "year", "geographical_coverage", "state", "district", "season", "crop")
    for k in required:
        if not str(rec.get(k) or "").strip():
            return False
    return str(rec.get("source_url", "")).startswith("https://")


def load_verified_advisory_records() -> List[Dict[str, Any]]:
    p = DATA_DIR / "verified_crop_advisory.json"
    if not p.is_file():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [r for r in raw if isinstance(r, dict) and _has_valid_provenance(r)]


def load_diseases() -> List[Dict[str, Any]]:
    p = DATA_DIR / "india_crop_diseases.json"
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return [
        d for d in items
        if isinstance(d, dict)
        and _is_specific_doc_url(str(d.get("source_url", "")))
        and str(d.get("publication_date") or "").strip()
        and str(d.get("effective_year") or "").strip()
        and str(d.get("geographical_coverage") or "").strip()
    ]


def load_hindi_glossary(glossary_path: Optional[Path] = None) -> Dict[str, str]:
    p = glossary_path or (DATA_DIR / "agri_glossary_hi_en.json")
    if not p.is_file():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {str(k).strip().lower(): str(v).strip().lower() for k, v in raw.items() if str(k).strip() and str(v).strip()}


def _has_valid_chunk_metadata(c: Dict[str, Any]) -> bool:
    if not isinstance(c, dict):
        return False
    required = ("doc_id", "doc_title", "publication_date", "effective_year", "supported_crop", "geographical_coverage", "source_url", "text")
    for k in required:
        if not str(c.get(k) or "").strip():
            return False
    if not isinstance(c.get("page_number"), int) or c["page_number"] < 1:
        return False
    if not _is_specific_doc_url(str(c["source_url"])):
        return False
    return len(str(c["text"])) >= 40


def load_doc_chunks(chunks_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = chunks_path or (DATA_DIR / "doc_chunks.json")
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return [c for c in items if _has_valid_chunk_metadata(c)]


def load_schemes(schemes_path: Optional[Path] = None, max_age_days: int = MAX_SCHEME_VERIFICATION_AGE_DAYS) -> List[Dict[str, Any]]:
    p = schemes_path or (DATA_DIR / "india_govt_schemes.json")
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    now_dt = datetime.now(timezone.utc)
    today = now_dt.strftime("%Y-%m-%d")
    fresh = []
    for s in items:
        if not isinstance(s, dict):
            continue
        if s.get("verified_fresh") is not True:
            continue
        eff_from = str(s.get("effective_from") or "").strip()
        eff_until = str(s.get("effective_until") or "").strip()
        if not eff_from or not eff_until:
            continue
        if eff_from > today or eff_until < today:
            continue
        last_ver = str(s.get("last_verified_at") or "").strip()
        try:
            ver_dt = datetime.fromisoformat(last_ver.replace("Z", "+00:00"))
            if ver_dt.tzinfo is None:
                ver_dt = ver_dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        age_days = (now_dt - ver_dt).total_seconds() / 86400.0
        if age_days < 0 or age_days > max_age_days:
            continue
        if _is_specific_doc_url(str(s.get("portal", ""))):
            fresh.append(s)
    return fresh


def get_verified_schemes_response(schemes_path: Optional[Path] = None) -> Dict[str, Any]:
    fresh = load_schemes(schemes_path=schemes_path)
    if not fresh:
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} Scheme guideline documents are unverified or older than {MAX_SCHEME_VERIFICATION_AGE_DAYS} days.",
            "schemes": [],
            "retrieved_at": _now_iso(),
        }
    return {
        "available": True,
        "source": "Verified Government of India Scheme Guidelines",
        "max_verification_age_days": MAX_SCHEME_VERIFICATION_AGE_DAYS,
        "schemes": fresh,
        "retrieved_at": _now_iso(),
    }


def list_verified_regions() -> List[Dict[str, str]]:
    seen = set()
    out: List[Dict[str, str]] = []
    for r in load_verified_advisory_records():
        key = (r["state"], r["district"])
        if key not in seen:
            seen.add(key)
            out.append({
                "state": r["state"],
                "district": r["district"],
                "source_url": r["source_url"],
                "publication_ref": r["publication_ref"],
            })
    return out


def get_verified_crop_advisory(
    district: str,
    state: str = "",
    season: str = "",
    soil: str = "",
    records_override: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    dist_q = (district or "").strip().lower()
    state_q = (state or "").strip().lower()
    season_q = (season or "").strip().lower()

    if not dist_q or not state_q:
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} Both exact district and state are required for location-specific crop advisory.",
            "recommendations": [],
            "retrieved_at": _now_iso(),
        }

    records = [r for r in (records_override if records_override is not None else load_verified_advisory_records()) if _has_valid_provenance(r)]
    matches = [
        r for r in records
        if r["district"].strip().lower() == dist_q and r["state"].strip().lower() == state_q
    ]
    if not matches:
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} No verified provenance-backed crop record exists for {district}, {state}. Consult your district KVK (https://kvk.icar.gov.in/).",
            "recommendations": [],
            "retrieved_at": _now_iso(),
        }

    if season_q:
        matches = [r for r in matches if r["season"].strip().lower() == season_q]
        if not matches:
            return {
                "available": False,
                "message": f"{UNAVAILABLE_MSG} No verified crop record for {district}, {state} in {season} season.",
                "recommendations": [],
                "retrieved_at": _now_iso(),
            }

    soil_mismatch = False
    if soil and not any(str(r.get("soil", "")).strip().lower() == soil.strip().lower() for r in matches):
        soil_mismatch = True

    return {
        "available": True,
        "district": matches[0]["district"],
        "state": matches[0]["state"],
        "soil_mismatch_note": (
            f"Note: Registered soil ('{soil}') differs from the referenced soil ('{matches[0].get('soil', '')}'). Verify with your Soil Health Card."
            if soil_mismatch else ""
        ),
        "recommendations": matches,
        "retrieved_at": _now_iso(),
    }


def get_cacp_msp_reference(msp_path: Optional[Path] = None) -> Dict[str, Any]:
    p = msp_path or (DATA_DIR / "verified_msp.json")
    if not p.is_file():
        return {"available": False, "message": f"{UNAVAILABLE_MSG} Official MSP dataset not found.", "items": [], "retrieved_at": _now_iso()}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not data.get("verified_current") or not data.get("items"):
        return {
            "available": False,
            "verified_current": False,
            "effective_year": data.get("effective_year", "Unverified"),
            "marketing_season": data.get("marketing_season", "N/A"),
            "source_name": data.get("source_name", "CACP / GoI"),
            "source_url": data.get("source_url", "https://desagri.gov.in/"),
            "message": f"{UNAVAILABLE_MSG} Current official GoI MSP rate is not verified for live display.",
            "items": [],
            "retrieved_at": _now_iso(),
        }
    return {
        "available": True,
        "verified_current": True,
        "effective_year": data["effective_year"],
        "marketing_season": data["marketing_season"],
        "source_name": data["source_name"],
        "source_url": data["source_url"],
        "items": data["items"],
        "retrieved_at": _now_iso(),
    }


def analyze_image_quality_and_guidance(image_base64: str) -> Dict[str, Any]:
    raw = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
    img_bytes = base64.b64decode(raw)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    arr = np.asarray(img, dtype=np.float32) / 255.0
    brightness = float(np.mean(arr))
    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    sharpness = float(np.var(np.diff(gray, axis=0)) + np.var(np.diff(gray, axis=1)))

    issues: List[str] = []
    if w < 128 or h < 128:
        issues.append(f"Low resolution ({w}x{h}px). Capture at least 256x256px in daylight.")
    if brightness < 0.15:
        issues.append("Image is too dark; retake in natural daylight without flash glare.")
    elif brightness > 0.90:
        issues.append("Image is overexposed; avoid direct harsh midday reflection.")
    if sharpness < 0.001:
        issues.append("Image appears blurry or uniform; focus closely on affected leaf lesions.")

    return {
        "automated_diagnosis_enabled": False,
        "chemical_dosage_disabled": True,
        "quality_ok": len(issues) == 0,
        "image_metrics": {"width": w, "height": h, "brightness": round(brightness, 3), "sharpness_score": round(sharpness, 5)},
        "quality_issues": issues,
        "limitation_notice": "Automated image-based disease diagnosis and unverified chemical dosages are intentionally disabled. Consult your district KVK or Kisan Call Centre (1800-180-1551).",
        "diseases_reference": load_diseases(),
        "retrieved_at": _now_iso(),
    }


def search_verified_disease_symptoms(crop: str = "", query: str = "") -> Dict[str, Any]:
    items = load_diseases()
    cq = (crop or "").strip().lower()
    sq = (query or "").strip().lower()
    filtered = [
        d for d in items
        if (not cq or cq in d.get("crop", "").lower())
        and (not sq or sq in (d.get("symptoms", "") + " " + d.get("disease", "")).lower())
    ]
    return {
        "available": len(filtered) > 0,
        "chemical_dosage_disabled": True,
        "source": "DPPQS IPM Packages (https://ppqs.gov.in/)",
        "items": filtered,
        "advisory_note": "Chemical dosages are disabled pending CIB&RC label verification; consult KVK before spraying.",
        "retrieved_at": _now_iso(),
    }


INDIC_TOKEN_RE = re.compile(r"[0-9a-zA-Z\u0900-\u0D7F\-]+")

LANGUAGE_LABELS = {
    "en": "English",
    "hi": "Hindi (हिन्दी, Devanagari script)",
    "te": "Telugu (తెలుగు script)",
    "mr": "Marathi (मराठी, Devanagari script)",
    "ta": "Tamil (தமிழ் script)",
    "kn": "Kannada (ಕನ್ನಡ script)",
    "bn": "Bengali (বাংলা script)",
    "gu": "Gujarati (ગુજરાતી script)",
    "pa": "Punjabi (ਪੰਜਾਬੀ, Gurmukhi script)",
    "ml": "Malayalam (മലയാളം script)",
}

REGIONAL_CROP_GLOSSARY = {
    # Marathi (Devanagari not in Hindi glossary or overlapping)
    "भात": "rice", "करपा": "blast", "व्यवस्थापन": "management", "गहू": "wheat", "कापूस": "cotton",
    # Telugu
    "వరి": "rice", "ఆకు": "leaf", "మచ్చ": "blast", "నివారణ": "management", "తెగులు": "disease", "గోధుమ": "wheat", "పత్తి": "cotton",
    # Tamil
    "நெல்": "rice", "குலை": "blast", "நோய்": "disease", "மேலாண்மை": "management", "கோதுமை": "wheat", "பருத்தி": "cotton",
    # Kannada
    "ಭತ್ತದ": "rice", "ಭತ್ತ": "rice", "ಬೆಂಕಿ": "blast", "ರೋಗ": "disease", "ನಿಯಂತ್ರಣ": "control", "ಗೋಧಿ": "wheat", "ಹತ್ತಿ": "cotton",
    # Bengali
    "ধানের": "rice", "ধান": "rice", "ব্লাস্ট": "blast", "রোগ": "disease", "দমন": "control", "গম": "wheat", "তুলা": "cotton",
    # Gujarati
    "ડાંગરનો": "rice", "ડાંગર": "rice", "કરમો": "blast", "નિયંત્રણ": "control", "ઘઉં": "wheat", "કપાસ": "cotton",
    # Punjabi
    "ਕਣਕ": "wheat", "ਪੀਲੀ": "stripe", "ਕੁੰਗੀ": "rust", "ਪ੍ਰਬੰਧਨ": "management", "ਝੋਨਾ": "rice", "ਨਰਮਾ": "cotton",
    # Malayalam
    "നെൽ": "rice", "നെല്ല്": "rice", "ഇലപ്പുള്ളി": "leaf", "നിയന്ത്രണം": "control", "ഗോതമ്പ്": "wheat", "പരുത്തി": "cotton",
}

GREETING_WORDS = {
    "hi", "hello", "hey", "namaste", "namaskar", "hlo",
    "नमस्ते", "नमस्कार", "నమస్కారం", "వணక్కం", "வணக்கம்", "ನಮಸ್ಕಾರ", "নমস্কার", "નમસ્તે", "ਸਤ", "ਸ੍ਰੀ", "ਅਕਾਲ", "നമസ്കാരം",
}

WEATHER_WORDS = {
    "weather", "rain", "temperature", "humidity", "wind", "climate",
    "मौसम", "बारिश", "तापमान", "వాతావరణం", "వర్షం", "हवामान", "पाऊस",
    "வானிலை", "மழை", "ಹವಾಮಾನ", "ಮಳೆ", "আবহাওয়া", "বৃষ্টি",
    "હવામાન", "વરસાદ", "ਮੌਸਮ", "ਮੀਂਹ", "കാലാവസ്ഥ", "മഴ",
}

GREETING_RESPONSES = {
    "hi": "नमस्ते! मैं आपका AgriSync AI सहायक हूँ। आप मुझसे {loc} के लाइव मौसम, धान/गेहूं/कपास के रोग प्रबंधन, सरकारी योजनाओं (पीएम-किसान, पीएमएफबीवाई, केसीसी) या किसी भी सवाल के बारे में पूछ सकते हैं।",
    "te": "నమస్కారం! నేను మీ AgriSync AI సహాయకుడిని. {loc} లైవ్ వాతావరణం, వరి/గోధుమ/పత్తి పంట సమస్యలు, ప్రభుత్వ పథకాలు (పీఎం-కిసాన్, పీఎంఎఫ్‌బీవై) లేదా మరేదైనా అడగండి.",
    "mr": "नमस्कार! मी तुमचा AgriSync AI सहायक आहे. {loc} चे थेट हवामान, भात/गहू/कापूस रोग व्यवस्थापन, सरकारी योजना (पीएम-किसान, पीक विमा) किंवा इतर कोणताही प्रश्न विचारा.",
    "ta": "வணக்கம்! நான் உங்கள் AgriSync AI உதவியாளர். {loc} நேரடி வானிலை, நெல்/கோதுமை/பருத்தி பயிர் மேலாண்மை, அரசு திட்டங்கள் (பிஎம் கிசான்) அல்லது எதுவும் கேளுங்கள்.",
    "kn": "ನಮಸ್ಕಾರ! ನಾನು ನಿಮ್ಮ AgriSync AI ಸಹಾಯಕ. {loc} ಲೈವ್ ಹವಾಮಾನ, ಭತ್ತ/ಗೋಧಿ/ಹತ್ತಿ ಬೆಳೆ ಮಾಹಿತಿ, ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು ಅಥವಾ ಯಾವುದೇ ಪ್ರಶ್ನೆ ಕೇಳಿ.",
    "bn": "নমস্কার! আমি আপনার AgriSync AI সহায়ক। {loc} এর লাইভ আবহাওয়া, ধান/গম/তুলার রোগ দমন, সরকারি প্রকল্প বা যেকোনো প্রশ্ন জিজ্ঞাসা করুন।",
    "gu": "નમસ્તે! હું તમારો AgriSync AI સહાયક છું. {loc} નું લાઇવ હવામાન, ડાંગર/ઘઉં/કપાસની માહિતી, સરકારી યોજનાઓ અથવા કોઈપણ સવાલ પૂછો.",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਮੈਂ ਤੁਹਾਡਾ AgriSync AI ਸਹਾਇਕ ਹਾਂ। {loc} ਦਾ ਤਾਜ਼ਾ ਮੌਸਮ, ਕਣਕ/ਝੋਨਾ/ਨਰਮੇ ਦੀ ਸਲਾਹ, ਸਰਕਾਰੀ ਸਕੀਮਾਂ ਜਾਂ ਕੋਈ ਵੀ ਸਵਾਲ ਪੁੱਛੋ।",
    "ml": "നമസ്കാരം! ഞാൻ നിങ്ങളുടെ AgriSync AI സഹായിയാണ്. {loc} തത്സമയ കാലാവസ്ഥ, നെല്ല്/ഗോതമ്പ്/പരുത്തി കൃഷി വിവരങ്ങൾ, സർക്കാർ പദ്ധതികൾ എന്നിവയെക്കുറിച്ച് ചോദിക്കൂ.",
}


def tokenize_bilingual_query(question: str, glossary: Optional[Dict[str, str]] = None) -> Tuple[List[str], List[str], bool]:
    raw_tokens = INDIC_TOKEN_RE.findall((question or "").lower())
    gloss = glossary if glossary is not None else load_hindi_glossary()
    mapped: List[str] = []
    unmapped_hi: List[str] = []
    has_unsupported_crop = False

    for tok in raw_tokens:
        if tok in STOPWORDS or len(tok) < 2:
            continue
        if tok in UNSUPPORTED_CROPS:
            has_unsupported_crop = True
            continue
        if tok in REGIONAL_CROP_GLOSSARY and not any("\u0900" <= ch <= "\u097F" for ch in tok):
            mapped.append(REGIONAL_CROP_GLOSSARY[tok])
        elif any("\u0900" <= ch <= "\u097F" for ch in tok):
            if tok in gloss:
                en = gloss[tok]
                if en in UNSUPPORTED_CROPS:
                    has_unsupported_crop = True
                else:
                    mapped.append(en)
            elif glossary is None and tok in REGIONAL_CROP_GLOSSARY:
                mapped.append(REGIONAL_CROP_GLOSSARY[tok])
            else:
                unmapped_hi.append(tok)
        elif any("\u0980" <= ch <= "\u0D7F" for ch in tok):
            # Other Indian scripts only map via curated glossary above
            continue
        elif len(tok) >= 4:
            mapped.append(tok)

    return list(dict.fromkeys(mapped)), unmapped_hi, has_unsupported_crop


def _is_boilerplate_chunk(c: Dict[str, Any]) -> bool:
    txt = str(c.get("text") or "").lower()
    pg = int(c.get("page_number") or 0)
    if pg <= 11 and any(k in txt for k in ("foreword", "preface", "contents", "working group", "citation :", "citation satyagopal")):
        return True
    if "acknowledgement" in txt or "table of contents" in txt:
        return True
    return False


def retrieve_verified_context(
    question: str,
    farm: Dict[str, Any],
    chunks_override: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    raw_low = set(re.findall(r"[0-9a-zA-Z\u0900-\u097F\-]+", (question or "").lower()))
    if raw_low & SCHEME_QUERY_TOKENS:
        return []

    tokens, unmapped_hi, has_unsupported_crop = tokenize_bilingual_query(question)
    if has_unsupported_crop or not tokens:
        return []

    non_generic = [t for t in tokens if t not in GENERIC_NON_EVIDENCE_TOKENS]
    if len(non_generic) < 2:
        return []
    if unmapped_hi and len(non_generic) < 2:
        return []

    chunks = chunks_override if chunks_override is not None else load_doc_chunks()
    requested_crops = {t for t in non_generic if t in SUPPORTED_CROPS}

    scored = []
    for c in chunks:
        if not _has_valid_chunk_metadata(c) or _is_boilerplate_chunk(c):
            continue
        if requested_crops and c["supported_crop"].lower() not in requested_crops:
            continue

        # Require explicit supported crop when querying chemical/spray terms; never guess crop
        if not requested_crops and any(tok in {"spray", "pesticide", "pesticides", "fungicide", "insecticide", "dosage"} for tok in non_generic):
            continue
        text_low = c["text"].lower()
        title_low = c["doc_title"].lower()
        matched = [tok for tok in non_generic if tok in text_low or tok in title_low]
        specific_hits = [tok for tok in matched if tok not in SUPPORTED_CROPS]
        if len(matched) >= 2 and len(specific_hits) >= 1:
            score = len(matched) * 10 + sum(text_low.count(tok) for tok in specific_hits)
            scored.append((score, specific_hits or matched, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    citations: List[Dict[str, Any]] = []
    for _score, matched, c in scored[:3]:
        raw_txt = c["text"]
        pos = min((raw_txt.lower().find(tok) for tok in matched if raw_txt.lower().find(tok) >= 0), default=0)
        start = max(0, pos - 60)
        if start > 0:
            sp = raw_txt.find(" ", start)
            if sp != -1 and sp < start + 25:
                start = sp + 1
        excerpt = raw_txt[start:start + 360].strip()
        citations.append({
            "source_name": c["doc_title"],
            "supported_crop": c["supported_crop"],
            "geographical_coverage": c["geographical_coverage"],
            "page_number": c["page_number"],
            "publication_date": c["publication_date"],
            "effective_year": c["effective_year"],
            "source_url": c["source_url"],
            "excerpt": excerpt,
        })
    return citations


def _load_gemini_key() -> Optional[str]:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"].strip()
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "GEMINI_API_KEY":
                return v.strip().strip('"').strip("'")
    return None


def _call_gemini(prompt: str, timeout: int = 12) -> Optional[Tuple[str, str]]:
    key = _load_gemini_key()
    if not key:
        return None
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if text:
                return text, model_name
        except Exception:
            continue
    return None


ALLOWED_AUDIO_MIMES = {"audio/webm", "audio/mp4", "audio/ogg", "audio/wav", "audio/mpeg", "audio/aac", "audio/flac", "audio/x-wav"}


def transcribe_audio_with_gemini(
    audio_base64: str,
    mime_type: str = "audio/webm",
    language: str = "en",
    timeout: int = 16,
) -> Optional[str]:
    key = _load_gemini_key()
    if not key or not isinstance(audio_base64, str) or not audio_base64.strip():
        return None
    raw_b64 = audio_base64.split(",", 1)[1].strip() if "," in audio_base64 else audio_base64.strip()
    try:
        decoded = base64.b64decode(raw_b64, validate=True)
    except Exception:
        return None
    if len(decoded) < 100:
        return ""

    base_mime = str(mime_type or "audio/webm").split(";", 1)[0].strip().lower()
    if base_mime == "audio/x-wav":
        base_mime = "audio/wav"
    if base_mime not in ALLOWED_AUDIO_MIMES:
        base_mime = "audio/webm"

    lang_code = (language or "en").strip().lower()[:5]
    target_lang_name = LANGUAGE_LABELS.get(lang_code, f"language code '{lang_code}'")
    prompt = (
        f"Listen to this audio from a farmer and transcribe ONLY the exact spoken words in {target_lang_name} "
        "(or English if they spoke English). Output plain text only, with no quotes, explanations, or formatting. "
        "If the audio has only silence or background noise with no speech, reply strictly with [SILENCE]."
    )
    body = json.dumps({
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": base_mime, "data": raw_b64}},
            ]
        }]
    }).encode("utf-8")
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if not text:
                continue
            if "[SILENCE]" in text.upper():
                return ""
            return text.strip("\"' \n")
        except Exception:
            continue
    return None


def _clean_pdf_passage(txt: str) -> str:
    cleaned = re.sub(r"INTEGRATED PEST MANAGEMENT PACKAGE FOR (RICE|COTTON|WHEAT)", "", txt, flags=re.IGNORECASE)
    cleaned = re.sub(r"AESA based IPM[^A-Za-z0-9]{0,6}(Wheat|Rice|Cotton)?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .:-")
    return cleaned[:260] + ("..." if len(cleaned) > 260 else "")


def _format_history(history: Optional[List[Dict[str, Any]]]) -> str:
    if not isinstance(history, list):
        return ""
    turns = []
    for item in history[-6:]:
        if not isinstance(item, dict):
            continue
        role_raw = str(item.get("role") or "").strip().lower()
        text = re.sub(r"\s+", " ", str(item.get("text") or "").strip())
        if not text:
            continue
        speaker = "Farmer" if role_raw == "user" else "Assistant"
        turns.append(f"{speaker}: {text[:260]}")
    return ("\nRECENT CONVERSATION:\n" + "\n".join(turns)) if turns else ""


def _is_relevant_web_ref(query: str, web_ref: Optional[Dict[str, Any]]) -> bool:
    if not web_ref:
        return False
    q_tokens = {
        tok for tok in re.findall(r"[0-9a-zA-Z\u0900-\u097F]+", (query or "").lower())
        if len(tok) >= 4 and tok not in {"what", "when", "where", "which", "who", "whom", "whose", "will", "with", "from", "about", "there", "their", "this", "that", "tell", "capital", "india", "indian"}
    }
    title_low = str(web_ref.get("title") or "").lower()
    summary_low = str(web_ref.get("summary") or "").lower()
    agri_scheme_tokens = {
        "scheme", "schemes", "yojana", "kisan", "pmfby", "pm-kisan", "kcc", "msp", "mandi",
        "crop", "crops", "soil", "irrigation", "fertilizer", "farming", "farmer", "farmers",
        "rice", "wheat", "cotton", "harvest", "kharif", "rabi", "zaid", "enam", "icar",
    }
    raw_tokens = set(re.findall(r"[0-9a-zA-Z\u0900-\u097F\-]+", (query or "").lower()))
    if raw_tokens & agri_scheme_tokens:
        return True
    return any(tok in title_low or tok in summary_low[:160] for tok in q_tokens)


def ask_rag_agronomist(
    question: str,
    farm: Dict[str, Any],
    language: str = "en",
    history: Optional[List[Dict[str, Any]]] = None,
    voice_mode: bool = False,
) -> Dict[str, Any]:
    lang_code = (language or "en").strip().lower()[:5]
    target_lang_name = LANGUAGE_LABELS.get(lang_code, f"language code '{lang_code}'")
    q_trim = (question or "").strip()
    raw_low = set(INDIC_TOKEN_RE.findall(q_trim.lower()))
    history_ctx = _format_history(history)
    voice_style = (
        "This is a LIVE 1-on-1 voice call. Reply in 2-3 short, natural spoken sentences in plain text with NO markdown, asterisks, bullet symbols, or URLs. "
        if voice_mode else ""
    )

    # 1. Friendly greeting handler across supported Indian languages
    if raw_low and raw_low.issubset(GREETING_WORDS):
        loc_val = str((farm or {}).get("loc") or "").strip()
        if lang_code in GREETING_RESPONSES:
            answer = GREETING_RESPONSES[lang_code].format(loc=loc_val or "आपके क्षेत्र")
        else:
            loc_note = f" for {loc_val}" if loc_val else ""
            answer = (
                f"Namaste! I'm your AgriSync AI Assistant. How can I help{loc_note} today? You can ask about weather, crops, pests, schemes, or anything else."
                if voice_mode else
                f"Namaste! I'm your AgriSync AI Assistant. Ask me anything about:\n"
                f"• Live weather{loc_note} (e.g. 'weather today')\n"
                f"• Crop pests & diseases (DPPQS Rice, Cotton, Wheat guides)\n"
                f"• Indian farmer schemes (PM-KISAN, PMFBY, KCC) or general questions"
            )
        return {
            "available": True,
            "evidence_only": False,
            "model": "greeting-assistant",
            "citations": [],
            "answer": answer,
            "retrieved_at": _now_iso(),
        }

    # 2. Live weather routing (real Open-Meteo data across Indian languages)
    if raw_low & WEATHER_WORDS:
        try:
            from backend.live_data import fetch_live_weather
        except ImportError:
            from live_data import fetch_live_weather
        city_m = re.search(r"\b(?:in|at|for|of)\s+([A-Za-z][A-Za-z ]{2,28})$", q_trim.rstrip("?!."))
        query_city = city_m.group(1).strip() if city_m else ""
        loc = query_city or str((farm or {}).get("loc") or (farm or {}).get("district") or "").strip()
        if loc:
            w = fetch_live_weather(loc, state="" if query_city else str((farm or {}).get("state") or ""))
            if w.get("available"):
                rain_tip = "Consider delaying spraying if rain is likely." if w.get("r", 0) > 40 else "Good dry conditions for routine field work."
                weather_en = (
                    f"Live Weather in {w['loc']}, {w['state']}: {w['t']}°C ({w['c']}).\n"
                    f"Humidity: {w['h']}% · Wind: {w['w']} km/h · Rain chance: {w['r']}%.\n"
                    f"{rain_tip}"
                )
                weather_answer = weather_en
                if lang_code != "en" and _load_gemini_key():
                    w_prompt = (
                        f"Translate and present ONLY these exact verified live weather measurements naturally in {target_lang_name}. "
                        f"{voice_style}Use only the target script cleanly. Do NOT alter any number, city name, or forecast condition.\n\n"
                        f"WEATHER FACTS:\n{weather_en}\n\nUSER QUESTION: {q_trim}"
                    )
                    gem_w = _call_gemini(w_prompt)
                    if gem_w:
                        weather_answer = gem_w[0]
                return {
                    "available": True,
                    "model": "live-open-meteo",
                    "citations": [{
                        "source_name": "Open-Meteo Forecast (Check IMD for alerts)",
                        "page_number": 1,
                        "source_url": "https://mausam.imd.gov.in/",
                    }],
                    "answer": weather_answer,
                    "retrieved_at": w["retrieved_at"],
                }
        return {
            "available": False,
            "evidence_only": True,
            "model": "live-weather-guard",
            "citations": [],
            "answer": "Please select your district in your farm profile (or ask e.g. 'weather in Pune') so I can fetch verified live weather.",
            "retrieved_at": _now_iso(),
        }

    history_note = "Do NOT repeat greetings if RECENT CONVERSATION already exists. " if history_ctx else ""
    script_note = f"Write strictly in {target_lang_name} using clean script without mixing scripts. " if lang_code != "en" else ""

    # 3. Check local DPPQS PDF RAG first
    citations = retrieve_verified_context(q_trim, farm)
    if citations:
        bullets = "\n".join(f"• (Page {c['page_number']}) {_clean_pdf_passage(c['excerpt'])}" for c in citations[:2])
        if _load_gemini_key():
            prompt = (
                f"You are AgriSync's friendly agricultural assistant. Respond naturally and clearly in {target_lang_name}. "
                f"{script_note}{history_note}{voice_style}"
                "Summarize ONLY the verified DPPQS official passages below clearly for a farmer. Do NOT invent chemical dosages not in the passages.\n\n"
                f"PASSAGES:\n{json.dumps(citations[:2], indent=2)}{history_ctx}\n\nQUESTION: {q_trim}"
            )
            gem = _call_gemini(prompt)
            if gem:
                return {
                    "available": True,
                    "evidence_only": True,
                    "supported_crops": sorted(SUPPORTED_CROPS),
                    "model": f"{gem[1]} (PDF-RAG)",
                    "citations": citations[:2],
                    "answer": gem[0],
                    "retrieved_at": _now_iso(),
                }
        limitation = (
            "Note: Verified Hindi translation is not available yet — showing the verified English DPPQS guide text below:\n\n"
            if lang_code and lang_code != "en" else ""
        )
        return {
            "available": True,
            "evidence_only": True,
            "supported_crops": sorted(SUPPORTED_CROPS),
            "language_limitation": limitation.strip() if limitation else "",
            "model": "extractive-pdf-rag",
            "citations": citations[:2],
            "answer": f"{limitation}From {citations[0]['source_name']} ({citations[0]['publication_date']}):\n{bullets}",
            "retrieved_at": _now_iso(),
        }

    # 4. Chemical/pesticide dosage safety guard when no verified PDF citation exists
    chemical_tokens = {"dosage", "ml/l", "g/l", "pesticide", "insecticide", "fungicide", "herbicide", "spray"}
    if raw_low & chemical_tokens:
        return {
            "available": False,
            "evidence_only": True,
            "model": "chemical-safety-guard",
            "citations": [],
            "answer": (
                "For crop safety, I cannot suggest unverified chemical pesticide dosages without an official DPPQS/CIB&RC label match for your crop. "
                "Please consult your nearest Krishi Vigyan Kendra (https://kvk.icar.gov.in/) or call Kisan Call Centre at 1800-180-1551."
            ),
            "retrieved_at": _now_iso(),
        }

    # 5. Live Wikimedia reference lookup + Gemini clean response in the user's chosen language
    web_cites: List[Dict[str, Any]] = []
    web_ctx = ""
    try:
        from backend.live_data import fetch_live_web_reference
    except ImportError:
        from live_data import fetch_live_web_reference
    web_ref = fetch_live_web_reference(q_trim)
    if not _is_relevant_web_ref(q_trim, web_ref):
        web_ref = None
    if web_ref:
        web_cites.append({
            "source_name": web_ref["source_name"],
            "page_number": 1,
            "source_url": web_ref["source_url"],
        })
        web_ctx = f"\nVERIFIED WEB SUMMARY ({web_ref['source_url']}):\n{web_ref['summary']}"

    prompt = (
        f"You are AgriSync, a helpful, concise Indian assistant. Respond naturally and clearly in {target_lang_name} in 2-4 simple sentences. "
        f"{script_note}{history_note}{voice_style}"
        "Do NOT invent unverified chemical pesticide dosages. For Indian government schemes, note to verify current rules at official govt portals."
        f"{web_ctx}{history_ctx}\n\nUSER QUESTION: {q_trim}"
    )
    gem = _call_gemini(prompt)
    if gem:
        return {
            "available": True,
            "evidence_only": False,
            "model": gem[1],
            "citations": web_cites,
            "answer": gem[0],
            "retrieved_at": _now_iso(),
        }

    if web_ref:
        return {
            "available": True,
            "evidence_only": True,
            "model": "live-web-reference",
            "citations": web_cites,
            "answer": web_ref["summary"],
            "retrieved_at": web_ref["retrieved_at"],
        }

    return {
        "available": False,
        "evidence_only": True,
        "model": "rag-evidence-guard",
        "citations": [],
        "answer": "Could not reach AI service right now. Try again shortly or call Kisan Call Centre at 1800-180-1551.",
        "retrieved_at": _now_iso(),
    }
