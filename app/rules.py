"""Plain rules for the quote inbox. No AI here: same input, same answer, every time."""
import csv
import re
from datetime import date, datetime, timedelta
from decimal import Decimal

OVERDUE_AFTER = 5  # business days

# Order does not matter: the format mentioned first in the text wins.
FORMATS = {
    "gummy": r"gumm(?:y|ies)|gomitas?",
    "capsule": r"capsules?|c[aá]psulas?",
    "softgel": r"soft ?gels?",
    "powder": r"powders?|stick packs?|polvos?",
    "cream": r"creams?|cremas?",
}

# Many unrelated people share these domains, so there we compare the full address.
SHARED_DOMAINS = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com"}

# "+1 555 0142", "(555) 123-4567", "555-0142", "3001234567", "300 123 45 67"
PHONE = re.compile(
    r"\+\d(?:(?:[ .-]|\) ?| ?\()?\d){6,14}"
    r"|(?<!\d)\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)"
    r"|(?<![\d.,])\d{3}([ .-])\d{3}\1\d{2}\1\d{2}(?!\d)"
    r"|(?<![\d.,])\d{3}[ -]\d{4}(?!\d)"
)
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


# --- Reading the emails ---

def load_emails(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_received(text, today):
    """'Mon 2 Mar, 9:14 am' has no year: use the latest one that is not in the future."""
    for year in (today.year, today.year - 1):
        day = datetime.strptime(f"{text} {year}", "%a %d %b, %I:%M %p %Y").date()
        if day <= today:
            break
    if day.strftime("%a").lower() != text[:3].lower():
        raise ValueError(f"'{text}' is not a {text[:3]} in {year}")
    return day


# --- Overdue rule ---

def business_days_since(received, today):
    """Monday to Friday only. The arrival day does not count; today does."""
    days = (today - received).days
    return sum((received + timedelta(d)).weekday() < 5 for d in range(1, days + 1))


def is_overdue(received, today):
    return business_days_since(received, today) >= OVERDUE_AFTER


# --- Numbers ---

def parse_number(text):
    """Read US and Spanish styles: '50,000', '15.000', '0.18' and '0,20'."""
    text = text.strip()
    if not NUMBER.fullmatch(text):
        raise ValueError(f"not a number: {text!r}")
    marks = [c for c in text if c in ".,"]
    if not marks:
        return Decimal(text)
    last = marks[-1]
    whole, _, end = text.rpartition(last)
    if len(set(marks)) == 2:      # 1,234.56 or 1.234,56: the last mark is the decimal one
        is_decimal = True
    elif len(marks) > 1:          # 1.000.000: a repeated mark can only be thousands
        is_decimal = False
    else:                         # 15.000 is thousands; 0,20 and 0.125 are decimals
        is_decimal = len(end) != 3 or whole.strip("0") == ""
    whole = re.sub(r"[.,]", "", whole)
    return Decimal(f"{whole}.{end}" if is_decimal else whole + end)


def number_in_text(value, text):
    """True if the email really contains this number. Phone numbers do not count."""
    found = {parse_number(n) for n in NUMBER.findall(hide_phones(text))}
    return Decimal(str(value)) in found


# --- Units ---

UNITS = {"gomitas": "gummies", "gomita": "gummy", "capsulas": "capsules", "cápsulas": "capsules",
         "capsula": "capsule", "cápsula": "capsule", "frascos": "bottles", "frasco": "bottle",
         "sobres": "sachets", "sobre": "sachet", "unidades": "units", "unidad": "unit", "por": "per"}


def english_unit(text):
    """'por gomita' -> 'per gummy'. The AI sometimes leaves units in Spanish."""
    return " ".join(UNITS.get(word.lower(), word) for word in text.split())


# --- Privacy ---

def hide_phones(text):
    return PHONE.sub("[phone removed]", text)


# --- Duplicates ---

def find_formats(text):
    """Every product format named in the text, in the order it appears."""
    hits = []
    for name, pattern in FORMATS.items():
        match = re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE)
        if match:
            hits.append((match.start(), name))
    return [name for _, name in sorted(hits)]


def product_format(subject, body):
    """Use the body. If it names no format, use the subject."""
    found = find_formats(body) or find_formats(subject)
    return found[0] if found else "other"


def sender_key(email):
    email = email.strip().lower()
    domain = email.rpartition("@")[2]
    return email if domain in SHARED_DOMAINS else domain


def duplicate_key(email, fmt):
    """Same key = same request. An unknown format gets no key, so it is never auto-linked."""
    return None if fmt == "other" else (sender_key(email), fmt)
