from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional


AGMARKNET_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"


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


def geocode_india_location(loc: str) -> Optional[Dict[str, Any]]:
    q = urllib.parse.quote((loc or "Guntur").strip())
    url = f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=5&language=en&format=json"
    req = urllib.request.Request(url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        for r in results:
            if str(r.get("country_code", "")).upper() == "IN":
                return {
                    "name": r.get("name"),
                    "admin1": r.get("admin1", ""),
                    "lat": float(r["latitude"]),
                    "lng": float(r["longitude"]),
                }
        if results:
            r = results[0]
            return {
                "name": r.get("name"),
                "admin1": r.get("admin1", ""),
                "lat": float(r["latitude"]),
                "lng": float(r["longitude"]),
            }
    except Exception:
        return None
    return None


def fetch_live_weather(loc: str) -> Dict[str, Any]:
    geo = geocode_india_location(loc)
    if not geo:
        return {"live": False, "source": "offline-fallback", "loc": loc}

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
        cur = data.get("current") or {}
        daily = data.get("daily") or {}
        dates = daily.get("time") or []
        tmax = daily.get("temperature_2m_max") or []
        rprob = daily.get("precipitation_probability_max") or []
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
            from datetime import datetime
            d_obj = datetime.strptime(dates[i], "%Y-%m-%d")
            forecast.append([
                days[(d_obj.weekday() + 1) % 7],
                round(float(tmax[i])) if i < len(tmax) else 30,
                _icon(int(wcodes[i])) if i < len(wcodes) else "sun",
            ])

        wcode = int(cur.get("weather_code", 0))
        cond = "Rain / Showers" if wcode >= 51 else ("Partly Cloudy" if wcode >= 2 else "Clear Sky")
        return {
            "live": True,
            "source": "Open-Meteo Official Meteorological API",
            "loc": geo["name"],
            "state": geo["admin1"],
            "lat": geo["lat"],
            "lng": geo["lng"],
            "t": round(float(cur.get("temperature_2m", 30))),
            "h": round(float(cur.get("relative_humidity_2m", 65))),
            "w": round(float(cur.get("wind_speed_10m", 12))),
            "r": round(float(rprob[0])) if rprob else 10,
            "c": cond,
            "f": forecast,
        }
    except Exception as e:
        return {"live": False, "source": f"fallback ({e})", "loc": loc}


def fetch_official_agmarknet_mandis(state: Optional[str] = None, limit: int = 20) -> Dict[str, Any]:
    api_key = _load_env_var("DATA_GOV_API_KEY")
    if not api_key:
        return {"live": False, "source": "Official GoI MSP + ICAR SQLite Cache", "records": []}

    params = {
        "api-key": api_key,
        "format": "json",
        "limit": str(limit),
    }
    if state:
        params["filters[state]"] = state
    url = f"https://api.data.gov.in/resource/{AGMARKNET_RESOURCE_ID}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "AgriSync/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        raw = payload.get("records") or []
        parsed: List[Dict[str, Any]] = []
        for r in raw:
            parsed.append({
                "mandi": r.get("market", "APMC"),
                "district": r.get("district", ""),
                "state": r.get("state", ""),
                "crop": r.get("commodity", ""),
                "min_price": float(r.get("min_price") or 0),
                "modal_price": float(r.get("modal_price") or 0),
                "max_price": float(r.get("max_price") or 0),
                "arrival_date": r.get("arrival_date", ""),
            })
        return {"live": True, "source": "Official data.gov.in Agmarknet API", "records": parsed}
    except Exception as e:
        return {"live": False, "source": f"SQLite Cache ({e})", "records": []}
