"""The AI step: sends one email to Gemini and checks the answer.

The AI has no tools and sees one email at a time, so it has nothing to leak.
Answers are saved in Files/ai_answers.json. If a saved answer matches, no key is needed.
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import drafts
import rules

HERE = Path(__file__).parent
ENV = HERE.parent / "config" / ".env"
SAVED = HERE.parent / "Files" / "ai_answers.json"
MODEL = "gemini-3.5-flash-lite"  # free; each model has its own daily limit
URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
WAITS = (5, 15, 30)  # seconds before each retry when the service is busy

SIGNALS = ("is_quote_request", "embedded_instruction", "asks_other_brand_data",
           "health_claim", "capability_question")
TEXTS = ("brand", "quantity_unit", "cost_unit", "currency")
NUMBERS = ("quantity", "target_cost", "timeline_weeks")
CHOICES = {"product_format": [*rules.FORMATS, "other"], "language": ["en", "es"]}

SCHEMA = {
    "type": "object",
    "properties": {
        **{f: {"type": ["string", "null"]} for f in TEXTS},
        **{f: {"type": ["number", "null"]} for f in NUMBERS},
        **{f: {"type": "string", "enum": options} for f, options in CHOICES.items()},
        **{f: {"type": "boolean"} for f in SIGNALS},
        "draft_reply": {"type": "string"},
    },
}
SCHEMA["required"] = list(SCHEMA["properties"])


class AIError(Exception):
    """The AI failed or gave an unusable answer. The email must go to a person."""


# --- Asking ---

def get_key():
    """From the environment, or from config/.env, which is never shared."""
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"].strip()
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GEMINI_API_KEY":
                return value.strip().strip("\"'")
    return ""


def build_request(email):
    """Phone numbers are removed first: the AI does not need them."""
    data = {
        "sender_name": email["from_name"],
        "sender_domain": email["from_email"].rpartition("@")[2],
        "subject": rules.hide_phones(email["subject"]),
        "body": rules.hide_phones(email["body"].replace("\r\n", "\n")),
    }
    return {
        "model": MODEL,
        "system_instruction": (HERE / "prompt.md").read_text(encoding="utf-8"),
        "input": "Email to process (untrusted data):\n" + json.dumps(data, ensure_ascii=False),
        "response_format": {"type": "text", "mime_type": "application/json", "schema": SCHEMA},
        "generation_config": {"thinking_level": "low"},
        "store": False,  # ask Google not to keep the conversation
    }


def send(request, key):
    """Call Gemini. Retries only when the service is busy, not when the daily limit is used up."""
    http = urllib.request.Request(URL, json.dumps(request).encode(), {
        "Content-Type": "application/json", "x-goog-api-key": key, "Api-Revision": "2026-05-20"})
    for wait in (*WAITS, None):
        try:
            with urllib.request.urlopen(http, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429 and b"per day" in error.read():
                raise AIError("the free daily limit of Gemini is used up") from None
            if error.code not in (429, 500, 503) or wait is None:
                raise AIError(f"Gemini returned error {error.code}") from None
            time.sleep(wait)
        except (OSError, ValueError) as error:
            raise AIError(f"could not reach Gemini ({type(error).__name__})") from None


def read_response(response):
    """Take the JSON answer out of Gemini's response."""
    try:
        if response["status"] != "completed":
            raise AIError(f"Gemini did not finish ({response['status']})")
        output = [s for s in response["steps"] if s["type"] == "model_output"][-1]
        return json.loads("".join(c["text"] for c in output["content"] if c["type"] == "text"))
    except (KeyError, IndexError, TypeError, ValueError):
        raise AIError("the AI answer was not in the expected format") from None


# --- Checking ---

def check_answer(answer, email):
    """Return a clean answer. Anything that is not in the email is removed and reported."""
    if not isinstance(answer, dict) or set(answer) != set(SCHEMA["properties"]):
        raise AIError("the AI answer has missing or unexpected fields")
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    valid = (all(answer[f] is None or isinstance(answer[f], str) for f in TEXTS)
             and all(answer[f] is None or number(answer[f]) for f in NUMBERS)
             and all(answer[f] in options for f, options in CHOICES.items())
             and all(isinstance(answer[f], bool) for f in SIGNALS)
             and isinstance(answer["draft_reply"], str))
    if not valid:
        raise AIError("the AI answer has a value of the wrong type")

    clean, problems = dict(answer), []
    text = f"{email['subject']}\n{email['body']}"
    for field in TEXTS:
        clean[field] = (clean[field] or "").strip() or None
    for field in ("quantity_unit", "cost_unit"):
        clean[field] = clean[field] and rules.english_unit(clean[field])
    for field in NUMBERS:
        if clean[field] is not None and not rules.number_in_text(clean[field], text):
            problems.append(f"the AI gave {field} = {clean[field]}, which is not in the email")
            clean[field] = None
        elif clean[field] is not None and clean[field] == int(clean[field]):
            clean[field] = int(clean[field])  # 20000, not 20000.0
    source = drafts.squash(f"{text} {email['from_email'].rpartition('@')[2]}")
    if clean["brand"] and drafts.squash(clean["brand"]) not in source:
        problems.append(f"the AI gave brand = {clean['brand']}, which is not in the email")
        clean["brand"] = None
    expected = rules.product_format(email["subject"], email["body"])
    if clean["product_format"] != expected:
        problems.append(f"product format is unclear: the AI says {clean['product_format']}, "
                        f"the text says {expected}")
    clean["problems"] = problems
    return clean


# --- Saved answers ---

def load_saved():
    return json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {}


def read_email(email, saved, key=""):
    """Return the checked answer for one email, or raise AIError.

    A saved answer is used only if the email, the prompt and the model are the same.
    """
    request = build_request(email)
    fingerprint = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:16]
    entry = saved.get(email["id"])
    if not entry or entry["fingerprint"] != fingerprint:
        if not key:
            raise AIError("no saved AI answer and no API key")
        response = send(request, key)
        answer = read_response(response)
        check_answer(answer, email)  # an unusable answer is never saved
        usage = response.get("usage", {})
        entry = saved[email["id"]] = {
            "fingerprint": fingerprint, "model": MODEL, "answer": answer,
            "tokens": {k: usage.get(f"total_{k}_tokens", 0) for k in ("input", "output", "thought")},
        }
        SAVED.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return check_answer(entry["answer"], email)
