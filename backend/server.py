"""
AgriSync AI/ML/DL & SQLite Backend Server.
"""

from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    from backend.config import DEFAULT_HOST, DEFAULT_PORT, ROOT_DIR
    from backend.database import (
        get_govt_schemes,
        get_mandi_prices,
        get_recent_diagnoses,
        init_db,
        save_advisory,
        save_chat_log,
        save_diagnosis,
    )
    from backend.live_data import fetch_live_weather, fetch_official_agmarknet_mandis
    from backend.ml_engine import (
        CROP_ML_ENGINE,
        LEAF_DL_MODEL,
        MANDI_FORECASTER,
        ask_gemini_agronomist,
        decode_base64_image,
    )
except ImportError:
    from config import DEFAULT_HOST, DEFAULT_PORT, ROOT_DIR
    from database import (
        get_govt_schemes,
        get_mandi_prices,
        get_recent_diagnoses,
        init_db,
        save_advisory,
        save_chat_log,
        save_diagnosis,
    )
    from live_data import fetch_live_weather, fetch_official_agmarknet_mandis
    from ml_engine import (
        CROP_ML_ENGINE,
        LEAF_DL_MODEL,
        MANDI_FORECASTER,
        ask_gemini_agronomist,
        decode_base64_image,
    )

DIST_DIR = ROOT_DIR / "dist"


class AgriSyncHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "engine": "agrisync-india-ai-ml-dl-v1",
                "models": {
                    "leaf_dl": "MLPClassifier(128,64,32)",
                    "crop_ml": "RandomForestClassifier+GradientBoostingRegressor",
                    "mandi_ml": "GradientBoostingRegressor",
                },
                "database": "sqlite3",
            })
            return

        if path == "/api/weather/live":
            loc = qs.get("loc", ["Guntur"])[0]
            self._send_json({"status": "success", **fetch_live_weather(loc)})
            return

        if path == "/api/regions":
            self._send_json({"status": "success", "regions": CROP_ML_ENGINE.list_regions()})
            return

        if path == "/api/market/mandis":
            crop = qs.get("crop", [None])[0]
            loc = qs.get("loc", [None])[0]
            state = qs.get("state", [None])[0]
            live_ag = fetch_official_agmarknet_mandis(state=state)
            rows = get_mandi_prices(crop=crop, loc=loc)
            for row in rows:
                row["forecast"] = MANDI_FORECASTER.forecast(
                    row["modal_price"], row["msp"], row["arrivals_tonnes"], row["trend_7d"]
                )
            self._send_json({
                "status": "success",
                "source": live_ag["source"],
                "live_agmarknet": live_ag["records"] if live_ag["live"] else [],
                "mandis": rows,
            })
            return

        if path == "/api/market/schemes":
            self._send_json({"status": "success", "schemes": get_govt_schemes()})
            return

        if path == "/api/diagnose/history":
            self._send_json({"status": "success", "history": get_recent_diagnoses(limit=10)})
            return

        # Serve built frontend from dist/ when available
        if path.startswith("/api/"):
            self.send_error(404, "API endpoint not found")
            return

        if DIST_DIR.is_dir():
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            if rel.startswith(".") or ".." in rel:
                self.send_error(403, "Forbidden")
                return
            target = (DIST_DIR / rel).resolve()
            if not str(target).startswith(str(DIST_DIR.resolve())) or not target.is_file():
                target = DIST_DIR / "index.html"
            ctype, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json({"status": "error", "message": "Invalid JSON"}, status=400)
            return

        if parsed.path == "/api/diagnose":
            b64 = body.get("image_base64")
            if not b64:
                self._send_json({"status": "error", "message": "Missing image_base64"}, status=400)
                return
            try:
                img_bytes = decode_base64_image(b64)
                res = LEAF_DL_MODEL.predict_from_bytes(img_bytes)
                res["id_db"] = save_diagnosis(res)
                self._send_json({"status": "success", "diagnosis": res})
            except Exception as e:
                self._send_json({"status": "error", "message": f"Image decode/inference error: {e}"}, status=400)
            return

        if parsed.path == "/api/recommend-crops":
            recs = CROP_ML_ENGINE.recommend(
                loc=str(body.get("loc", "")),
                soil=str(body.get("soil", "")),
                season=str(body.get("season", "")),
                n=body.get("n"),
                p=body.get("p"),
                k=body.get("k"),
                temp=body.get("temp"),
                humidity=body.get("humidity"),
                ph=body.get("ph"),
                rainfall=body.get("rainfall"),
                acres=float(body.get("acres", 5.0)),
            )
            if recs:
                save_advisory(
                    district=str(body.get("loc", "Guntur")),
                    soil=str(body.get("soil", "Black")),
                    season=str(body.get("season", "Kharif")),
                    top_crop=recs[0]["crop"],
                    confidence=float(recs[0]["suitability_pct"]),
                )
            self._send_json({"status": "success", "recommendations": recs})
            return

        if parsed.path == "/api/chat":
            question = str(body.get("question", "")).strip()
            farm = body.get("farm") or {}
            mandis = get_mandi_prices()
            res = ask_gemini_agronomist(farm, question, mandis)
            save_chat_log(question, res["answer"], res.get("model", "unknown"))
            self._send_json({"status": "success", **res})
            return

        self.send_error(404, "Endpoint not found")

    def _send_json(self, data: dict, status: int = 200) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args) -> None:
        pass


def main() -> None:
    init_db()
    server = ThreadingHTTPServer((DEFAULT_HOST, DEFAULT_PORT), AgriSyncHandler)
    print(f"AgriSync AI/ML/DL Backend running at http://{DEFAULT_HOST}:{DEFAULT_PORT}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
