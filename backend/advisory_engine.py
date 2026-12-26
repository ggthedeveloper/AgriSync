from __future__ import annotations

import base64
import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

try:
    from backend.config import DATA_DIR, UNAVAILABLE_MSG
except ImportError:
    from config import DATA_DIR, UNAVAILABLE_MSG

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
SCHEME_QUERY_TOKENS = {"scheme", "schemes", "yojana", "pm-kisan", "pmkisan", "pmfby", "kcc", "subsidy", "benefit", "benefits", "योजना", "सब्सिडी"}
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


def tokenize_bilingual_query(question: str, glossary: Optional[Dict[str, str]] = None) -> Tuple[List[str], List[str], bool]:
    raw_tokens = re.findall(r"[0-9a-zA-Z\u0900-\u097F\-]+", (question or "").lower())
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
        if any("\u0900" <= ch <= "\u097F" for ch in tok):
            if tok in gloss:
                en = gloss[tok]
                if en in UNSUPPORTED_CROPS:
                    has_unsupported_crop = True
                else:
                    mapped.append(en)
            else:
                unmapped_hi.append(tok)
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


def _clean_pdf_passage(txt: str) -> str:
    cleaned = re.sub(r"INTEGRATED PEST MANAGEMENT PACKAGE FOR (RICE|COTTON|WHEAT)", "", txt, flags=re.IGNORECASE)
    cleaned = re.sub(r"AESA based IPM[^A-Za-z0-9]{0,6}(Wheat|Rice|Cotton)?", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .:-")
    return cleaned[:260] + ("..." if len(cleaned) > 260 else "")


def ask_rag_agronomist(
    question: str,
    farm: Dict[str, Any],
    language: str = "en",
) -> Dict[str, Any]:
    q_trim = (question or "").strip()
    raw_low = set(re.findall(r"[0-9a-zA-Z\u0900-\u097F\-]+", q_trim.lower()))

    # 1. Friendly greeting handler
    greetings = {"hi", "hello", "hey", "namaste", "नमस्ते", "hlo"}
    if raw_low and raw_low.issubset(greetings):
        loc_note = f" for {farm.get('loc')}" if farm.get("loc") else ""
        return {
            "available": True,
            "evidence_only": False,
            "model": "greeting-assistant",
            "citations": [],
            "answer": (
                f"Namaste! I'm your AgriSync Assistant. You can ask me about:\n"
                f"• Live weather{loc_note} (e.g. 'weather today')\n"
                f"• Crop pests & diseases for Rice, Cotton, or Wheat (from DPPQS guides)\n"
                f"• Farmer schemes like PM-KISAN, PMFBY, or KCC"
            ),
            "retrieved_at": _now_iso(),
        }

    # 2. Live weather routing (real Open-Meteo data)
    weather_tokens = {"weather", "rain", "temperature", "humidity", "wind", "climate", "मौसम", "बारिश"}
    if raw_low & weather_tokens:
        try:
            from backend.live_data import fetch_live_weather
        except ImportError:
            from live_data import fetch_live_weather
        loc = str((farm or {}).get("loc") or (farm or {}).get("district") or "").strip()
        if not loc:
            return {
                "available": False,
                "model": "weather-assistant",
                "citations": [],
                "answer": "Please set your farm district in your profile to check live local weather.",
                "retrieved_at": _now_iso(),
            }
        w = fetch_live_weather(loc, state=str((farm or {}).get("state") or ""))
        if w.get("available"):
            rain_tip = "Consider delaying spraying if rain is likely." if w.get("r", 0) > 40 else "Good dry conditions for routine field work."
            return {
                "available": True,
                "model": "live-open-meteo",
                "citations": [{
                    "source_name": "Open-Meteo Forecast (Check IMD for alerts)",
                    "page_number": 1,
                    "source_url": "https://mausam.imd.gov.in/",
                }],
                "answer": (
                    f"Live Weather in {w['loc']}, {w['state']}: {w['t']}°C ({w['c']}).\n"
                    f"Humidity: {w['h']}% · Wind: {w['w']} km/h · Rain chance: {w['r']}%.\n"
                    f"{rain_tip}"
                ),
                "retrieved_at": w["retrieved_at"],
            }

    # 3. Scheme / public agricultural reference via live Wikimedia lookup (never leak wheat.pdf Foreword!)
    is_scheme_q = bool(raw_low & SCHEME_QUERY_TOKENS)
    if is_scheme_q:
        try:
            from backend.live_data import fetch_live_web_reference
        except ImportError:
            from live_data import fetch_live_web_reference
        web_ref = fetch_live_web_reference(q_trim)
        if web_ref:
            return {
                "available": True,
                "evidence_only": True,
                "model": "live-web-reference",
                "citations": [{
                    "source_name": web_ref["source_name"],
                    "page_number": 1,
                    "source_url": web_ref["source_url"],
                }],
                "answer": (
                    f"{web_ref['summary']}\n\n"
                    f"Official verification: Always confirm current eligibility and guidelines at https://pmkisan.gov.in/ , https://pmfby.gov.in/ , or https://www.myscheme.gov.in/."
                ),
                "retrieved_at": web_ref["retrieved_at"],
            }
        return {
            "available": False,
            "evidence_only": True,
            "model": "scheme-freshness-guard",
            "citations": [],
            "answer": (
                "Official farmer scheme PDFs could not be reached directly right now. "
                "Check latest guidelines on https://pmkisan.gov.in/ , https://pmfby.gov.in/ , or call Kisan Call Centre (1800-180-1551)."
            ),
            "retrieved_at": _now_iso(),
        }

    # 4. Local DPPQS PDF RAG (Rice, Cotton, Wheat)
    citations = retrieve_verified_context(q_trim, farm)
    if not citations:
        # Try live web reference only for agricultural/supported topics; refuse non-agri queries
        if any(k in q_trim.lower() for k in ("irrigation", "drip", "soil", "compost", "mulch", "vermicompost", "sprayer")):
            try:
                from backend.live_data import fetch_live_web_reference
            except ImportError:
                from live_data import fetch_live_web_reference
            web_ref = fetch_live_web_reference(q_trim)
            if web_ref:
                return {
                    "available": True,
                    "evidence_only": True,
                    "model": "live-web-reference",
                    "citations": [{
                        "source_name": web_ref["source_name"],
                        "page_number": 1,
                        "source_url": web_ref["source_url"],
                    }],
                    "answer": f"{web_ref['summary']}\n\nNote: Consult your district KVK for local crop dosage & timing.",
                    "retrieved_at": web_ref["retrieved_at"],
                }

        return {
            "available": False,
            "evidence_only": True,
            "supported_crops": sorted(SUPPORTED_CROPS),
            "model": "rag-evidence-guard",
            "citations": [],
            "answer": (
                "I couldn't find verified guidance for that question. I can help with live weather, farmer schemes (PM-KISAN, PMFBY), or Rice/Cotton/Wheat pest management — or call Kisan Call Centre at 1800-180-1551."
            ),
            "retrieved_at": _now_iso(),
        }

    # Clean, user-friendly extractive summary from top retrieved PDF pages
    bullets = "\n".join(f"• (Page {c['page_number']}) {_clean_pdf_passage(c['excerpt'])}" for c in citations[:2])
    limitation = (
        "Note: Verified Hindi translation is not available yet — showing the verified English DPPQS guide text below:\n\n"
        if language and language != "en" else ""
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
