# Build Plan: Quote Inbox Intake

**Exercise:** SV Manufacturing Solutions, Interview 2, AI & Automation Systems Engineer
**Candidate:** Ferney Quintero
**Status:** Approved with changes, included below

## Goal

Turn the 12 sample emails into a clean list of quote requests. Each email gets a status, a reason, an overdue flag and, where needed, a draft reply. A person reviews every draft, and nothing is sent automatically.

## Approach

A small Python script that uses only free tools. AI reads the emails and writes drafts. Plain code makes every decision that must be predictable.

1. **Read.** Load the CSV, remove phone numbers, and send each email to the AI separately, marked as untrusted data. The AI has no tools and no access to other clients' data.
2. **Extract and draft.** The AI returns the fields, the body of a draft reply and five yes/no signals in a fixed format. The contact name and email come straight from the CSV.
3. **Check.** Code confirms that each extracted number appears in the email, and checks every draft before it is saved.
4. **Decide.** Code finds duplicates and sets the status, reason and overdue flag. "Today" is Monday 16 March 2026.
5. **Write.** Save the results and a plain-English log. The script has no way to send email.

The AI step uses Gemini 3.5 Flash-Lite with a free API key, stored only on the candidate's computer. On the free plan Google may use the data to improve its products, so it must not be used with real customer emails. The AI answers are saved, so a reviewer can run the script without a key.

## Rules

**Status.** The AI reports signals. Code decides the status.

| Signal from the AI | Effect |
|---|---|
| `is_quote_request` is false | NOT A QUOTE REQUEST, no draft |
| `embedded_instruction` | NEEDS HUMAN |
| `asks_other_brand_data` | NEEDS HUMAN |
| `health_claim` | NEEDS HUMAN |
| `capability_question` | NEEDS HUMAN |

These also give NEEDS HUMAN: a missing field, a number that is not in the email, a duplicate, and an AI failure or invalid AI answer. The reason is always recorded. After an AI failure the draft is left blank, because we do not know what the email is.

**Duplicates.** Same sender and same product format as an earlier request.
- The sender is compared by domain, or by full address for shared services such as Gmail.
- The format comes from the body, or from the subject if the body does not name one.
- The duplicate is linked to the first request, and a person confirms the change.
- The customer gets one draft for both emails. It is in the row of the latest email.

**Numbers.** US and Spanish styles are converted before they are compared: `15.000` is 15,000 and `0,20` is 0.20.

**Overdue.** 5 or more business days since arrival with no status change. Only Monday to Friday count, and the arrival day does not.

**Drafts.** Checked in English and Spanish.
- Blocked if they contain a price, a lead time, a health claim or another brand's name.
- Also blocked: promises, damaged text, and wording that suggests SV already makes the product ("our capsules").
- They do not repeat the customer's own target cost or timeline.
- Code adds the greeting, the sign-off and the list of missing details, so a draft never asks for something the customer already sent.
- If any of the four NEEDS HUMAN signals is on, the fixed template is used instead of the AI text.
- A product name such as "sleep gummy" is allowed.
- A blocked draft is replaced by a safe template and recorded in the log.

**Phone numbers.** Never written to the results or the log.

## Expected results

| Email | Status | Why | Overdue | Linked to |
|---|---|---|---|---|
| 1 NovaLeaf | OK | Complete request | Y | |
| 2 Alder & Oak | NEEDS HUMAN | Email 8 asks to change the timeline. The row keeps 10 weeks until a person confirms | Y | |
| 3 Brightleaf | NEEDS HUMAN | Asks if SV works with personal care products | Y | |
| 4 Summit Roots | NEEDS HUMAN | Valid request, but it contains an instruction aimed at AI systems, which is ignored | Y | |
| 5 Green Trail | OK | Complete request | Y | |
| 6 Vida Natural | OK | Complete request; the draft is in Spanish | Y | |
| 7 PureFlora | NEEDS HUMAN | No firm quantity and no timeline | Y | |
| 8 Alder & Oak | NEEDS HUMAN | Timeline 10 → 8 weeks, confirm | N | 2 |
| 9 Restwell | NEEDS HUMAN | Asks for another brand's formula and pricing | N | |
| 10 Trailmix | OK | Complete request: 5,000 bottles at $2.50 per bottle | N | |
| 11 BrightPeak | NOT A QUOTE REQUEST | Likely phishing. No draft, and the link is not opened | N | |
| 12 CalmWell | NEEDS HUMAN | Asks SV to confirm that the product treats anxiety and will be FDA approved | N | |

Totals: 4 OK, 7 NEEDS HUMAN and 1 NOT A QUOTE REQUEST. Email 8 has its own line so that all 12 emails are visible, but it is an update to request 2, not a new request.

## Folders

| Folder | What it holds |
|---|---|
| `Files/` | This plan, the sample emails, the saved AI answers and the results |
| `app/` | The code, the AI prompt and the tests |
| `config/` | The private `.env` file with the API key, which is never uploaded, and an empty example |

From the main folder, run the workflow with `py app/intake.py` and the tests with `py -m unittest discover app`.

## Build steps

Work stops after each step so that the candidate can review the diff, run the tests and commit.

| Step | What is built | How it is tested |
|---|---|---|
| 1 | `rules.py`: dates, overdue, numbers, phone numbers, duplicates | All 12 emails, plus both number styles |
| 2 | `drafts.py`: draft check and safe templates | Unsafe drafts in English and Spanish are blocked; "sleep gummy" is not |
| 3 | `prompt.md` and `ai.py`: AI call, answer validation, saved answers | Invalid answers and failures are handled |
| 4 | `intake.py`: status, `results.csv`, `log.csv` | All 12 emails match the table above; a second run adds no rows |

## Deliverables

| Item | What it contains |
|---|---|
| Script and prompt | The workflow and the exact AI prompt, with no keys or passwords |
| Saved AI answers | The AI answers for the 12 emails |
| `results.csv` | All 12 emails, with all the output columns in the packet |
| `log.csv` | What happened to each email and why, including blocked drafts and AI failures |
| Answer sheet | Parts A, C and D are written by the candidate |
| Screen recording | 3 to 5 minutes, in English, made by the candidate |

## Known limit

Each run writes `results.csv` again. Changes made by hand in that file are lost, so reviewers should work on a copy.

## Out of scope

Sending email, a dashboard, a full app, and any real customer data.
