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


def load_schemes() -> List[Dict[str, Any]]:
    p = DATA_DIR / "india_govt_schemes.json"
    if not p.is_file():
        return []
    items = json.loads(p.read_text(encoding="utf-8"))
    return [
        s for s in items
        if isinstance(s, dict)
        and _is_specific_doc_url(str(s.get("portal", "")))
        and s.get("publication_date") and s.get("effective_year") and s.get("geographical_coverage")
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

    # Exact district AND exact state match required — never cross-match another state or district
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

    # Strict season match — never substitute another season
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
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} Official MSP dataset not found.",
            "items": [],
            "retrieved_at": _now_iso(),
        }
    data = json.loads(p.read_text(encoding="utf-8"))
    if not data.get("verified_current") or not data.get("items"):
        return {
            "available": False,
            "verified_current": False,
            "effective_year": data.get("effective_year", "Unverified"),
            "marketing_season": data.get("marketing_season", "N/A"),
            "source_name": data.get("source_name", "CACP / GoI"),
            "source_url": data.get("source_url", "https://desagri.gov.in/"),
            "message": f"{UNAVAILABLE_MSG} Current official GoI MSP rate is not verified for live display; verify on {data.get('source_url', 'https://desagri.gov.in/')}.",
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
        "image_metrics": {
            "width": w,
            "height": h,
            "brightness": round(brightness, 3),
            "sharpness_score": round(sharpness, 5),
        },
        "quality_issues": issues,
        "limitation_notice": (
            "Automated image-based disease diagnosis and unverified chemical dosages are intentionally disabled. "
            "Consult your district Krishi Vigyan Kendra (KVK) or Kisan Call Centre (1800-180-1551) before applying any pesticide."
        ),
        "diseases_reference": load_diseases(),
        "retrieved_at": _now_iso(),
    }


def search_verified_disease_symptoms(crop: str = "", query: str = "") -> Dict[str, Any]:
    items = load_diseases()
    cq = (crop or "").strip().lower()
    sq = (query or "").strip().lower()
    filtered = []
    for d in items:
        if cq and cq not in d.get("crop", "").lower():
            continue
        if sq and sq not in (d.get("symptoms", "") + " " + d.get("disease", "")).lower():
            continue
        filtered.append(d)
    return {
        "available": len(filtered) > 0,
        "chemical_dosage_disabled": True,
        "source": "DPPQS / ICAR KVK Reference (https://ppqs.gov.in/)",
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


def retrieve_verified_context(question: str, farm: Dict[str, Any]) -> List[Dict[str, str]]:
    tokens = {
        t for t in re.findall(r"[a-z0-9\-]+", (question or "").lower())
        if len(t) >= 4 and t not in STOPWORDS
    }
    if not tokens:
        return []

    citations: List[Dict[str, str]] = []

    for d in load_diseases():
        hay = f"{d['crop']} {d['disease']} {d['symptoms']}".lower()
        hits = sum(1 for tok in tokens if tok in hay)
        if hits >= 2 or any(tok in d["disease"].lower() for tok in tokens):
            citations.append({
                "source_name": d["source_name"],
                "source_url": d["source_url"],
                "excerpt": f"{d['disease']} ({d['crop']}): {d['symptoms']} | {d['management_guidance']}",
            })

    for s in load_schemes():
        hay = f"{s['id']} {s['name']} {s['benefit']} {s['eligibility']}".lower()
        hits = sum(1 for tok in tokens if tok in hay)
        if hits >= 2 or any(tok in s["name"].lower() for tok in tokens if len(tok) >= 5):
            citations.append({
                "source_name": s["name"],
                "source_url": s["portal"],
                "excerpt": f"{s['benefit']}. Eligibility: {s['eligibility']}",
            })

    # Require actual official source_url on every citation
    return [c for c in citations if str(c.get("source_url", "")).startswith("https://")][:4]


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
                "Insufficient verified evidence in AgriSync's indexed official documents for this question. "
                "Please consult your district Krishi Vigyan Kendra (https://kvk.icar.gov.in/) or Kisan Call Centre (1800-180-1551)."
            ),
            "retrieved_at": _now_iso(),
        }

    key = _load_gemini_key()
    if not key:
        summary = "\n".join(f"- [{c['source_name']}]({c['source_url']}): {c['excerpt']}" for c in citations)
        return {
            "available": True,
            "model": "verified-retrieval-only",
            "citations": citations,
            "answer": f"Verified Knowledge Base Results (Language: {language}):\n{summary}",
            "retrieved_at": _now_iso(),
        }

    lang_instr = "Respond in Hindi (Devanagari script)." if language == "hi" else (
        f"Respond in language code '{language}' if supported, otherwise English." if language != "en" else "Respond in clear, simple English."
    )
    prompt = (
        "You are AgriSync's Evidence-Grounded Indian Agricultural Assistant. "
        f"{lang_instr} "
        "STRICT RULES: Use ONLY the VERIFIED CITATIONS below. Do NOT recommend chemical pesticide dosages or fertilizer quantities not explicitly verified in the citations. "
        "Include the official source URL for every claim. If evidence is insufficient, say so.\n\n"
        f"VERIFIED CITATIONS:\n{json.dumps(citations, indent=2)}\n\n"
        f"FARMER QUESTION: {question}"
    )

    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if text:
                return {
                    "available": True,
                    "model": f"{model_name} (RAG)",
                    "citations": citations,
                    "answer": text,
                    "retrieved_at": _now_iso(),
                }
        except Exception:
            continue

    summary = "\n".join(f"- {c['source_name']} ({c['source_url']}): {c['excerpt']}" for c in citations)
    return {
        "available": True,
        "model": "verified-retrieval-fallback",
        "citations": citations,
        "answer": f"Verified Knowledge Base Results:\n{summary}",
        "retrieved_at": _now_iso(),
    }
