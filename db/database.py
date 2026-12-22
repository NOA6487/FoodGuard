from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

from src.scanner import scan_ingredients

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "db" / "foodguard.db"

PILOT_PRODUCTS: list[dict[str, str]] = [
    {
        "external_id": "S01",
        "product_name": "חטיף חלבון שוקולד",
        "ingredients": "מים, אבקת חלב מי גבינה, בוטנים קלויים, קקאו, מלח",
    },
    {
        "external_id": "S02",
        "product_name": "Protein Cookie Bar",
        "ingredients": "Rolled oats, whey protein isolate, peanut butter, dark chocolate",
    },
    {
        "external_id": "S03",
        "product_name": "חלווה קלאסית",
        "ingredients": "טחינה גולמית משומשום, סוכר, סירופ גלוקוז, ונילין",
    },
    {
        "external_id": "S04",
        "product_name": "קרקר שיבולת שועל",
        "ingredients": "קמח שיבולת שועל מלא, שמן זית, מים, שומשום מלא",
    },
    {
        "external_id": "S05",
        "product_name": "Oat & Honey Granola",
        "ingredients": "Rolled oats, honey, milk powder, sunflower oil",
    },
    {
        "external_id": "S06",
        "product_name": "Plain Rice Crackers",
        "ingredients": "Brown rice, sea salt, olive oil",
    },
]


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_scan_logs_schema(conn: sqlite3.Connection) -> None:
    table_info = conn.execute("PRAGMA table_info(scan_logs)").fetchall()
    existing_cols = {row["name"] for row in table_info}
    required_cols = {
        "scan_id",
        "product_id",
        "external_id",
        "product_name",
        "language",
        "ingredients",
        "has_allergens",
        "detected_allergens_json",
        "matched_terms_json",
        "scanned_at",
    }
    if existing_cols and not required_cols.issubset(existing_cols):
        conn.execute("DROP TABLE scan_logs")
        existing_cols = set()

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS scan_logs (
            scan_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            external_id TEXT,
            product_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'HE',
            ingredients TEXT NOT NULL DEFAULT '',
            has_allergens INTEGER NOT NULL DEFAULT 0,
            detected_allergens_json TEXT NOT NULL DEFAULT '[]',
            matched_terms_json TEXT NOT NULL DEFAULT '{}',
            image_url TEXT,
            user_id INTEGER,
            scanned_at TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )

    if "image_url" not in existing_cols:
        conn.execute("ALTER TABLE scan_logs ADD COLUMN image_url TEXT")
    if "user_id" not in existing_cols:
        conn.execute("ALTER TABLE scan_logs ADD COLUMN user_id INTEGER")


def init_db(db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT UNIQUE,
                product_name TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'HE',
                ingredients TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        _ensure_scan_logs_schema(conn)
        conn.commit()


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    return _hash_password(password, salt_hex) == stored_hash


def create_user(email: str, password: str, db_path: Path = DB_PATH) -> dict[str, Any]:
    init_db(db_path)
    clean_email = email.strip().lower()
    if "@" not in clean_email or len(password) < 4:
        raise ValueError("יש להזין אימייל תקין וסיסמה באורך 4 תווים לפחות")

    now_iso = datetime.now(timezone.utc).isoformat()
    pw_hash = _hash_password(password)
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if existing:
            raise ValueError("משתמש עם אימייל זה כבר קיים")
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (clean_email, pw_hash, now_iso),
        )
        conn.commit()
        user_id = int(cur.lastrowid)
    return {"id": user_id, "email": clean_email, "created_at": now_iso}


