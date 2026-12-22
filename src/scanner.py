import re
from typing import Any

ALLERGEN_DICTIONARY: dict[str, dict[str, list[str]]] = {
    "MILK": {
        "he": ["חלב", "חלבי", "חלבון חלב", "מי גבינה", "קזאין", "לקטוז", "חמאה", "שמנת", "גבינה"],
        "en": ["milk", "whey", "casein", "lactose", "butter", "cream", "cheese", "dairy"],
    },
    "PEANUT": {
        "he": ["בוטנים", "בוטן", "חמאת בוטנים", "שמן בוטנים"],
        "en": ["peanut", "peanuts", "peanut butter", "arachis"],
    },
    "SESAME": {
        "he": ["שומשום", "טחינה", "חלווה", "שמן שומשום"],
        "en": ["sesame", "sesame seeds", "tahini", "halva"],
    },
    "GLUTEN": {
        "he": ["גלוטן", "חיטה", "קמח חיטה", "שעורה", "לתת", "שיפון", "כוסמין"],
        "en": ["gluten", "wheat", "wheat flour", "barley", "malt", "rye", "spelt"],
    },
}


def detect_language(text: str) -> str:
    has_he = bool(re.search(r"[\u0590-\u05FF]", text))
    has_en = bool(re.search(r"[A-Za-z]", text))
    if has_he and has_en:
        return "MIXED"
    if has_he:
        return "HE"
    return "EN"


def normalize_text(text: str) -> str:
    cleaned = text.lower()
    cleaned = re.sub(r"[^\w\s\u0590-\u05FF]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def scan_ingredients(ingredients_text: str) -> dict[str, Any]:
    raw_text = ingredients_text or ""
    normalized = normalize_text(raw_text)
    language = detect_language(raw_text)

    if not normalized:
        return {
            "language": language,
            "has_allergens": False,
            "detected_allergens": [],
            "matched_terms": {},
        }

    detected: list[str] = []
    matched_terms: dict[str, list[str]] = {}

    for allergen_code, langs in ALLERGEN_DICTIONARY.items():
        terms = langs["he"] + langs["en"]
        hits: list[str] = []
        for term in terms:
            norm_term = normalize_text(term)
            pattern = rf"(?:^|\s){re.escape(norm_term)}(?:$|\s)"
            if re.search(pattern, normalized):
                if term not in hits:
                    hits.append(term)
        if hits:
            detected.append(allergen_code)
            matched_terms[allergen_code] = hits

    return {
        "language": language,
        "has_allergens": len(detected) > 0,
        "detected_allergens": detected,
        "matched_terms": matched_terms,
    }