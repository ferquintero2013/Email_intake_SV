"""Run with: py -m unittest discover app. Uses the saved AI answers and never goes online."""
import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import ai
import drafts
import intake
from test_ai import GOOD
from test_rules import EMAILS, TODAY

OK, HUMAN, NOT_QUOTE = intake.OK, intake.HUMAN, intake.NOT_QUOTE


def run(emails=None, saved=None, today=TODAY):
    rows, log = intake.process(emails or list(EMAILS.values()),
                               ai.load_saved() if saved is None else saved, "", today)
    return {r["id"]: r for r in rows}, {e["id"]: e for e in log}


class TwelveEmails(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.log = run()

    def column(self, name):
        return {i: r[name] for i, r in self.rows.items()}

    def test_one_row_and_one_log_line_per_email(self):
        self.assertEqual(list(self.rows), list(EMAILS))
        self.assertEqual(list(self.log), list(EMAILS))

    def test_status(self):
        self.assertEqual(self.column("status"), {
            "1": OK, "2": HUMAN, "3": HUMAN, "4": HUMAN, "5": OK, "6": OK, "7": HUMAN, "8": HUMAN,
            "9": HUMAN, "10": OK, "11": NOT_QUOTE, "12": HUMAN})

    def test_follow_up_flag(self):
        self.assertEqual([i for i, f in self.column("follow_up_flag").items() if f == "Y"],
                         ["1", "2", "3", "4", "5", "6", "7"])

    def test_details(self):
        fields = ("brand", "product_format", "quantity", "quantity_unit", "target_cost",
                  "cost_unit", "currency", "timeline_weeks")
        expected = {
            "1": ("NovaLeaf Wellness", "gummy", 50000, "gummies", 0.18, "per gummy", "USD", 8),
            "2": ("Alder & Oak", "capsule", 20000, "capsules", 0.09, "per capsule", "USD", 10),
            "3": ("Brightleaf Beauty", "cream", 10000, "jars", 1.2, "per jar", "USD", 12),
            "4": ("Summit Roots", "gummy", 30000, "gummies", 0.14, "per gummy", "USD", 9),
            "5": ("Green Trail Nutrition", "powder", 25000, "sticks", 0.4, "per stick", "USD", 12),
            "6": ("Vida Natural Co.", "gummy", 15000, "gummies", 0.2, "per gummy", "USD", 10),
            "7": ("PureFlora", "gummy", None, None, 0.25, "per gummy", "USD", None),
            "8": ("Alder & Oak", "capsule", None, None, None, None, None, 8),
            "9": ("Restwell Brands", "gummy", 40000, "gummies", 0.17, "per gummy", "USD", None),
            "10": ("Trailmix Labs", "gummy", 5000, "bottles", 2.5, "per bottle", "USD", 8),
            "11": (None,) * 8,
            "12": ("CalmWell Health", "gummy", 10000, "units", 0.3, "per unit", "USD", 8),
        }
        for i, values in expected.items():
            with self.subTest(i):
                self.assertEqual(tuple(self.rows[i][f] for f in fields), values)

    def test_email_8_is_linked_and_row_2_keeps_its_timeline(self):
        self.assertEqual([i for i, v in self.column("linked_to").items() if v], ["8"])
        self.assertEqual(self.rows["8"]["linked_to"], "2")
        for i in ("2", "8"):
            self.assertIn("timeline 10 → 8 weeks", self.rows[i]["reason"])

    def test_one_draft_per_customer_and_none_for_phishing(self):
        self.assertEqual([i for i, d in self.column("draft_reply").items() if not d], ["2", "11"])
        self.assertNotIn("please send us", self.rows["8"]["draft_reply"])

    def test_every_draft_is_safe(self):
        for i, draft in self.column("draft_reply").items():
            if draft:
                with self.subTest(i):
                    self.assertEqual(drafts.check_draft(draft), [])
                    self.assertNotRegex(draft, r"\d")

    def test_security_warnings_come_first_in_both_files(self):
        for texts in (self.column("reason"), {i: e["why"] for i, e in self.log.items()}):
            self.assertEqual([i for i, t in texts.items() if t.startswith("SECURITY WARNING")], ["4", "11"])
        self.assertNotIn("SECURITY", self.rows["4"]["draft_reply"])

    def test_blocked_draft_is_in_the_log(self):
        self.assertIn("blocked", self.log["6"]["draft"])


class OtherCases(unittest.TestCase):
    def test_ai_failure_goes_to_a_person_with_the_reason(self):
        rows, log = run([EMAILS["1"]], saved={})
        self.assertEqual(rows["1"]["status"], HUMAN)
        self.assertIn("AI step failed", rows["1"]["reason"])
        self.assertIsNone(rows["1"]["draft_reply"])
        self.assertIn("could not process", log["1"]["what_happened"])

    def test_draft_naming_another_client_is_blocked(self):
        emails = [EMAILS["1"], EMAILS["5"]]
        answer = {**ai.check_answer(GOOD, EMAILS["1"]),
                  "draft_reply": "Thank you. This is similar to the Green Trail project."}
        with mock.patch.object(ai, "read_email", return_value=answer):
            rows, log = run(emails)
        self.assertIn("other brand", log["1"]["draft"])
        self.assertNotIn("Green Trail", rows["1"]["draft_reply"])

    def test_unreadable_date_is_flagged(self):
        self.assertEqual(intake.follow_up({"received": "yesterday"}, TODAY)[0], "Y")

    def test_another_day_changes_the_flag(self):
        rows, _ = run(today=date(2026, 3, 17))
        self.assertEqual(rows["8"]["follow_up_flag"], "Y")

    def test_cells_are_safe_to_open_and_have_no_phones(self):
        self.assertEqual(intake.safe_cell("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(intake.safe_cell("Call +1 555 0142"), "Call [phone removed]")
        self.assertEqual(intake.safe_cell(0.18), 0.18)

    def test_two_runs_give_the_same_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path, versions = Path(folder) / "results.csv", []
            for _ in range(2):
                intake.write_csv(path, intake.RESULT_COLUMNS, run()[0].values())
                versions.append(path.read_bytes())
            self.assertEqual(versions[0], versions[1])
            with open(path, encoding="utf-8-sig", newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 12)


if __name__ == "__main__":
    unittest.main()
