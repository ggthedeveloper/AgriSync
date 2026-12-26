import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = Path(os.environ.get("AGRISYNC_DB_PATH", str(Path(__file__).resolve().parent / "agrisync.db")))

DEFAULT_HOST = os.environ.get("AGRISYNC_HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("PORT", os.environ.get("AGRISYNC_PORT", "8503")))
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("AGRISYNC_ALLOWED_ORIGINS", "*").split(",") if o.strip()]

GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
)

UNAVAILABLE_MSG = "Verified data currently unavailable."
