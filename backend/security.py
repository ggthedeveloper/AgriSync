from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, Optional, Tuple

PBKDF2_ITERATIONS = 600_000
MAX_JSON_BODY_BYTES = 262_144  # 256 KB
MAX_IMAGE_BODY_BYTES = 3_145_728  # 3 MB


def _get_session_secret() -> bytes:
    env_secret = os.environ.get("AGRISYNC_SECRET")
    if env_secret:
        return env_secret.encode("utf-8")
    secret_file = Path(__file__).resolve().parent / ".session_secret"
    if secret_file.is_file():
        return secret_file.read_bytes()
    secret = secrets.token_bytes(32)
    secret_file.write_bytes(secret)
    os.chmod(secret_file, 0o600)
    return secret


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            iterations = int(parts[1])
            salt = base64.b64decode(parts[2])
            expected = base64.b64decode(parts[3])
        elif len(parts) == 2:
            iterations = 120_000
            salt = base64.b64decode(parts[0])
            expected = base64.b64decode(parts[1])
        else:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_session_token(user_id: int, phone: str, ttl_seconds: int = 86400 * 7) -> str:
    exp = int(time.time()) + ttl_seconds
    payload = f"{user_id}:{phone}:{exp}".encode("utf-8")
    sig = hmac.new(_get_session_secret(), payload, hashlib.sha256).hexdigest()
    token_raw = f"{user_id}:{phone}:{exp}:{sig}".encode("utf-8")
    return base64.urlsafe_b64encode(token_raw).decode("ascii")


def verify_session_token(token: str) -> Optional[Tuple[int, str]]:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        if base64.urlsafe_b64encode(decoded.encode("utf-8")).decode("ascii") != token:
            return None
        uid_s, phone, exp_s, sig = decoded.split(":", 3)
        if int(exp_s) <= int(time.time()):
            return None
        payload = f"{uid_s}:{phone}:{exp_s}".encode("utf-8")
        expected = hmac.new(_get_session_secret(), payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        return int(uid_s), phone
    except Exception:
        return None


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, list[float]] = defaultdict(list)

    def allow(self, client_key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        bucket = [t for t in self._hits[client_key] if t > cutoff]
        if len(bucket) >= self.max_requests:
            self._hits[client_key] = bucket
            return False
        bucket.append(now)
        self._hits[client_key] = bucket
        return True