def authenticate_user(email: str, password: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    init_db(db_path)
    clean_email = email.strip().lower()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, email, password_hash, created_at FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
    if not row or not _verify_password(password, row["password_hash"]):
        return None
    return {"id": int(row["id"]), "email": row["email"], "created_at": row["created_at"]}


def _extract_ingredients(item: dict[str, Any]) -> str:
    for key in ("ingredients", "ingredient_list", "ingredients_text", "raw_ingredients"):
        val = item.get(key)
        if isinstance(val, list):
            return ", ".join(str(x).strip() for x in val if str(x).strip())
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _extract_product_name(item: dict[str, Any], index: int) -> str:
    for key in ("product_name", "name", "title"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return f"Product {index + 1}"


def upsert_and_scan_product(
    item: dict[str, Any],
    index: int = 0,
    db_path: Path = DB_PATH,
    skip_if_unchanged: bool = True,
) -> dict[str, Any]:
    init_db(db_path)
    now_iso = datetime.now(timezone.utc).isoformat()
    raw_ext = item.get("external_id") or item.get("sample_id") or item.get("id")
    external_id = str(raw_ext).strip() if raw_ext else None
    product_name = _extract_product_name(item, index)
    ingredients = _extract_ingredients(item)
    raw_image = item.get("image_url")
    image_url = raw_image.strip() if isinstance(raw_image, str) and raw_image.strip() else None
    raw_user_id = item.get("user_id")
    user_id = int(raw_user_id) if raw_user_id is not None else None

    scan_result = scan_ingredients(ingredients)
    language = str(item.get("language") or scan_result.get("language") or "HE").upper()
    has_allergens = bool(scan_result.get("has_allergens", False))
    detected_allergens = list(scan_result.get("detected_allergens", []))
    matched_terms = dict(scan_result.get("matched_terms", {}))

    with get_connection(db_path) as conn:
        product_id: int | None = None
        if external_id:
            conn.execute(
                """
                INSERT INTO products (external_id, product_name, language, ingredients, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(external_id) DO UPDATE SET
                    product_name = excluded.product_name,
                    language = excluded.language,
                    ingredients = excluded.ingredients
                """,
                (external_id, product_name, language, ingredients, now_iso),
            )
            row = conn.execute(
                "SELECT id FROM products WHERE external_id = ?",
                (external_id,),
            ).fetchone()
            product_id = int(row["id"]) if row else None

            if skip_if_unchanged:
                last_log = conn.execute(
                    """
                    SELECT scan_id, product_id, external_id, product_name, language, ingredients,
                           has_allergens, detected_allergens_json, matched_terms_json,
                           image_url, user_id, scanned_at
                    FROM scan_logs
                    WHERE external_id = ?
                    ORDER BY scan_id DESC
                    LIMIT 1
                    """,
                    (external_id,),
                ).fetchone()
                if (
                    last_log
                    and last_log["ingredients"] == ingredients
                    and last_log["product_name"] == product_name
                    and last_log["image_url"] == image_url
                    and last_log["user_id"] == user_id
                ):
                    return {
                        "scan_id": int(last_log["scan_id"]),
                        "product_id": last_log["product_id"],
                        "external_id": last_log["external_id"],
                        "product_name": last_log["product_name"],
                        "language": last_log["language"],
                        "ingredients": last_log["ingredients"],
                        "has_allergens": bool(last_log["has_allergens"]),
                        "detected_allergens": json.loads(last_log["detected_allergens_json"] or "[]"),
                        "matched_terms": json.loads(last_log["matched_terms_json"] or "{}"),
                        "image_url": last_log["image_url"],
                        "user_id": last_log["user_id"],
                        "scanned_at": last_log["scanned_at"],
                    }

        cur = conn.execute(
            """
            INSERT INTO scan_logs (
                product_id, external_id, product_name, language, ingredients,
                has_allergens, detected_allergens_json, matched_terms_json,
                image_url, user_id, scanned_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id,
                external_id,
                product_name,
                language,
                ingredients,
                1 if has_allergens else 0,
                json.dumps(detected_allergens, ensure_ascii=False),
                json.dumps(matched_terms, ensure_ascii=False),
                image_url,
                user_id,
                now_iso,
            ),
        )
        conn.commit()
        scan_id = int(cur.lastrowid)

    return {
        "scan_id": scan_id,
        "product_id": product_id,
        "external_id": external_id,
        "product_name": product_name,
        "language": language,
        "ingredients": ingredients,
        "has_allergens": has_allergens,
        "detected_allergens": detected_allergens,
        "matched_terms": matched_terms,
        "image_url": image_url,
        "user_id": user_id,
        "scanned_at": now_iso,
    }


def seed_pilot_products(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    return [upsert_and_scan_product(item, idx, db_path=db_path) for idx, item in enumerate(PILOT_PRODUCTS)]


def load_products_file(file_path: Path, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    raw_data = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if isinstance(raw_data, dict):
        items = raw_data.get("products") or raw_data.get("items") or []
    elif isinstance(raw_data, list):
        items = raw_data
    else:
        items = []

    results: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if isinstance(item, dict):
            results.append(upsert_and_scan_product(item, idx, db_path=db_path))
    return results


def fetch_recent_scans(limit: int = 20, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                scan_id, product_id, external_id, product_name, language, ingredients,
                has_allergens, detected_allergens_json, matched_terms_json,
                image_url, user_id, scanned_at
            FROM scan_logs
            ORDER BY scan_id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    output: list[dict[str, Any]] = []
    for r in rows:
        output.append(
            {
                "scan_id": r["scan_id"],
                "product_id": r["product_id"],
                "external_id": r["external_id"],
                "product_name": r["product_name"],
                "language": r["language"],
                "ingredients": r["ingredients"],
                "has_allergens": bool(r["has_allergens"]),
                "detected_allergens": json.loads(r["detected_allergens_json"] or "[]"),
                "matched_terms": json.loads(r["matched_terms_json"] or "{}"),
                "image_url": r["image_url"],
                "user_id": r["user_id"],
                "scanned_at": r["scanned_at"],
            }
        )
    return output


def get_scan_stats(db_path: Path = DB_PATH) -> dict[str, Any]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT has_allergens, detected_allergens_json FROM scan_logs").fetchall()

    total_scans = len(rows)
    allergen_scans = 0
    safe_scans = 0
    by_allergen: dict[str, int] = {"MILK": 0, "PEANUT": 0, "SESAME": 0, "GLUTEN": 0}

    for r in rows:
        detected = json.loads(r["detected_allergens_json"] or "[]")
        if r["has_allergens"] or detected:
            allergen_scans += 1
            for code in detected:
                code_up = str(code).upper()
                by_allergen[code_up] = by_allergen.get(code_up, 0) + 1
        else:
            safe_scans += 1

    return {
        "total_scans": total_scans,
        "allergen_scans": allergen_scans,
        "safe_scans": safe_scans,
        "by_allergen": by_allergen,
    }