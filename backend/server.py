"""
AgriSync Production API & Static Server.
"""

from __future__ import annotations

import json
import logging
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs, urlparse

try:
    from backend.advisory_engine import (
        _load_gemini_key,
        analyze_image_quality_and_guidance,
        ask_rag_agronomist,
        get_cacp_msp_reference,
        get_verified_schemes_response,
        get_verified_crop_advisory,
        list_verified_regions,
        search_verified_disease_symptoms,
        transcribe_audio_with_gemini,
    )
    from backend.config import ALLOWED_ORIGINS, DEFAULT_HOST, DEFAULT_PORT, ROOT_DIR
    from backend.database import (
        add_community_comment,
        add_farm,
        add_health_log,
        create_community_post,
        delete_farm,
        get_farm_by_id,
        cache_live_mandis,
        create_user_with_farm,
        get_govt_schemes,
        get_user_by_id,
        get_user_by_phone,
        init_db,
        like_community_post,
        list_community_posts,
        list_health_logs,
        save_chat_log,
    )
    from backend.live_data import _load_env_var, fetch_live_weather, fetch_official_agmarknet_mandis
    from backend.security import (
        MAX_IMAGE_BODY_BYTES,
        MAX_JSON_BODY_BYTES,
        SlidingWindowRateLimiter,
        create_session_token,
        hash_password,
        verify_password,
        verify_session_token,
    )
except ImportError:
    from advisory_engine import (
        _load_gemini_key,
        analyze_image_quality_and_guidance,
        ask_rag_agronomist,
        get_cacp_msp_reference,
        get_verified_schemes_response,
        get_verified_crop_advisory,
        list_verified_regions,
        search_verified_disease_symptoms,
        transcribe_audio_with_gemini,
    )
    from config import ALLOWED_ORIGINS, DEFAULT_HOST, DEFAULT_PORT, ROOT_DIR
    from database import (
        add_community_comment,
        add_farm,
        add_health_log,
        create_community_post,
        delete_farm,
        get_farm_by_id,
        cache_live_mandis,
        create_user_with_farm,
        get_govt_schemes,
        get_user_by_id,
        get_user_by_phone,
        init_db,
        like_community_post,
        list_community_posts,
        list_health_logs,
        save_chat_log,
    )
    from live_data import _load_env_var, fetch_live_weather, fetch_official_agmarknet_mandis
    from security import (
        MAX_IMAGE_BODY_BYTES,
        MAX_JSON_BODY_BYTES,
        SlidingWindowRateLimiter,
        create_session_token,
        hash_password,
        verify_password,
        verify_session_token,
    )

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("agrisync")

DIST_DIR = ROOT_DIR / "dist"
RATE_LIMITER = SlidingWindowRateLimiter(max_requests=45, window_seconds=60)


