import unittest
from src.scanner import scan_ingredients


class TestScanner(unittest.TestCase):
    def test_hebrew_milk_and_sesame(self):
        res = scan_ingredients("מים, אבקת חלב רזה, טחינה גולמית, מלח.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("MILK", res["detected_allergens"])
        self.assertIn("SESAME", res["detected_allergens"])

    def test_hebrew_casein_and_tahini(self):
        res = scan_ingredients("קמח חיטה, קזאין, שמן שומשום, סוכר.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("MILK", res["detected_allergens"])
        self.assertIn("SESAME", res["detected_allergens"])

    def test_english_peanut_and_whey(self):
        res = scan_ingredients("Wheat flour, roasted peanuts, whey powder, sugar.")
        self.assertTrue(res["has_allergens"])
        self.assertIn("PEANUT", res["detected_allergens"])
        self.assertIn("MILK", res["detected_allergens"])

    def test_safe_product(self):
        res = scan_ingredients("קמח שיבולת שועל מלא, שמן זית, מים, רוזמרין.")
        self.assertFalse(res["has_allergens"])
        self.assertEqual(res["detected_allergens"], [])


if __name__ == "__main__":
    unittest.main()