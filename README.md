# Sheets API Email Automation

A focused Python automation project that demonstrates how a spreadsheet-driven
business workflow can call an external API, record row-level outcomes, preserve
errors for review, and optionally email a run summary.

## Business Problem

Operations teams often maintain work queues in spreadsheets and manually copy
data between APIs, status columns, logs, and email updates. This project turns
that repetitive process into a repeatable workflow while keeping failures
visible instead of silently dropping them.

## What I Built

- CSV and Google Sheets input modes using one processing pipeline.
- Google OAuth integration for reading and updating spreadsheet rows.
- REST API enrichment through the public Zippopotam.us ZIP code API.
- Row-level `complete` and `error` states, timestamps, and diagnostic messages.
- CSV output and append-only run logging for local review.
- Optional authenticated SMTP summary emails.
- Credential-free automated tests with mocked HTTP, Google Sheets, and
  SMTP boundaries.

## Architecture

```mermaid
flowchart LR
    GS[Google Sheet] --> Read[Read spreadsheet rows]
    CSV[CSV fallback input] --> Read
    Read --> Gate{Status is pending?}
    Gate -- No --> Skip[Skip existing result]
    Gate -- Yes --> Process[Validate pending state and process row]
    Process --> API[ZIP code REST API]
    API -- Success --> Complete[Write complete status, result, and timestamp]
    API -- Failure --> Error[Write error status, message, and timestamp]
    Complete --> Output{Selected data source}
    Error --> Output
    Output -->|Google Sheets| Update[Update sheet rows]
    Output -->|CSV mode| CSVOut[Write processed CSV]
    Complete --> Log[Append outcome log]
    Error --> Log
    Skip --> Summary[Build run summary]
    Update --> Summary
    CSVOut --> Summary
    Log --> Summary
    Summary --> SMTP{SMTP configured?}
    SMTP -- Yes --> Email[Send optional email summary]
    SMTP -- No --> Console[Print summary locally]
```

The validation gate is intentionally small: only rows marked `pending` enter
processing. Processing and API failures are recorded on the affected row rather
than ending the entire batch.

## Reliability and Privacy Safeguards

- Previously processed rows are skipped, which reduces accidental repeat work.
- Each pending row is isolated with error handling so one failure does not stop
  the remaining batch.
- External HTTP requests use a 15-second timeout.
- Results, errors, and processing timestamps remain visible on each row.
- Logs provide a separate audit trail for completed and failed rows.
- `.env`, Google OAuth credentials, OAuth tokens, logs, generated output,
  virtual environments, and Python caches are excluded from Git.
- Tests replace external services with mocks and require no live credentials or
  network access.

Never commit real OAuth files, access tokens, SMTP passwords, email addresses,
or production spreadsheet data. The included CSV and screenshot use fictional
demo records.

## Setup

Python 3.9 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run the Safe CSV Demo

The default `DATA_SOURCE=csv` mode requires no Google or email credentials. It
does call the public ZIP code API, so an internet connection is required.

```powershell
python main.py
```

The demo reads `sample_sheet.csv` and writes these ignored runtime artifacts:

- `sample_sheet_processed.csv`
- `logs/automation_log.csv`

Without SMTP settings, the summary is printed to the terminal.

![Google Sheets automation results](docs/demo.png)

## Run the Credential-Free Tests

The test suite uses Python's standard library and does not contact Google, the
ZIP code API, or an SMTP server.

```powershell
python -m unittest discover -s tests -v
```

## Credentialed Integrations

### Google Sheets

Set these values in your untracked `.env` file:

```env
DATA_SOURCE=google_sheets
GOOGLE_SHEET_ID=your-google-sheet-id
GOOGLE_SHEET_RANGE=Sheet1!A:H
```

Create a sheet whose first row contains:

```text
id | name | email | zip_code | status | api_result | error_message | processed_at
```

Place a Google OAuth desktop-client file named `credentials.json` in the
project directory, then run `python main.py`. The first run opens Google sign-in
and creates an ignored `token.json` for later runs.

### Email Summary

SMTP delivery requires `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
and `EMAIL_TO` in `.env`. For Gmail, use an app password rather than the normal
account password. Email delivery is optional and is skipped when configuration
is incomplete.

## Demo API

The workflow calls:

```text
https://api.zippopotam.us/us/{zip_code}
```

The integration boundary could be adapted for a CRM, enrichment, shipping,
payment, or internal operations API without changing the spreadsheet workflow.

## License

This project is available under the [MIT License](LICENSE).