class AgriSyncHandler(BaseHTTPRequestHandler):
    def _client_ip(self) -> str:
        return str(self.client_address[0] if self.client_address else "local")

    def _auth_user_id(self) -> Optional[int]:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            parsed = verify_session_token(auth[7:].strip())
            if parsed:
                return parsed[0]
        return None

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        origin = self.headers.get("Origin", "")
        allow_orig = "*" if "*" in ALLOWED_ORIGINS else (origin if origin in ALLOWED_ORIGINS else ALLOWED_ORIGINS[0])
        self.send_header("Access-Control-Allow-Origin", allow_orig)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "engine": "agrisync-india-verified-v2",
                "database": "sqlite3",
                "automated_image_diagnosis": False,
                "synthetic_forecasting": False,
            })
            return

        if path == "/api/health/sources":
            self._send_json({
                "status": "ok",
                "sources": {
                    "sqlite_database": {"configured": True},
                    "open_meteo_weather": {"configured": True, "type": "Forecast/Analysis (Not official IMD alert)"},
                    "data_gov_agmarknet": {"configured": bool(_load_env_var("DATA_GOV_API_KEY"))},
                    "gemini_ai_rag": {"configured": bool(_load_gemini_key())},
                    "icar_regional_reference": {"configured": True, "regions": len(list_verified_regions())},
                },
            })
            return

        if path == "/api/auth/me":
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            user = get_user_by_id(uid)
            if not user:
                self._send_json({"status": "error", "message": "User not found"}, status=404)
                return
            self._send_json({"status": "success", "user": user})
            return

        if path == "/api/farms":
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            user = get_user_by_id(uid)
            self._send_json({"status": "success", "farms": user.get("farms", []) if user else []})
            return

        if path.startswith("/api/farms/"):
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            try:
                fid = int(path.split("/api/farms/", 1)[1])
            except ValueError:
                self._send_json({"status": "error", "message": "Invalid farm id"}, status=400)
                return
            farm = get_farm_by_id(fid, uid)
            if not farm:
                self._send_json({"status": "error", "message": "Forbidden or farm not found"}, status=403)
                return
            self._send_json({"status": "success", "farm": farm})
            return

        if path == "/api/weather/live":
            loc = qs.get("loc", [""])[0]
            st = qs.get("state", [""])[0]
            self._send_json({"status": "success", **fetch_live_weather(loc, state=st)})
            return

        if path == "/api/community/posts":
            self._send_json({"status": "success", "posts": list_community_posts()})
            return

        if path == "/api/health/logs":
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            self._send_json({"status": "success", "logs": list_health_logs(uid)})
            return

        if path == "/api/regions":
            self._send_json({"status": "success", "regions": list_verified_regions()})
            return

        if path == "/api/market/mandis":
            state = qs.get("state", [None])[0]
            district = qs.get("loc", [None])[0]
            commodity = qs.get("crop", [None])[0]
            live_ag = fetch_official_agmarknet_mandis(state=state, district=district, commodity=commodity)
            if live_ag.get("available") and live_ag.get("records"):
                cache_live_mandis(live_ag["records"], live_ag["source"])
            self._send_json({"status": "success", "mandis": live_ag.get("records", []), **live_ag})
            return

        if path == "/api/market/msp":
            self._send_json({"status": "success", **get_cacp_msp_reference()})
            return

        if path == "/api/market/schemes":
            self._send_json({"status": "success", **get_verified_schemes_response()})
            return

        if path == "/api/diseases":
            crop = qs.get("crop", [""])[0]
            q = qs.get("q", [""])[0]
            self._send_json({"status": "success", **search_verified_disease_symptoms(crop=crop, query=q)})
            return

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
        if parsed.path in ("/api/auth/login", "/api/auth/register", "/api/chat", "/api/diagnose", "/api/voice-turn"):
            if not RATE_LIMITER.allow(self._client_ip()):
                self._send_json({"status": "error", "message": "Rate limit exceeded. Please wait a minute."}, status=429)
                return

        length = int(self.headers.get("Content-Length", "0"))
        limit_bytes = MAX_IMAGE_BODY_BYTES if parsed.path in ("/api/diagnose", "/api/voice-turn") else MAX_JSON_BODY_BYTES
        if length > limit_bytes or length < 0:
            self._send_json({"status": "error", "message": "Payload too large"}, status=413)
            return
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json({"status": "error", "message": "Invalid JSON"}, status=400)
            return

        if parsed.path == "/api/auth/register":
            name = str(body.get("name", "")).strip()
            phone = str(body.get("phone", "")).strip()
            pw = str(body.get("password", ""))
            lang = str(body.get("language", "en")).strip()
            if len(name) < 2 or not phone.isdigit() or len(phone) != 10 or len(pw) < 6:
                self._send_json({"status": "error", "message": "Provide valid name, 10-digit mobile, and password (6+ chars)."}, status=400)
                return
            if get_user_by_phone(phone):
                self._send_json({"status": "error", "message": "Mobile number already registered."}, status=409)
                return
            user = create_user_with_farm(name, phone, hash_password(pw), lang, body.get("farm") or {})
            token = create_session_token(user["id"], phone)
            self._send_json({"status": "success", "token": token, "user": user}, status=201)
            return

        if parsed.path == "/api/auth/login":
            phone = str(body.get("phone", "")).strip()
            pw = str(body.get("password", ""))
            u = get_user_by_phone(phone)
            if not u or not verify_password(pw, u["password_hash"]):
                self._send_json({"status": "error", "message": "Invalid mobile number or password."}, status=401)
                return
            token = create_session_token(u["id"], phone)
            full_user = get_user_by_id(u["id"])
            self._send_json({"status": "success", "token": token, "user": full_user})
            return

        if parsed.path == "/api/community/posts":
            text = str(body.get("text", "")).strip()
            author = str(body.get("author", "Farmer")).strip()
            if not text:
                self._send_json({"status": "error", "message": "Post text is required."}, status=400)
                return
            post = create_community_post(
                author=author,
                location=str(body.get("location", "")).strip(),
                crop=str(body.get("crop", "General")).strip(),
                text=text,
                user_id=self._auth_user_id(),
            )
            self._send_json({"status": "success", "post": post}, status=201)
            return

        if parsed.path.startswith("/api/community/posts/") and parsed.path.endswith("/comments"):
            try:
                pid = int(parsed.path.split("/")[4])
            except Exception:
                self._send_json({"status": "error", "message": "Invalid post id"}, status=400)
                return
            txt = str(body.get("text", "")).strip()
            author = str(body.get("author", "Farmer")).strip()
            if not txt or not add_community_comment(pid, author, txt):
                self._send_json({"status": "error", "message": "Could not add comment"}, status=400)
                return
            self._send_json({"status": "success"}, status=201)
            return

        if parsed.path.startswith("/api/community/posts/") and parsed.path.endswith("/like"):
            try:
                pid = int(parsed.path.split("/")[4])
            except Exception:
                self._send_json({"status": "error", "message": "Invalid post id"}, status=400)
                return
            likes = like_community_post(pid)
            if likes is None:
                self._send_json({"status": "error", "message": "Post not found"}, status=404)
                return
            self._send_json({"status": "success", "likes": likes})
            return

        if parsed.path == "/api/health/logs":
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            log = add_health_log(
                uid,
                str(body.get("bp", "")).strip(),
                str(body.get("sugar", "")).strip(),
                str(body.get("checkup_date", "")).strip(),
                str(body.get("notes", "")).strip(),
            )
            self._send_json({"status": "success", "log": log}, status=201)
            return

        if parsed.path == "/api/farms":
            uid = self._auth_user_id()
            if not uid:
                self._send_json({"status": "error", "message": "Unauthorized"}, status=401)
                return
            farm = add_farm(uid, body)
            self._send_json({"status": "success", "farm": farm}, status=201)
            return

        if parsed.path == "/api/advisory":
            res = get_verified_crop_advisory(
                district=str(body.get("district") or body.get("loc") or ""),
                state=str(body.get("state") or ""),
                season=str(body.get("season") or ""),
                soil=str(body.get("soil") or ""),
            )
            self._send_json({"status": "success", **res})
            return

        if parsed.path == "/api/diagnose":
            b64 = body.get("image_base64")
            if not b64:
                self._send_json({"status": "error", "message": "Missing image_base64"}, status=400)
                return
            try:
                res = analyze_image_quality_and_guidance(str(b64))
                self._send_json({"status": "success", **res})
            except Exception as e:
                self._send_json({"status": "error", "message": f"Invalid image: {e}"}, status=400)
            return

        if parsed.path == "/api/chat":
            question = str(body.get("question", "")).strip()
            if not question:
                self._send_json({"status": "error", "message": "Question is required."}, status=400)
                return
            farm = body.get("farm") or {}
            lang = str(body.get("language") or "en")
            history = body.get("history") if isinstance(body.get("history"), list) else []
            voice_mode = bool(body.get("voice_mode"))
            res = ask_rag_agronomist(question, farm, language=lang, history=history, voice_mode=voice_mode)
            save_chat_log(question, res["answer"], res.get("model", "rag"), user_id=self._auth_user_id())
            self._send_json({"status": "success", **res})
            return

        if parsed.path == "/api/voice-turn":
            audio_b64 = str(body.get("audio_base64") or "").strip()
            mime_type = str(body.get("mime_type") or "audio/webm").strip()
            lang = str(body.get("language") or "en")
            farm = body.get("farm") or {}
            history = body.get("history") if isinstance(body.get("history"), list) else []
            voice_mode = bool(body.get("voice_mode", True))
            if not audio_b64:
                self._send_json({"status": "error", "message": "Audio recording is required."}, status=400)
                return
            transcript = transcribe_audio_with_gemini(audio_b64, mime_type=mime_type, language=lang)
            if transcript is None:
                self._send_json({
                    "status": "error",
                    "message": "Voice transcription service could not process audio right now. Please type your question.",
                }, status=503)
                return
            if not transcript:
                self._send_json({"status": "silence", "transcript": "", "available": False, "citations": [], "answer": ""})
                return
            res = ask_rag_agronomist(transcript, farm, language=lang, history=history, voice_mode=voice_mode)
            save_chat_log(transcript, res["answer"], res.get("model", "rag"), user_id=self._auth_user_id())
            self._send_json({"status": "success", "transcript": transcript, **res})
            return

        self.send_error(404, "Endpoint not found")

    def _send_json(self, data: dict, status: int = 200) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        origin = self.headers.get("Origin", "")
        allow_orig = "*" if "*" in ALLOWED_ORIGINS else (origin if origin in ALLOWED_ORIGINS else ALLOWED_ORIGINS[0])
        self.send_header("Access-Control-Allow-Origin", allow_orig)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args) -> None:
        logger.info("%s - %s", self._client_ip(), format % args)


def main() -> None:
    init_db()
    server = ThreadingHTTPServer((DEFAULT_HOST, DEFAULT_PORT), AgriSyncHandler)
    logger.info("AgriSync Production Server running at http://%s:%s/", DEFAULT_HOST, DEFAULT_PORT)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
