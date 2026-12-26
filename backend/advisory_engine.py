from __future__ import annotations

import base64
import csv
import io
import json
import os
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


STATE_INSTITUTIONS = {
    "Andhra Pradesh": "ANGRAU / ICAR-IIRR",
    "Telangana": "PJTSAU / ICAR-IIRR",
    "Punjab": "PAU Ludhiana / ICAR-IIWBR",
    "Haryana": "CCSHAU Hisar / ICAR-CSSRI",
    "Maharashtra": "MPKV Rahuri / ICAR-CICR Nagpur",
    "Madhya Pradesh": "RVSKVV / ICAR-IISR Indore",
    "Gujarat": "AAU Anand / JAU Junagadh",
    "Rajasthan": "SKRAU Bikaner / ICAR-CAZRI",
    "Karnataka": "UAS Bengaluru / UAS Dharwad",
    "Tamil Nadu": "TNAU Coimbatore",
    "Kerala": "KAU Thrissur / ICAR-IISR",
    "Uttar Pradesh": "CSAUA&T Kanpur / ICAR-IISR",
    "Bihar": "BAU Sabour / RPCAU Pusa",
    "West Bengal": "BCKV Mohanpur / ICAR-CRIJAF",
    "Odisha": "OUAT Bhubaneswar / ICAR-NRRI",
    "Chhattisgarh": "IGKV Raipur",
    "Jharkhand": "BAU Ranchi",
    "Assam": "AAU Jorhat",
    "Himachal Pradesh": "YSPUHF Solan / CSKHPKV Palampur",
    "Jammu & Kashmir": "SKUAST-Kashmir / SKUAST-Jammu",
    "Uttarakhand": "GBPUAT Pantnagar",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_soil_crop_records() -> List[Dict[str, str]]:
    csv_path = DATA_DIR / "india_soil_crop_dataset.csv"
    if not csv_path.is_file():
        return []
    with csv_path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_diseases() -> List[Dict[str, Any]]:
    p = DATA_DIR / "india_crop_diseases.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []


def load_schemes() -> List[Dict[str, Any]]:
    p = DATA_DIR / "india_govt_schemes.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []


def list_verified_regions() -> List[Dict[str, str]]:
    seen = set()
    out: List[Dict[str, str]] = []
    for r in load_soil_crop_records():
        key = (r["state"], r["district"])
        if key not in seen:
            seen.add(key)
            out.append({
                "state": r["state"],
                "district": r["district"],
                "soil": r["soil"],
                "institution": STATE_INSTITUTIONS.get(r["state"], "ICAR / State Agricultural University"),
            })
    return out


def get_verified_crop_advisory(
    district: str,
    state: str = "",
    season: str = "",
    soil: str = "",
) -> Dict[str, Any]:
    loc_q = (district or "").strip().lower()
    state_q = (state or "").strip().lower()
    if not loc_q and not state_q:
        return {
            "available": False,
            "message": "Missing farm district/state. Please update your farm profile to receive location-specific advisory.",
            "recommendations": [],
            "retrieved_at": _now_iso(),
        }

    records = load_soil_crop_records()
    matches = [
        r for r in records
        if (loc_q and r["district"].lower() == loc_q) or (state_q and r["state"].lower() == state_q)
    ]

    # Strict rule: never silently substitute another district or state
    if not matches:
        return {
            "available": False,
            "message": f"{UNAVAILABLE_MSG} No verified ICAR/SAU crop calendar record found for '{district or state}'. Consult your district KVK or Soil Health Card portal.",
            "recommendations": [],
            "retrieved_at": _now_iso(),
        }

    if season:
        season_matches = [r for r in matches if r["season"].lower() == season.strip().lower()]
        if season_matches:
            matches = season_matches

    soil_mismatch = False
    if soil and not any(r["soil"].lower() == soil.strip().lower() for r in matches):
        soil_mismatch = True

    recs = []
    for r in matches:
        st = r["state"]
        recs.append({
            "crop": r["crop"],
            "state": st,
            "district": r["district"],
            "season": r["season"],
            "recommended_soil": r["soil"],
            "ph_reference": float(r["ph"]),
            "rainfall_mm_ref": float(r["rainfall"]),
            "benchmark_yield_q_ha": float(r["yield_q_ha"]),
            "goi_msp_inr_q": float(r["msp_inr"]),
            "source_institution": STATE_INSTITUTIONS.get(st, "ICAR / State Agricultural University"),
        })

    return {
        "available": True,
        "district": matches[0]["district"],
        "state": matches[0]["state"],
        "soil_mismatch_note": (
            f"Note: Your registered soil ('{soil}') differs from the benchmark record ('{matches[0]['soil']}'). Verify NPK/pH via your Soil Health Card before sowing."
            if soil_mismatch else ""
        ),
        "recommendations": recs,
        "source": "ICAR / State Agricultural University Reference Dataset & GoI CACP MSP",
        "retrieved_at": _now_iso(),
    }


def get_cacp_msp_reference() -> Dict[str, Any]:
    records = load_soil_crop_records()
    seen = {}
    for r in records:
        crop = r["crop"]
        if crop not in seen:
            seen[crop] = {
                "crop": crop,
                "season": r["season"],
                "msp_inr_q": float(r["msp_inr"]),
            }
    return {
        "available": True,
        "source": "Commission for Agricultural Costs and Prices (CACP), Ministry of Agriculture & Farmers Welfare, GoI (Reference)",
        "note": "Reference MSP rates only; actual APMC mandi auction prices vary daily by grade and moisture.",
        "items": sorted(seen.values(), key=lambda x: x["crop"]),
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
        "quality_ok": len(issues) == 0,
        "image_metrics": {
            "width": w,
            "height": h,
            "brightness": round(brightness, 3),
            "sharpness_score": round(sharpness, 5),
        },
        "quality_issues": issues,
        "limitation_notice": (
            "Automated image-based disease diagnosis is intentionally disabled because no independently validated Indian crop pathology vision dataset/model is loaded. "
            "Use the verified symptom-information assistant below and consult your district KVK or Kisan Call Centre (1800-180-1551) before applying chemical pesticides."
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
        "source": "ICAR Crop Pathology Reference Guide",
        "items": filtered,
        "advisory_note": "Verify dosage with a local agricultural officer or KVK before spraying.",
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
    q_tokens = {t.strip("?,.") for t in (question or "").lower().split() if len(t) > 2}
    citations: List[Dict[str, str]] = []

    loc = (farm.get("district") or farm.get("loc") or "").strip()
    if loc:
        adv = get_verified_crop_advisory(district=loc, state=farm.get("state", ""), season=farm.get("season", ""))
        if adv.get("available"):
            crops_str = ", ".join(f"{r['crop']} ({r['season']}, MSP ₹{r['goi_msp_inr_q']}/q)" for r in adv["recommendations"][:4])
            citations.append({
                "source": adv["source"],
                "excerpt": f"Verified regional crops for {adv['district']}, {adv['state']}: {crops_str}",
            })

    for d in load_diseases():
        hay = f"{d['crop']} {d['disease']} {d['symptoms']}".lower()
        if any(tok in hay for tok in q_tokens):
            citations.append({
                "source": f"ICAR Pathology Reference — {d['disease']}",
                "excerpt": f"Symptoms: {d['symptoms']} Management: {d['treatment']}",
            })

    for s in load_schemes():
        hay = f"{s['name']} {s['benefit']} {s['eligibility']}".lower()
        if any(tok in hay for tok in q_tokens) or "scheme" in q_tokens or "loan" in q_tokens or "insurance" in q_tokens:
            citations.append({
                "source": f"Official Portal — {s['name']} ({s['portal']})",
                "excerpt": f"{s['benefit']}. Eligibility: {s['eligibility']}",
            })

    return citations[:5]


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
                "Insufficient verified evidence in AgriSync's indexed documents for this exact query. "
                "Please contact Kisan Call Centre (1800-180-1551) or your nearest Krishi Vigyan Kendra (KVK)."
            ),
            "retrieved_at": _now_iso(),
        }

    key = _load_gemini_key()
    if not key:
        summary = "\n".join(f"- [{c['source']}]: {c['excerpt']}" for c in citations)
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
        "STRICT RULES: Use ONLY the VERIFIED CITATIONS below. Separate 'Verified Information' from 'General Guidance'. "
        "Never invent prices, schemes, or chemical dosages not present in the citations. If evidence is missing, state it clearly.\n\n"
        f"FARM PROFILE: {json.dumps(farm)}\n\n"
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

    summary = "\n".join(f"- [{c['source']}]: {c['excerpt']}" for c in citations)
    return {
        "available": True,
        "model": "verified-retrieval-fallback",
        "citations": citations,
        "answer": f"Verified Knowledge Base Results:\n{summary}",
        "retrieved_at": _now_iso(),
    }
