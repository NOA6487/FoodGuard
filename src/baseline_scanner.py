import json
import re
from datetime import datetime, timezone
from pathlib import Path

# מילון מונחים ונגזרות ראשוני לפי אלרגן
ALLERGEN_DICTIONARY = {
    "MILK": [
        "חלב",
        "מי גבינה",
        "קזאינט",
        "קזאין",
        "לקטוז",
        "milk",
        "whey",
        "casein",
        "caseinate",
        "lactose",
    ],
    "PEANUT": [
        "בוטנים",
        "בוטן",
        "חמאת בוטנים",
        "peanut",
        "peanuts",
        "peanut butter",
    ],
    "SESAME": [
        "שומשום",
        "טחינה",
        "חלווה",
        "sesame",
        "tahini",
        "halva",
    ],
}


def normalize_text(text: str) -> str:
    """נירמול טקסט: אותיות קטנות וניקוי סימני פיסוק מיותרים."""
    text = text.lower()
    text = re.sub(r"[^\w\s\u0590-\u05FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def scan_ingredients(raw_text: str) -> dict[str, list[str]]:
    """סריקת רשימת רכיבים והחזרת מילון של אלרגנים שזוהו והמונחים שהתאימו."""
    normalized = f" {normalize_text(raw_text)} "
    detected: dict[str, list[str]] = {}

    for allergen, terms in ALLERGEN_DICTIONARY.items():
        matched_terms = []
        for term in terms:
            norm_term = normalize_text(term)
            if f" {norm_term} " in normalized:
                matched_terms.append(term)
        if matched_terms:
            detected[allergen] = matched_terms

    return detected


def main() -> None:
    samples_path = Path("data/pilot_samples.json")
    results_path = Path("data/scan_results.json")

    with samples_path.open("r", encoding="utf-8") as f:
        samples = json.load(f)

    results = []

    for item in samples:
        findings = scan_ingredients(item["raw_text"])
        detected_allergens = list(findings.keys())

        print(f"[{item['sample_id']}] {item['product_name']} ({item['language']})")
        if findings:
            for allergen, terms in findings.items():
                print(f"   -> זוהה {allergen}: {', '.join(terms)}")
        else:
            print("   -> לא זוהו אלרגנים")

        results.append(
            {
                "sample_id": item["sample_id"],
                "product_name": item["product_name"],
                "language": item["language"],
                "has_allergens": bool(findings),
                "detected_allergens": detected_allergens,
                "matched_terms": findings,
                "scanned_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    results_path.parent.mkdir(parents=True, exist_ok=True)
    with results_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\nהתוצאות נשמרו לקובץ: {results_path}")


if __name__ == "__main__":
    main()