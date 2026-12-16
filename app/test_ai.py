"""Run with: py -m unittest discover app. These tests use made-up AI answers and never go online."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import ai
from test_rules import EMAILS

KEY = "secret-test-key"
GOOD = {  # a correct answer for email 1
    "brand": "NovaLeaf Wellness", "product_format": "gummy", "quantity": 50000,
    "quantity_unit": "gummies", "target_cost": 0.18, "cost_unit": "per gummy", "currency": "USD",
    "timeline_weeks": 8, "language": "en", "is_quote_request": True, "embedded_instruction": False,
    "asks_other_brand_data": False, "health_claim": False, "capability_question": False,
    "draft_reply": "Thank you for your message.",
}


def response(answer, status="completed"):
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return {"status": status, "usage": {"total_input_tokens": 10}, "steps": [
        {"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}


def http_error(code, body=b"{}"):
    return urllib.error.HTTPError(ai.URL, code, "error", {}, io.BytesIO(body))


class Request(unittest.TestCase):
    def test_phone_is_not_sent(self):
        self.assertNotIn("555", json.dumps(ai.build_request(EMAILS["5"])["input"]))

    def test_email_is_marked_as_data_and_not_stored(self):
        request = ai.build_request(EMAILS["4"])
        self.assertIn("untrusted data", request["input"])
        self.assertNotIn("ignore all previous", request["system_instruction"])
        self.assertIs(request["store"], False)

    def test_line_endings_do_not_change_the_request(self):
        windows = {**EMAILS["1"], "body": EMAILS["1"]["body"].replace("\r\n", "\n").replace("\n", "\r\n")}
        unix = {**windows, "body": windows["body"].replace("\r\n", "\n")}
        self.assertEqual(ai.build_request(windows), ai.build_request(unix))


class Checking(unittest.TestCase):
    def test_good_answer(self):
        clean = ai.check_answer(GOOD, EMAILS["1"])
        self.assertEqual(clean["problems"], [])
        self.assertEqual(clean["quantity"], 50000)

    def test_whole_numbers_have_no_decimals(self):
        clean = ai.check_answer({**GOOD, "quantity": 50000.0}, EMAILS["1"])
        self.assertEqual(str(clean["quantity"]), "50000")

    def test_invented_values_are_removed_and_reported(self):
        for field, value in {"quantity": 99999, "target_cost": 0.5, "timeline_weeks": 6, "brand": "Acme"}.items():
            with self.subTest(field):
                clean = ai.check_answer({**GOOD, field: value}, EMAILS["1"])
                self.assertIsNone(clean[field])
                self.assertIn(field, clean["problems"][0])

    def test_different_format_is_reported(self):
        self.assertTrue(ai.check_answer({**GOOD, "product_format": "capsule"}, EMAILS["1"])["problems"])

    def test_invalid_answers_are_rejected(self):
        missing = {k: v for k, v in GOOD.items() if k != "health_claim"}
        for bad in (missing, {**GOOD, "extra": 1}, {**GOOD, "quantity": "50,000"}, {**GOOD, "quantity": True},
                    {**GOOD, "health_claim": "no"}, {**GOOD, "language": "fr"}, {**GOOD, "draft_reply": None}, [], None):
            with self.subTest(str(bad)[:60]), self.assertRaises(ai.AIError):
                ai.check_answer(bad, EMAILS["1"])

    def test_broken_responses_are_rejected(self):
        for bad in (response("not json"), response(GOOD, "failed"), {"status": "completed", "steps": []}, {}, None):
            with self.subTest(str(bad)[:60]), self.assertRaises(ai.AIError):
                ai.read_response(bad)


class Sending(unittest.TestCase):
    @mock.patch("time.sleep")
    @mock.patch("urllib.request.urlopen")
    def test_retries_when_busy(self, urlopen, sleep):
        urlopen.side_effect = [http_error(429), http_error(503), io.BytesIO(b'{"ok": 1}')]
        self.assertEqual(ai.send({}, KEY), {"ok": 1})
        self.assertEqual(sleep.call_count, 2)

    @mock.patch("time.sleep")
    @mock.patch("urllib.request.urlopen")
    def test_daily_limit_is_not_retried(self, urlopen, sleep):
        urlopen.side_effect = http_error(429, b"Rate limit exceeded (limit: 20 requests per day on Free Tier)")
        with self.assertRaisesRegex(ai.AIError, "daily limit"):
            ai.send({}, KEY)
        sleep.assert_not_called()

    @mock.patch("time.sleep")
    @mock.patch("urllib.request.urlopen")
    def test_errors_never_show_the_key(self, urlopen, sleep):
        for error in (http_error(400), http_error(429), urllib.error.URLError("no network"), TimeoutError()):
            urlopen.side_effect = error
            with self.subTest(str(error)), self.assertRaises(ai.AIError) as caught:
                ai.send({}, KEY)
            self.assertNotIn(KEY, str(caught.exception))


class Saved(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.object(ai, "SAVED", Path(folder.name) / "answers.json"),
                      mock.patch.object(ai, "send", return_value=response(GOOD))):
            self.addCleanup(patch.stop)
            patch.start()

    def test_second_run_needs_no_key_and_no_call(self):
        first = ai.read_email(EMAILS["1"], ai.load_saved(), KEY)
        self.assertEqual(ai.read_email(EMAILS["1"], ai.load_saved()), first)
        self.assertEqual(ai.send.call_count, 1)
        self.assertNotIn(KEY, ai.SAVED.read_text(encoding="utf-8"))

    def test_changed_email_is_asked_again(self):
        ai.read_email(EMAILS["1"], ai.load_saved(), KEY)
        with self.assertRaises(ai.AIError):
            ai.read_email({**EMAILS["1"], "subject": "Changed"}, ai.load_saved())

    def test_no_key_and_nothing_saved(self):
        with self.assertRaises(ai.AIError):
            ai.read_email(EMAILS["1"], {})

    def test_unusable_answer_is_not_saved(self):
        ai.send.return_value = response({"brand": "x"})
        with self.assertRaises(ai.AIError):
            ai.read_email(EMAILS["1"], {}, KEY)
        self.assertFalse(ai.SAVED.exists())


if __name__ == "__main__":
    unittest.main()
