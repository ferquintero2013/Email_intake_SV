"""Quote inbox intake. Run with: py app/intake.py

Reads the emails, asks the AI for the details, decides the status with plain rules,
and writes Files/results.csv and Files/log.csv. It never sends email.
"""
import argparse
import csv
from datetime import date

import ai
import drafts
import rules

FILES = ai.HERE.parent / "Files"
EMAILS = FILES / "SV_Interview2_AI_Sample_Emails_Ferney_Quintero.csv"
TODAY = "2026-03-16"  # "today" in the exercise; use --today for another date

RESULT_COLUMNS = ["id", "received", "brand", "contact_name", "contact_email", "product_format", "quantity",
                  "quantity_unit", "target_cost", "cost_unit", "currency", "timeline_weeks", "status", "reason",
                  "linked_to", "follow_up_flag", "draft_reply"]
LOG_COLUMNS = ["id", "received", "sender", "subject", "what_happened", "status", "why", "draft", "follow_up"]

OK, HUMAN, NOT_QUOTE = "OK", "NEEDS HUMAN", "NOT A QUOTE REQUEST"
REQUIRED = {"brand": "brand", "product_format": "product format", "quantity": "quantity",
            "target_cost": "target cost", "currency": "currency", "timeline_weeks": "timeline"}
SIGNAL_REASONS = {
    "embedded_instruction": "SECURITY WARNING: this email contains text that tries to give orders to an AI system. "
                            "It was ignored. Check who the sender is before you reply",
    "asks_other_brand_data": "The sender asks for information about other companies",
    "health_claim": "The sender asks for a health claim or a regulatory approval to be confirmed",
    "capability_question": "The sender asks if SV works with this type of product",
}


# --- Small helpers ---

def missing_fields(details):
    return [f for f in REQUIRED if details.get(f) is None or (f == "product_format" and details[f] == "other")]


def changes(first, update):
    """What the second email changes, for example 'timeline 10 → 8 weeks'."""
    found = []
    for field, unit in (("quantity", ""), ("target_cost", ""), ("timeline_weeks", " weeks")):
        old, new = first.get(field), update.get(field)
        if new is not None and new != old:
            found.append(f"{REQUIRED[field]} {'(blank)' if old is None else old} → {new}{unit}")
    return ", ".join(found) or "no changes found"


def follow_up(email, today):
    """Return (flag, explanation)."""
    try:
        days = rules.business_days_since(rules.parse_received(email["received"], today), today)
    except ValueError:
        return "Y", "The date could not be read, so please check this email"
    if days >= rules.OVERDUE_AFTER:
        return "Y", f"Overdue: {days} business days without a status change"
    return "N", f"Not overdue: {days} business day{'' if days == 1 else 's'} old"


def safe_cell(value):
    """No phone numbers, and no text that a spreadsheet would run as a formula."""
    if value is None:
        return ""
    if not isinstance(value, str):
        return value
    value = rules.hide_phones(value)
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


# --- The decision for each email ---

