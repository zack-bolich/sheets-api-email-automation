# Sheets API Email Automation Demo

This project demonstrates a common client automation pattern:

1. Read rows from a spreadsheet-like source.
2. Process only rows marked `pending`.
3. Call an external API.
4. Write results, statuses, errors, and timestamps.
5. Log each row outcome.
6. Send a summary email when configured.

## Demo

![Google Sheets automation results](docs/demo.png)

It supports a local CSV mode for quick testing and a Google Sheets mode for a complete cloud automation demonstration. Summary emails are sent through SMTP when configured.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

Copy the example configuration first:

```powershell
Copy-Item .env.example .env
```

The default `DATA_SOURCE=csv` setting runs without Google credentials:

```powershell
python main.py
```

The script writes:

- `sample_sheet_processed.csv`
- `logs/automation_log.csv`

## Email Summary

Add SMTP settings to `.env` if you want the summary email to send. For Gmail, use a Google app password rather than your normal account password.

Without SMTP settings, the script prints the summary to the terminal instead.

## Google Sheets Mode

Create a `.env` file:

```env
DATA_SOURCE=google_sheets
GOOGLE_SHEET_ID=your-google-sheet-id
GOOGLE_SHEET_RANGE=Sheet1!A:H
```

Create a Google Sheet with these headers in row 1:

```text
id | name | email | zip_code | status | api_result | error_message | processed_at
```

Put `credentials.json` in the project folder, then run:

```powershell
python main.py
```

The first run opens a Google sign-in page. After approval, the script creates `token.json` and reuses it on later runs.

Google OAuth configuration files, access tokens, `.env`, generated logs, and processed output are intentionally excluded from Git. Never commit real credentials or app passwords.

## Expected Behavior

- Rows marked `pending` are sent to the ZIP code API.
- Successful rows are marked `complete` and receive API data and a timestamp.
- Failed rows are marked `error` with an error message and timestamp.
- Rows already processed are skipped.
- A run summary is emailed when SMTP is configured; otherwise it is printed.

## Demo API

This demo uses the public ZIP code API:

```text
https://api.zippopotam.us/us/{zip_code}
```

That keeps the example safe and easy to test. In a real client project, this could be replaced with a CRM, enrichment API, shipping API, payment API, or internal company API.
