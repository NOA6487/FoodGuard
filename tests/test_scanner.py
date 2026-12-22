from pathlib import Path
import sys
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.scanner import scan_ingredients


class TestScanner(unittest.TestCase):
    def test_hebrew_milk_and_sesame(self):
        res = scan_ingredients("מים, אבקת חלב רזה, טחינה גולמית, מלח.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("MILK", res["detected_allergens"])
        self.assertIn("SESAME", res["detected_allergens"])

    def test_hebrew_casein_and_tahini(self):
        res = scan_ingredients("סוכר, קזאין, שמן שומשום, מלח.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("MILK", res["detected_allergens"])
        self.assertIn("SESAME", res["detected_allergens"])

    def test_english_peanut_and_whey(self):
        res = scan_ingredients("Oats, roasted peanuts, whey powder, sugar.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("PEANUT", res["detected_allergens"])
        self.assertIn("MILK", res["detected_allergens"])

    def test_gluten_hebrew_and_english(self):
        res = scan_ingredients("קמח חיטה, לתת שעורה, barley, מים.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("GLUTEN", res["detected_allergens"])

    def test_punctuation_and_parentheses(self):
        res = scan_ingredients("סוכר, אגוזי לוז, (חלב מלא, חמאת בוטנים!), מלח.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("MILK", res["detected_allergens"])
        self.assertIn("PEANUT", res["detected_allergens"])

    def test_safe_product(self):
        res = scan_ingredients("קמח אורז מלא, שמן זית, מים, רוזמרין.")
        self.assertFalse(res["has_allergens"])
        self.assertEqual(res["detected_allergens"], [])

    def test_empty_input(self):
        res = scan_ingredients("   ")
        self.assertFalse(res["has_allergens"])
        self.assertEqual(res["detected_allergens"], [])


if __name__ == "__main__":
    unittest.main()