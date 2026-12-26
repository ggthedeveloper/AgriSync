from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from backend.config import UNAVAILABLE_MSG
except ImportError:
    from config import UNAVAILABLE_MSG

AGMARKNET_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_env_var(name: str) -> Optional[str]:
    if os.environ.get(name):
        return os.environ[name].strip()
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    return None


def _parse_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def geocode_india_location(loc: str, state: str = "") -> Optional[Dict[str, Any]]:
    q = (loc or "").strip()
    if not q:
        return None
    url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(q)}&count=10&language=en&format=json"
    req = urllib.request.Request(url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        st_q = (state or "").strip().lower()
        for r in (data.get("results") or []):
            if str(r.get("country_code", "")).upper() != "IN":
                continue
            admin1 = str(r.get("admin1", "")).strip()
            if st_q and admin1.lower() != st_q:
                continue
            lat = _parse_float(r.get("latitude"))
            lng = _parse_float(r.get("longitude"))
            if lat is not None and lng is not None:
                return {"name": r.get("name"), "admin1": admin1, "lat": lat, "lng": lng}
    except Exception:
        return None
    return None


def validate_weather_payload(payload: Dict[str, Any], geo: Dict[str, Any]) -> Dict[str, Any]:
    cur = payload.get("current")
    daily = payload.get("daily")
    if not isinstance(cur, dict) or not isinstance(daily, dict):
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} Incomplete weather response schema.",
            "source": "Open-Meteo Forecast API",
            "retrieved_at": _now_iso(),
        }

    temp = _parse_float(cur.get("temperature_2m"))
    hum = _parse_float(cur.get("relative_humidity_2m"))
    wind = _parse_float(cur.get("wind_speed_10m"))
    wcode = cur.get("weather_code")
    rprob_list = daily.get("precipitation_probability_max") or []
    rain_prob = _parse_float(rprob_list[0]) if rprob_list else None

    # Never substitute missing measurements with 0 or arbitrary defaults
    if temp is None or hum is None or wind is None or wcode is None or rain_prob is None:
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} Required weather measurements missing from upstream API.",
            "source": "Open-Meteo Forecast API",
            "retrieved_at": _now_iso(),
        }

    dates = daily.get("time") or []
    tmax = daily.get("temperature_2m_max") or []
    wcodes = daily.get("weather_code") or []

    def _icon(code: int) -> str:
        if code >= 51:
            return "rain"
        if code >= 2:
            return "cloud"
        return "sun"

    days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    forecast = []
    for i in range(min(5, len(dates))):
        d_temp = _parse_float(tmax[i]) if i < len(tmax) else None
        d_code = wcodes[i] if i < len(wcodes) else None
        if d_temp is None or d_code is None:
            continue
        d_obj = datetime.strptime(dates[i], "%Y-%m-%d")
        forecast.append([days[(d_obj.weekday() + 1) % 7], round(d_temp), _icon(int(d_code))])

    cond = "Rain / Showers" if int(wcode) >= 51 else ("Partly Cloudy" if int(wcode) >= 2 else "Clear Sky")
    return {
        "available": True,
        "live": True,
        "data_type": "Model Forecast & Current Analysis (Not an official IMD alert)",
        "source": "Open-Meteo Forecast API (https://api.open-meteo.com/)",
        "imd_alert_status": "For official severe weather warnings, refer to India Meteorological Department (https://mausam.imd.gov.in/).",
        "loc": geo["name"],
        "state": geo["admin1"],
        "lat": geo["lat"],
        "lng": geo["lng"],
        "t": round(temp),
        "h": round(hum),
        "w": round(wind),
        "r": round(rain_prob),
        "c": cond,
        "f": forecast,
        "retrieved_at": _now_iso(),
    }


def fetch_live_weather(loc: str, state: str = "") -> Dict[str, Any]:
    geo = geocode_india_location(loc, state=state)
    if not geo:
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} Could not verify Indian location '{loc}'.",
            "source": "Open-Meteo Geocoding API (India)",
            "retrieved_at": _now_iso(),
        }

    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={geo['lat']}&longitude={geo['lng']}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code"
        "&daily=temperature_2m_max,precipitation_probability_max,weather_code"
        "&timezone=Asia%2FKolkata&forecast_days=5"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return validate_weather_payload(data, geo)
    except Exception as e:
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} Weather service unreachable ({e}).",
            "source": "Open-Meteo Forecast API",
            "retrieved_at": _now_iso(),
        }


