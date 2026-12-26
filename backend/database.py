from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from backend.config import DATA_DIR, DB_PATH
except ImportError:
    from config import DATA_DIR, DB_PATH


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS mandi_prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mandi TEXT NOT NULL,
                district TEXT NOT NULL,
                state TEXT NOT NULL,
                crop TEXT NOT NULL,
                min_price REAL NOT NULL,
                modal_price REAL NOT NULL,
                max_price REAL NOT NULL,
                msp REAL NOT NULL,
                arrivals_tonnes REAL NOT NULL,
                trend_7d REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS govt_schemes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                benefit TEXT NOT NULL,
                eligibility TEXT NOT NULL,
                portal TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS diagnoses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop TEXT NOT NULL,
                disease TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL,
                symptoms TEXT NOT NULL,
                treatment TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS advisories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                district TEXT NOT NULL,
                soil TEXT NOT NULL,
                season TEXT NOT NULL,
                top_crop TEXT NOT NULL,
                confidence REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.commit()
        seed_reference_data(conn)
    finally:
        conn.close()


def seed_reference_data(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    mandi_count = cur.execute("SELECT COUNT(*) FROM mandi_prices").fetchone()[0]
    mandi_csv = DATA_DIR / "india_mandi_prices.csv"
    if mandi_csv.is_file():
        with mandi_csv.open("r", encoding="utf-8") as f:
            csv_rows = list(csv.DictReader(f))
        if mandi_count != len(csv_rows):
            cur.execute("DELETE FROM mandi_prices")
            mandi_count = 0
    if mandi_count == 0:
        if mandi_csv.is_file():
            with mandi_csv.open("r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    cur.execute(
                        """
                        INSERT INTO mandi_prices
                        (mandi, district, state, crop, min_price, modal_price, max_price, msp, arrivals_tonnes, trend_7d)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["mandi"],
                            row["district"],
                            row["state"],
                            row["crop"],
                            float(row["min_price"]),
                            float(row["modal_price"]),
                            float(row["max_price"]),
                            float(row["msp"]),
                            float(row["arrivals_tonnes"]),
                            float(row["trend_7d"]),
                        ),
                    )

    scheme_count = cur.execute("SELECT COUNT(*) FROM govt_schemes").fetchone()[0]
    if scheme_count == 0:
        schemes_json = DATA_DIR / "india_govt_schemes.json"
        if schemes_json.is_file():
            for item in json.loads(schemes_json.read_text(encoding="utf-8")):
                cur.execute(
                    "INSERT OR IGNORE INTO govt_schemes (id, name, benefit, eligibility, portal) VALUES (?, ?, ?, ?, ?)",
                    (item["id"], item["name"], item["benefit"], item["eligibility"], item["portal"]),
                )
    conn.commit()


def get_mandi_prices(crop: Optional[str] = None, loc: Optional[str] = None, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        if crop:
            rows = conn.execute(
                "SELECT * FROM mandi_prices WHERE LOWER(crop) = LOWER(?) ORDER BY modal_price DESC", (crop,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM mandi_prices ORDER BY state, mandi").fetchall()
        items = [dict(r) for r in rows]
        if loc:
            q = loc.strip().lower()
            items.sort(key=lambda x: (0 if (q in x["district"].lower() or q in x["state"].lower()) else 1, -x["modal_price"]))
        return items
    finally:
        conn.close()


def get_govt_schemes(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM govt_schemes").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def save_diagnosis(record: Dict[str, Any], db_path: Optional[Path] = None) -> int:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO diagnoses (crop, disease, severity, confidence, symptoms, treatment) VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(record.get("crop", "Unknown")),
                str(record.get("disease", "Unknown")),
                str(record.get("severity", "Moderate")),
                float(record.get("confidence", 0.0)),
                str(record.get("symptoms", "")),
                str(record.get("treatment", "")),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def get_recent_diagnoses(limit: int = 10, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM diagnoses ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def save_advisory(district: str, soil: str, season: str, top_crop: str, confidence: float, db_path: Optional[Path] = None) -> int:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO advisories (district, soil, season, top_crop, confidence) VALUES (?, ?, ?, ?, ?)",
            (district, soil, season, top_crop, confidence),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def save_chat_log(question: str, answer: str, model: str, db_path: Optional[Path] = None) -> int:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO chat_logs (question, answer, model) VALUES (?, ?, ?)",
            (question, answer, model),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()
