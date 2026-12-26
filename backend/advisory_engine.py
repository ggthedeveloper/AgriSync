from __future__ import annotations

import base64
import io
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image

try:
    from backend.config import DATA_DIR, GEMINI_MODELS, UNAVAILABLE_MSG
except ImportError:
    from config import DATA_DIR, GEMINI_MODELS, UNAVAILABLE_MSG

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "what", "when", "where", "which",
    "how", "can", "should", "from", "about", "into", "your", "have", "best", "crop",
    "farm", "farming", "india", "indian", "please", "tell", "give", "need",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _has_valid_provenance(rec: Dict[str, Any]) -> bool:
    required = ("source_url", "publication_ref", "year", "geographical_coverage", "state", "district", "season", "crop")
    for k in required:
        val = str(rec.get(k) or "").strip()
        if not val:
            return False
    return str(rec.get("source_url", "")).startswith("https://")


def load_verified_advisory_records() -> List[Dict[str, Any]]:
    p = DATA_DIR / "verified_crop_advisory.json"
    if not p.is_file():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [r for r in raw if isinstance(r, dict) and _has_valid_provenance(r)]


def _is_specific_doc_url(url: str) -> bool:
    if not isinstance(url, str) or not url.startswith("https://"):
        return False
    rest = url[len("https://"):]
    return "/" in rest and len(rest.split("/", 1)[1].strip("/")) > 0


def load_diseases() -> List[Dict[str, Any]]:
    p = DATA_DIR / "india_crop_diseases.json"
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return [
        d for d in items
        if isinstance(d, dict)
        and _is_specific_doc_url(str(d.get("source_url", "")))
        and d.get("publication_date") and d.get("effective_year") and d.get("geographical_coverage")
    ]


def load_schemes(schemes_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = schemes_path or (DATA_DIR / "india_govt_schemes.json")
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    fresh = []
    for s in items:
        if not isinstance(s, dict):
            continue
        if not s.get("verified_fresh"):
            continue
        eff_until = str(s.get("effective_until") or "")
        if eff_until and eff_until < today:
            continue
        if _is_specific_doc_url(str(s.get("portal", ""))) and s.get("last_verified_at"):
            fresh.append(s)
    return fresh


def get_verified_schemes_response(schemes_path: Optional[Path] = None) -> Dict[str, Any]:
    fresh = load_schemes(schemes_path=schemes_path)
    if not fresh:
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} Scheme guideline documents could not be freshly verified against live official portals.",
            "schemes": [],
            "retrieved_at": _now_iso(),
        }
    return {
        "available": True,
        "source": "Verified Government of India Scheme Guidelines",
        "schemes": fresh,
        "retrieved_at": _now_iso(),
    }


def load_doc_chunks(chunks_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = chunks_path or (DATA_DIR / "doc_chunks.json")
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return [
        c for c in items
        if isinstance(c, dict)
        and isinstance(c.get("page_number"), int)
        and _is_specific_doc_url(str(c.get("source_url", "")))
        and len(str(c.get("text", ""))) >= 40
    ]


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


def retrieve_verified_context(
    question: str,
    farm: Dict[str, Any],
    chunks_override: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    tokens = {
        t for t in re.findall(r"[a-z0-9\-]+", (question or "").lower())
        if len(t) >= 4 and t not in STOPWORDS
    }
    if not tokens:
        return []

    chunks = chunks_override if chunks_override is not None else load_doc_chunks()
    scored = []
    for c in chunks:
        text_low = c["text"].lower()
        title_low = c["doc_title"].lower()
        matched = [tok for tok in tokens if tok in text_low or tok in title_low]
        if len(matched) >= 2:
            # Prefer passages with higher distinct token overlap and density
            score = len(matched) * 10 + sum(text_low.count(tok) for tok in matched)
            scored.append((score, matched, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    citations: List[Dict[str, Any]] = []
    for _score, matched, c in scored[:3]:
        raw_txt = c["text"]
        pos = min((raw_txt.lower().find(tok) for tok in matched if raw_txt.lower().find(tok) >= 0), default=0)
        start = max(0, pos - 80)
        excerpt = raw_txt[start:start + 360].strip()
        citations.append({
            "source_name": c["doc_title"],
            "page_number": c["page_number"],
            "publication_date": c["publication_date"],
            "effective_year": c["effective_year"],
            "source_url": c["source_url"],
            "excerpt": excerpt,
        })
    return citations


def ask_rag_agronomist(
    question: str,
    farm: Dict[str, Any],
    language: str = "en",
) -> Dict[str, Any]:
    citations = retrieve_verified_context(question, farm)
    if not citations:
        return {
            "available": False,
            "model": "rag-evidence-guard",
            "citations": [],
            "answer": (
                "Insufficient verified evidence in AgriSync's downloaded official PDF passages for this question. "
                "Please consult your district Krishi Vigyan Kendra (https://kvk.icar.gov.in/) or Kisan Call Centre (1800-180-1551)."
            ),
            "retrieved_at": _now_iso(),
        }

    # Extractive source-grounded answer built directly from retrieved PDF pages
    extractive_lines = [
        f"- [{c['source_name']}, Page {c['page_number']} ({c['publication_date']})]: \"{c['excerpt']}\" ({c['source_url']})"
        for c in citations
    ]
    extractive_answer = "Extractive Verified Document Passages:\n" + "\n".join(extractive_lines)

    key = _load_gemini_key()
    if not key or language == "en":
        return {
            "available": True,
            "model": "extractive-pdf-rag",
            "citations": citations,
            "answer": extractive_answer,
            "retrieved_at": _now_iso(),
        }

    # Multilingual phrasing strictly constrained to extracted passages
    prompt = (
        f"Translate and summarize ONLY the following verified document passages into language '{language}'. "
        "Do NOT add any external advice, pesticide dosages, or facts not present in the passages. Preserve page numbers and URLs.\n\n"
        f"{extractive_answer}"
    )
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
            if text:
                return {"available": True, "model": f"{model_name} (Extractive-RAG)", "citations": citations, "answer": text, "retrieved_at": _now_iso()}
        except Exception:
            continue

    return {"available": True, "model": "extractive-pdf-rag", "citations": citations, "answer": extractive_answer, "retrieved_at": _now_iso()}