def validate_agmarknet_records(raw_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    valid: List[Dict[str, Any]] = []
    for r in raw_records:
        if not isinstance(r, dict):
            continue
        mandi = str(r.get("market") or "").strip()
        district = str(r.get("district") or "").strip()
        state = str(r.get("state") or "").strip()
        crop = str(r.get("commodity") or "").strip()
        arrival_date = str(r.get("arrival_date") or "").strip()
        min_p = _parse_float(r.get("min_price"))
        modal_p = _parse_float(r.get("modal_price"))
        max_p = _parse_float(r.get("max_price"))

        # Reject incomplete or invalid price records (never default missing prices to 0)
        if not (mandi and district and state and crop and arrival_date):
            continue
        if min_p is None or modal_p is None or max_p is None:
            continue
        if min_p <= 0 or modal_p <= 0 or max_p <= 0 or min_p > max_p:
            continue

        valid.append({
            "mandi": mandi,
            "district": district,
            "state": state,
            "crop": crop,
            "min_price": min_p,
            "modal_price": modal_p,
            "max_price": max_p,
            "arrival_date": arrival_date,
            "source": "Official data.gov.in AGMARKNET API",
        })
    return valid


def fetch_official_agmarknet_mandis(
    state: Optional[str] = None,
    district: Optional[str] = None,
    commodity: Optional[str] = None,
    limit: int = 25,
) -> Dict[str, Any]:
    api_key = _load_env_var("DATA_GOV_API_KEY")
    if not api_key:
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} Official AGMARKNET live feed requires DATA_GOV_API_KEY in backend/.env.",
            "source": "data.gov.in AGMARKNET API (Not configured)",
            "records": [],
            "official_portals": [
                {"name": "AGMARKNET", "url": "https://agmarknet.gov.in/"},
                {"name": "e-NAM", "url": "https://www.enam.gov.in/web/dashboard/trade-data"},
            ],
            "retrieved_at": _now_iso(),
        }

    params = {"api-key": api_key, "format": "json", "limit": str(limit)}
    if state:
        params["filters[state]"] = state
    if district:
        params["filters[district]"] = district
    if commodity:
        params["filters[commodity]"] = commodity

    url = f"https://api.data.gov.in/resource/{AGMARKNET_RESOURCE_ID}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        valid = validate_agmarknet_records(payload.get("records") or [])
        return {
            "available": len(valid) > 0,
            "live": True,
            "message": "" if valid else f"{UNAVAILABLE_MSG} No valid AGMARKNET arrivals returned for this filter.",
            "source": "Official data.gov.in AGMARKNET API",
            "records": valid,
            "retrieved_at": _now_iso(),
        }
    except Exception as e:
        return {
            "available": False,
            "live": False,
            "message": f"{UNAVAILABLE_MSG} AGMARKNET API error ({e}).",
            "source": "Official data.gov.in AGMARKNET API",
            "records": [],
            "retrieved_at": _now_iso(),
        }


def fetch_live_web_reference(query: str) -> Optional[Dict[str, Any]]:
    """Fetches a live verified Wikipedia REST summary for Indian agricultural topics or schemes."""
    q_clean = urllib.parse.quote(f"{query.strip()} India agriculture".strip())
    search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={q_clean}&srlimit=3&format=json"
    req = urllib.request.Request(search_url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = (data.get("query") or {}).get("search") or []
        for hit in hits:
            title = str(hit.get("title") or "").strip()
            if not title or "list of" in title.lower():
                continue
            sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}"
            with urllib.request.urlopen(urllib.request.Request(sum_url, headers={"User-Agent": "AgriSync/3.0"}), timeout=8) as sresp:
                sd = json.loads(sresp.read().decode("utf-8"))
            extract = str(sd.get("extract") or "").strip()
            page_url = str(((sd.get("content_urls") or {}).get("desktop") or {}).get("page") or "")
            # Ensure returned summary actually relates to farming/agriculture/India
            low = extract.lower()
            if extract and page_url and any(k in low for k in ("farmer", "agricult", "crop", "india", "kisan", "irrigation", "soil", "harvest")):
                return {
                    "title": sd.get("title", title),
                    "summary": extract[:600],
                    "source_name": f"Wikipedia: {sd.get('title', title)}",
                    "source_url": page_url,
                    "retrieved_at": _now_iso(),
                }
    except Exception:
        return None
    return None
