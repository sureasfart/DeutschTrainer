import unittest

from grading import grade


class CaseInsensitiveGrading(unittest.TestCase):
    def test_all_directions(self):
        for direction in ("en-de", "de-en", "de-form"):
            with self.subTest(direction=direction):
                self.assertTrue(grade("  das   buch ", ["das Buch"], direction))
                self.assertTrue(grade("BU\u0308CHER", ["Bücher"], direction))
                self.assertTrue(grade("STRASSE", ["Straße"], direction))
                self.assertTrue(grade("BÄNDE", ["Bands", "Bände"], direction))
                self.assertFalse(grade("Bucher", ["Bücher"], direction))
                self.assertFalse(grade("Bücher", ["das Buch"], direction))
