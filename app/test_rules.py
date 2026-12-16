"""Run with: py -m unittest discover app"""
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import rules

TODAY = date(2026, 3, 16)
CSV = Path(__file__).parents[1] / "Files" / "SV_Interview2_AI_Sample_Emails_Ferney_Quintero.csv"
EMAILS = {e["id"]: e for e in rules.load_emails(CSV)}


class Numbers(unittest.TestCase):
    def test_both_number_styles(self):
        cases = {
            "50,000": "50000", "15.000": "15000", "1.000.000": "1000000",
            "0.18": "0.18", "0,20": "0.20", "2.50": "2.50", "0.125": "0.125",
            "1,234.56": "1234.56", "1.234,56": "1234.56", "8": "8",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(rules.parse_number(text), Decimal(expected))

    def test_spanish_email(self):
        body = EMAILS["6"]["body"]
        self.assertTrue(rules.number_in_text(15000, body))
        self.assertTrue(rules.number_in_text("0.20", body))
        self.assertFalse(rules.number_in_text(15, body))
        self.assertFalse(rules.number_in_text(20, body))

    def test_invented_number_is_rejected(self):
        self.assertFalse(rules.number_in_text(5000, EMAILS["7"]["body"]))

    def test_phone_digits_are_not_a_quantity(self):
        self.assertFalse(rules.number_in_text(555, EMAILS["5"]["body"]))
        self.assertTrue(rules.number_in_text(25000, EMAILS["5"]["body"]))


class Units(unittest.TestCase):
    def test_units_are_in_english(self):
        for text, expected in {"gomitas": "gummies", "per gomita": "per gummy", "por frasco": "per bottle",
                               "per gummy": "per gummy"}.items():
            with self.subTest(text):
                self.assertEqual(rules.english_unit(text), expected)


class Phones(unittest.TestCase):
    def test_phones_are_hidden(self):
        for phone in ("+1 555 0142", "(555) 123-4567", "555-0142", "+57 300 123 4567", "3001234567",
                      "300 123 45 67"):
            with self.subTest(phone):
                self.assertEqual(rules.hide_phones(f"Call {phone}."), "Call [phone removed].")

    def test_only_email_5_has_a_phone(self):
        changed = [i for i, e in EMAILS.items() if rules.hide_phones(e["body"]) != e["body"]]
        self.assertEqual(changed, ["5"])


class Overdue(unittest.TestCase):
    def test_packet_example(self):
        self.assertEqual(rules.business_days_since(date(2026, 3, 9), TODAY), 5)

    def test_all_12_emails(self):
        days = {i: rules.business_days_since(rules.parse_received(e["received"], TODAY), TODAY)
                for i, e in EMAILS.items()}
        self.assertEqual(days, {"1": 10, "2": 9, "3": 8, "4": 7, "5": 6, "6": 5, "7": 5,
                                "8": 4, "9": 3, "10": 2, "11": 1, "12": 1})

    def test_wrong_weekday_is_an_error(self):
        with self.assertRaises(ValueError):
            rules.parse_received("Tue 2 Mar, 9:14 am", TODAY)


class Duplicates(unittest.TestCase):
    def key(self, email_id):
        e = EMAILS[email_id]
        return rules.duplicate_key(e["from_email"], rules.product_format(e["subject"], e["body"]))

    def test_formats(self):
        formats = {i: rules.product_format(e["subject"], e["body"]) for i, e in EMAILS.items()}
        self.assertEqual(formats, {
            "1": "gummy", "2": "capsule", "3": "cream", "4": "gummy", "5": "powder", "6": "gummy",
            "7": "gummy", "8": "capsule", "9": "gummy", "10": "gummy", "11": "other", "12": "gummy"})

    def test_email_8_takes_its_format_from_the_subject(self):
        self.assertEqual(rules.find_formats(EMAILS["8"]["body"]), [])
        self.assertEqual(self.key("8"), self.key("2"))

    def test_email_8_is_the_only_duplicate(self):
        keys = [self.key(i) for i in EMAILS if i != "8" and self.key(i)]
        self.assertEqual(len(keys), len(set(keys)))

    def test_shared_domains_compare_the_full_address(self):
        self.assertNotEqual(rules.duplicate_key("a@gmail.com", "gummy"),
                            rules.duplicate_key("b@gmail.com", "gummy"))
        self.assertEqual(rules.duplicate_key("ann@acme.example", "gummy"),
                         rules.duplicate_key("bob@ACME.example", "gummy"))

    def test_unknown_format_is_never_linked(self):
        self.assertIsNone(rules.duplicate_key("a@acme.example", "other"))


if __name__ == "__main__":
    unittest.main()
