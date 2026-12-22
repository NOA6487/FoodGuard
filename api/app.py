from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from db.database import (
    PILOT_PRODUCTS,
    authenticate_user,
    create_user,
    fetch_recent_scans,
    get_scan_stats,
    init_db,
    load_products_file,
    upsert_and_scan_product,
)
from src.scanner import scan_ingredients

BASE_DIR = Path(__file__).resolve().parent.parent
UI_PATH = BASE_DIR / "ui" / "index.html"
EXTRA_PRODUCTS_PATH = BASE_DIR / "data" / "extra_products.json"

app = FastAPI(title="FoodGuard Allergen Scanner API")


class AuthRequest(BaseModel):
    email: str
    password: str


class ScanRequest(BaseModel):
    product_name: str = "מוצר ללא שם"
    ingredients: str
    image_url: str | None = None
    user_id: int | None = None
    save_to_db: bool = True
    external_id: str | None = None
    language: str | None = None


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    existing = fetch_recent_scans(limit=1)
    if not existing:
        for idx, item in enumerate(PILOT_PRODUCTS):
            upsert_and_scan_product(item, idx)
        if EXTRA_PRODUCTS_PATH.exists():
            load_products_file(EXTRA_PRODUCTS_PATH)


@app.get("/")
def serve_ui() -> FileResponse:
    if not UI_PATH.exists():
        raise HTTPException(status_code=404, detail="UI file not found")
    return FileResponse(UI_PATH)


@app.post("/api/auth/register")
def api_register(payload: AuthRequest) -> dict[str, Any]:
    try:
        user = create_user(payload.email, payload.password)
        return {"ok": True, "user": user}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/auth/login")
def api_login(payload: AuthRequest) -> dict[str, Any]:
    user = authenticate_user(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="אימייל או סיסמה שגויים")
    return {"ok": True, "user": user}


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    return get_scan_stats()


@app.post("/api/scan")
def api_scan(payload: ScanRequest) -> dict[str, Any]:
    result = scan_ingredients(payload.ingredients)
    clean_image_url = (
        payload.image_url.strip()
        if isinstance(payload.image_url, str) and payload.image_url.strip()
        else None
    )

    record: dict[str, Any] = {
        "product_name": payload.product_name.strip() or "מוצר ללא שם",
        "ingredients": payload.ingredients.strip(),
        "image_url": clean_image_url,
        "user_id": payload.user_id,
        "language": (payload.language or result.get("language") or "HE").upper(),
        "has_allergens": bool(result.get("has_allergens", False)),
        "detected_allergens": list(result.get("detected_allergens", [])),
        "matched_terms": dict(result.get("matched_terms", {})),
    }
    if payload.save_to_db:
        saved = upsert_and_scan_product(
            {
                "external_id": payload.external_id,
                "product_name": record["product_name"],
                "ingredients": record["ingredients"],
                "image_url": clean_image_url,
                "user_id": payload.user_id,
                "language": record["language"],
            },
            skip_if_unchanged=False,
        )
        record["scan_id"] = saved["scan_id"]
        record["product_id"] = saved["product_id"]
        record["image_url"] = saved.get("image_url") or clean_image_url
        record["user_id"] = saved.get("user_id")
        record["scanned_at"] = saved["scanned_at"]
    return record


@app.get("/api/scans")
def api_get_scans(
    limit: int = Query(default=40, ge=1, le=200),
    allergen: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
) -> dict[str, Any]:
    scans = fetch_recent_scans(limit=limit)
    allergen_clean = allergen.strip().upper() if allergen else ""
    query_clean = q.strip().lower() if q else ""

    filtered: list[dict[str, Any]] = []
    for item in scans:
        if user_id is not None and item.get("user_id") != user_id:
            continue

        detected = [str(a).upper() for a in item.get("detected_allergens", [])]
        if allergen_clean and allergen_clean != "ALL":
            if allergen_clean == "SAFE":
                if detected:
                    continue
            elif allergen_clean not in detected:
                continue

        if query_clean:
            haystack = " ".join(
                [
                    str(item.get("product_name", "")),
                    str(item.get("ingredients", "")),
                    " ".join(detected),
                ]
            ).lower()
            if query_clean not in haystack:
                continue

        filtered.append(item)

    return {"count": len(filtered), "scans": filtered}