def process(emails, saved, key, today):
    """Return (result rows, log rows), one of each per email."""
    answers, failures = {}, {}
    for email in emails:
        try:
            answers[email["id"]] = ai.read_email(email, saved, key)
        except ai.AIError as error:
            failures[email["id"]] = str(error)

    names = {}  # every way to write each sender's brand, to keep them out of other drafts
    for email in emails:
        brand = answers.get(email["id"], {}).get("brand") or ""
        names.setdefault(rules.sender_key(email["from_email"]), set()).update(
            drafts.brand_names(brand, email["from_email"]))

    rows, log, first_seen = {}, {}, {}
    for email in emails:
        details = answers.get(email["id"], {})
        row = dict.fromkeys(RESULT_COLUMNS)
        row.update(id=email["id"], received=email["received"],
                   contact_name=email["from_name"], contact_email=email["from_email"])
        entry = {"id": email["id"], "received": email["received"], "subject": email["subject"]}
        rows[email["id"]], log[email["id"]] = row, entry
        row["follow_up_flag"], entry["follow_up"] = follow_up(email, today)

        if details and not details["is_quote_request"]:
            row["status"], row["follow_up_flag"] = NOT_QUOTE, "N"
            row["reason"] = "The email does not ask for a quote."
            if "http" in email["body"].lower():
                row["reason"] = ("SECURITY WARNING: this email does not ask for a quote and contains a link. "
                                 "Do not open it, it may be phishing.")
            entry.update(what_happened="The AI read the email. It was set aside.",
                         draft="No draft: not a quote request", follow_up="Not needed")
            continue

        row.update({f: details.get(f) for f in RESULT_COLUMNS if f in details})
        reasons = []
        request_key = rules.duplicate_key(
            email["from_email"], rules.product_format(email["subject"], email["body"]))
        first = rows.get(first_seen.setdefault(request_key, email["id"])) if request_key else row
        is_update = first is not row
        if is_update:
            row["linked_to"] = first["id"]
            row["brand"] = row["brand"] or first["brand"]
            changed = changes(first, details)
            reasons.append(f"Update to request {first['id']}: {changed}. A person must confirm")
            first["status"] = HUMAN
            first["reason"] = (f"Email {row['id']} is an update: {changed}. This row keeps the first details until "
                               f"a person confirms. " + ("" if first["reason"] == "All details are present."
                                                         else first["reason"])).strip()

        if email["id"] in failures:
            reasons.insert(0, f"The AI step failed ({failures[email['id']]}). Please read this email")
            entry.update(what_happened="The AI could not process this email. It was left for a person.",
                         draft="No draft: the AI step failed")
        else:
            # For an update, only ask for what neither email says.
            known = {f: details[f] if details[f] is not None else first[f] for f in REQUIRED}
            missing = missing_fields(known)
            signals = [s for s in SIGNAL_REASONS if details[s]]
            reasons += [SIGNAL_REASONS[s] for s in signals]
            if missing:
                reasons.append("Missing: " + ", ".join(REQUIRED[f] for f in missing))
            reasons += [p[0].upper() + p[1:] for p in details["problems"]]

            own = rules.sender_key(email["from_email"])
            others = set().union(*(n for k, n in names.items() if k != own)) - names[own]
            row["draft_reply"], blocked = drafts.safe_draft(
                details["draft_reply"], others, email["from_name"], details["language"], missing, signals)
            if blocked:
                entry["draft"] = f"AI text blocked ({'; '.join(blocked)}). A fixed template was used"
            elif signals:
                entry["draft"] = "Fixed template, because this email needs care"
            else:
                entry["draft"] = "Written by the AI and passed the check"
            entry["what_happened"] = "The AI read the email and code checked the details. " + (
                f"Saved as an update to request {first['id']}, not as a new request."
                if is_update else "Saved as a new request.")
            if is_update and first["draft_reply"]:  # one customer, one reply
                first["draft_reply"] = None
                first["reason"] += f" Reply with the draft in row {row['id']}."
                log[first["id"]]["draft"] = f"No draft: one reply for both emails, in row {row['id']}"

        row["status"] = HUMAN if reasons else OK
        row["reason"] = ". ".join(reasons) + "." if reasons else "All details are present."

    for email_id, entry in log.items():
        row = rows[email_id]
        entry.update(status=row["status"], why=row["reason"],
                     sender=row["contact_name"] + (f" ({row['brand']})" if row["brand"] else ""))
    return list(rows.values()), list(log.values())


# --- Files ---

def write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: Excel shows accents
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows([safe_cell(row[c]) for c in columns] for row in rows)


def main():
    parser = argparse.ArgumentParser(description="Turn the quote inbox into results.csv and log.csv.")
    parser.add_argument("--today", type=date.fromisoformat, default=TODAY, help="for example 2026-03-16")
    today = parser.parse_args().today
    rows, log = process(rules.load_emails(EMAILS), ai.load_saved(), ai.get_key(), today)
    try:
        write_csv(FILES / "results.csv", RESULT_COLUMNS, rows)
        write_csv(FILES / "log.csv", LOG_COLUMNS, log)
    except PermissionError as error:
        raise SystemExit(f"Please close {error.filename} and run this again.")
    for status in (OK, HUMAN, NOT_QUOTE):
        print(f"{status}: {sum(r['status'] == status for r in rows)}")
    print(f"Overdue: {sum(r['follow_up_flag'] == 'Y' for r in rows)}")
    print(f"Saved results.csv and log.csv in {FILES}. Nothing was sent.")


if __name__ == "__main__":
    main()
