# Quote Inbox Intake

A small workflow that turns quote request emails into a clean list, with a status, a reason and a draft reply for each one. **It never sends email: a person reviews every row and every draft.**

Built for the SV Manufacturing Solutions practical exercise. The companies, people and emails are invented.

## See the results

- [results.csv](Files/results.csv): the 12 sample emails, with their details, status and draft reply
- [log.csv](Files/log.csv): what happened to each email, and why

## Run it

You need Python 3 and nothing else. From the main folder:

```
py app/intake.py
```

On Mac or Linux, use `python3` instead of `py`. No API key is needed, because the AI answers for the sample emails are saved.

To process new or changed emails, copy `config/.env.example` to `config/.env` and add a Gemini API key. That file is never uploaded.

To run the tests: `py -m unittest discover app`

## How it works

1. **AI reads** each email separately and returns the details, five yes/no signals and a draft.
2. **Code checks** that the numbers and the brand are really in the email, and blocks drafts with prices, lead times, health claims or other brands' names.
3. **Code decides** the status, the duplicates and the overdue flag, using fixed rules.
4. **A person** reviews, confirms changes and sends the replies.

If the AI fails, the email is marked NEEDS HUMAN with the reason.

## Folders

| Folder | What it holds |
|---|---|
| `Files/` | The plan, the sample emails, the saved AI answers and the results |
| `app/` | The code, the [AI prompt](app/prompt.md) and the tests |
| `config/` | An example of the file that holds the API key |

## Limits

- It reads a CSV file, not a real inbox.
- Each run writes `results.csv` again, so changes made by hand are lost.
- The draft check looks for words and phrases, so it can miss something. That is why a person always reviews.
- On the free Gemini plan, Google may use the data. Do not use it with real customer emails.
