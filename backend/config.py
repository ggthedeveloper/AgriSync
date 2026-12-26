from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = Path(__file__).resolve().parent / "agrisync.db"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8503

GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
)
