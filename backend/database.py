from __future__ import annotations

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
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS farms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT '',
                district TEXT NOT NULL,
                block_tehsil TEXT NOT NULL DEFAULT '',
                village TEXT NOT NULL DEFAULT '',
                acres REAL NOT NULL DEFAULT 1.0,
                soil_type TEXT NOT NULL DEFAULT '',
                water_source TEXT NOT NULL DEFAULT '',
                season TEXT NOT NULL DEFAULT 'Kharif',
                lat REAL,
                lng REAL,
                is_primary INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS live_mandi_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mandi TEXT NOT NULL,
                district TEXT NOT NULL,
                state TEXT NOT NULL,
                commodity TEXT NOT NULL,
                min_price REAL NOT NULL,
                modal_price REAL NOT NULL,
                max_price REAL NOT NULL,
                arrival_date TEXT NOT NULL,
                source TEXT NOT NULL,
                fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS govt_schemes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                benefit TEXT NOT NULL,
                eligibility TEXT NOT NULL,
                publication_date TEXT NOT NULL DEFAULT '',
                effective_year TEXT NOT NULL DEFAULT '',
                geographical_coverage TEXT NOT NULL DEFAULT '',
                portal TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS community_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                author TEXT NOT NULL,
                location TEXT NOT NULL DEFAULT '',
                crop TEXT NOT NULL DEFAULT 'General',
                text TEXT NOT NULL,
                likes INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS community_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id INTEGER NOT NULL,
                author TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (post_id) REFERENCES community_posts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                bp TEXT NOT NULL DEFAULT '',
                sugar TEXT NOT NULL DEFAULT '',
                checkup_date TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
        cols = {r["name"] for r in cur.execute("PRAGMA table_info(govt_schemes)").fetchall()}
        for col in ("publication_date", "effective_year", "geographical_coverage"):
            if col not in cols:
                cur.execute(f"ALTER TABLE govt_schemes ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        chat_cols = {r["name"] for r in cur.execute("PRAGMA table_info(chat_logs)").fetchall()}
        if "user_id" not in chat_cols:
            cur.execute("ALTER TABLE chat_logs ADD COLUMN user_id INTEGER")
        conn.commit()
        seed_schemes(conn)
    finally:
        conn.close()


def seed_schemes(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    schemes_json = DATA_DIR / "india_govt_schemes.json"
    if schemes_json.is_file():
        cur.execute("DELETE FROM govt_schemes")
        for item in json.loads(schemes_json.read_text(encoding="utf-8")):
            cur.execute(
                "INSERT INTO govt_schemes (id, name, benefit, eligibility, publication_date, effective_year, geographical_coverage, portal) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item["id"], item["name"], item["benefit"], item["eligibility"],
                    item.get("publication_date", ""), item.get("effective_year", ""),
                    item.get("geographical_coverage", ""), item["portal"],
                ),
            )
    conn.commit()


def create_user_with_farm(
    name: str,
    phone: str,
    password_hash: str,
    language: str,
    farm_data: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (name, phone, password_hash, language) VALUES (?, ?, ?, ?)",
            (name, phone, password_hash, language),
        )
        user_id = int(cur.lastrowid)
        cur.execute(
            """
            INSERT INTO farms (user_id, name, state, district, block_tehsil, village, acres, soil_type, water_source, season, is_primary)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                user_id,
                str(farm_data.get("name") or f"{name}'s Farm"),
                str(farm_data.get("state") or ""),
                str(farm_data.get("district") or ""),
                str(farm_data.get("block_tehsil") or ""),
                str(farm_data.get("village") or ""),
                float(farm_data.get("acres") or 1.0),
                str(farm_data.get("soil_type") or ""),
                str(farm_data.get("water_source") or ""),
                str(farm_data.get("season") or "Kharif"),
            ),
        )
        conn.commit()
        return get_user_by_id(user_id, db_path=db_path)
    finally:
        conn.close()


def get_user_by_phone(phone: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT id, name, phone, language, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return None
        user = dict(row)
        farms = conn.execute("SELECT * FROM farms WHERE user_id = ? ORDER BY is_primary DESC, id ASC", (user_id,)).fetchall()
        user["farms"] = [dict(f) for f in farms]
        return user
    finally:
        conn.close()


def add_farm(user_id: int, farm_data: Dict[str, Any], db_path: Optional[Path] = None) -> Dict[str, Any]:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO farms (user_id, name, state, district, block_tehsil, village, acres, soil_type, water_source, season, lat, lng, is_primary)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                str(farm_data.get("name") or "New Farm"),
                str(farm_data.get("state") or ""),
                str(farm_data.get("district") or ""),
                str(farm_data.get("block_tehsil") or ""),
                str(farm_data.get("village") or ""),
                float(farm_data.get("acres") or 1.0),
                str(farm_data.get("soil_type") or ""),
                str(farm_data.get("water_source") or ""),
                str(farm_data.get("season") or "Kharif"),
                farm_data.get("lat"),
                farm_data.get("lng"),
                1 if farm_data.get("is_primary") else 0,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM farms WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def get_govt_schemes(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM govt_schemes").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def cache_live_mandis(records: List[Dict[str, Any]], source: str, db_path: Optional[Path] = None) -> None:
    if not records:
        return
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM live_mandi_cache")
        for r in records:
            cur.execute(
                """
                INSERT INTO live_mandi_cache (mandi, district, state, commodity, min_price, modal_price, max_price, arrival_date, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r.get("mandi", ""),
                    r.get("district", ""),
                    r.get("state", ""),
                    r.get("crop", ""),
                    float(r.get("min_price") or 0),
                    float(r.get("modal_price") or 0),
                    float(r.get("max_price") or 0),
                    r.get("arrival_date", ""),
                    source,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def save_chat_log(question: str, answer: str, model: str, user_id: Optional[int] = None, db_path: Optional[Path] = None) -> int:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO chat_logs (user_id, question, answer, model) VALUES (?, ?, ?, ?)",
            (user_id, question, answer, model),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def get_farm_by_id(farm_id: int, user_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM farms WHERE id = ? AND user_id = ?", (farm_id, user_id)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def delete_farm(farm_id: int, user_id: int, db_path: Optional[Path] = None) -> bool:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM farms WHERE id = ? AND user_id = ?", (farm_id, user_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def list_community_posts(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        posts = [dict(r) for r in conn.execute("SELECT * FROM community_posts ORDER BY id DESC LIMIT 50").fetchall()]
        for p in posts:
            cmts = conn.execute(
                "SELECT id, author AS a, text AS t, created_at FROM community_comments WHERE post_id = ? ORDER BY id ASC",
                (p["id"],),
            ).fetchall()
            p["comments"] = [dict(c) for c in cmts]
        return posts
    finally:
        conn.close()


def create_community_post(author: str, location: str, crop: str, text: str, user_id: Optional[int] = None, db_path: Optional[Path] = None) -> Dict[str, Any]:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO community_posts (user_id, author, location, crop, text) VALUES (?, ?, ?, ?, ?)",
            (user_id, author, location, crop, text),
        )
        conn.commit()
        row = dict(conn.execute("SELECT * FROM community_posts WHERE id = ?", (cur.lastrowid,)).fetchone())
        row["comments"] = []
        return row
    finally:
        conn.close()


def add_community_comment(post_id: int, author: str, text: str, db_path: Optional[Path] = None) -> bool:
    conn = get_connection(db_path)
    try:
        exists = conn.execute("SELECT 1 FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not exists:
            return False
        conn.execute("INSERT INTO community_comments (post_id, author, text) VALUES (?, ?, ?)", (post_id, author, text))
        conn.commit()
        return True
    finally:
        conn.close()


def like_community_post(post_id: int, db_path: Optional[Path] = None) -> Optional[int]:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("UPDATE community_posts SET likes = likes + 1 WHERE id = ?", (post_id,))
        conn.commit()
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT likes FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        return int(row["likes"])
    finally:
        conn.close()


def list_health_logs(user_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM health_logs WHERE user_id = ? ORDER BY id DESC LIMIT 30", (user_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def add_health_log(user_id: int, bp: str, sugar: str, checkup_date: str, notes: str = "", db_path: Optional[Path] = None) -> Dict[str, Any]:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO health_logs (user_id, bp, sugar, checkup_date, notes) VALUES (?, ?, ?, ?, ?)",
            (user_id, bp, sugar, checkup_date, notes),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM health_logs WHERE id = ?", (cur.lastrowid,)).fetchone())
    finally:
        conn.close()
