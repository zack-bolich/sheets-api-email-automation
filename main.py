import csv
import json
import smtplib
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import requests
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import os


load_dotenv()

DATA_SOURCE = os.getenv("DATA_SOURCE", "csv")
INPUT_CSV = Path("sample_sheet.csv")
OUTPUT_CSV = Path("sample_sheet_processed.csv")
LOG_FILE = Path("logs/automation_log.csv")
TOKEN_FILE = Path("token.json")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_SHEET_RANGE = os.getenv("GOOGLE_SHEET_RANGE", "Sheet1!A:H")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


@dataclass
class Summary:
    processed: int = 0
    failed: int = 0
    skipped: int = 0


def call_zip_api(zip_code: str) -> dict:
    response = requests.get(f"https://api.zippopotam.us/us/{zip_code}", timeout=15)
    response.raise_for_status()
    data = response.json()
    place = data["places"][0]
    return {
        "city": place["place name"],
        "state": place["state abbreviation"],
        "country": data["country abbreviation"],
    }


def read_rows() -> list[dict]:
    with INPUT_CSV.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def get_sheets_service():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    return build("sheets", "v4", credentials=creds)


def read_google_sheet_rows() -> list[dict]:
    if not GOOGLE_SHEET_ID:
        raise ValueError("GOOGLE_SHEET_ID is required when DATA_SOURCE=google_sheets")

    service = get_sheets_service()
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=GOOGLE_SHEET_ID, range=GOOGLE_SHEET_RANGE)
        .execute()
    )
    values = result.get("values", [])
    if not values:
        return []

    headers = values[0]
    rows = []
    for row_values in values[1:]:
        padded = row_values + [""] * (len(headers) - len(row_values))
        rows.append(dict(zip(headers, padded)))
    return rows


def write_rows(rows: list[dict]) -> None:
    fieldnames = [
        "id",
        "name",
        "email",
        "zip_code",
        "status",
        "api_result",
        "error_message",
        "processed_at",
    ]
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_google_sheet_rows(rows: list[dict]) -> None:
    if not GOOGLE_SHEET_ID:
        raise ValueError("GOOGLE_SHEET_ID is required when DATA_SOURCE=google_sheets")

    service = get_sheets_service()
    values = [
        [
            row.get("id", ""),
            row.get("name", ""),
            row.get("email", ""),
            row.get("zip_code", ""),
            row.get("status", ""),
            row.get("api_result", ""),
            row.get("error_message", ""),
            row.get("processed_at", ""),
        ]
        for row in rows
    ]

    service.spreadsheets().values().update(
        spreadsheetId=GOOGLE_SHEET_ID,
        range="Sheet1!A2:H",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()


def append_log(row_id: str, status: str, message: str) -> None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    is_new = not LOG_FILE.exists()
    with LOG_FILE.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if is_new:
            writer.writerow(["timestamp", "row_id", "status", "message"])
        writer.writerow([datetime.now().isoformat(timespec="seconds"), row_id, status, message])


def build_summary_email(summary: Summary) -> str:
    return (
        "Google Sheets / API automation demo completed.\n\n"
        f"Processed: {summary.processed}\n"
        f"Failed: {summary.failed}\n"
        f"Skipped: {summary.skipped}\n"
        f"Output file: {OUTPUT_CSV}\n"
        f"Log file: {LOG_FILE}\n"
    )


def send_summary_email(body: str) -> None:
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    email_to = os.getenv("EMAIL_TO")

    if not all([smtp_host, smtp_user, smtp_password, email_to]):
        print("Email not sent: SMTP settings are not configured.")
        print(body)
        return

    message = EmailMessage()
    message["Subject"] = "Automation Demo Summary"
    message["From"] = smtp_user
    message["To"] = email_to
    message.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(message)


def process_rows(rows: list[dict]) -> Summary:
    summary = Summary()

    for row in rows:
        if row.get("status", "").lower() != "pending":
            summary.skipped += 1
            continue

        try:
            result = call_zip_api(row["zip_code"])
            row["api_result"] = json.dumps(result)
            row["status"] = "complete"
            row["error_message"] = ""
            row["processed_at"] = datetime.now().isoformat(timespec="seconds")
            append_log(row["id"], "complete", f"Found {result['city']}, {result['state']}")
            summary.processed += 1
        except Exception as exc:
            row["status"] = "error"
            row["api_result"] = ""
            row["error_message"] = str(exc)
            row["processed_at"] = datetime.now().isoformat(timespec="seconds")
            append_log(row["id"], "error", str(exc))
            summary.failed += 1

    return summary


def run() -> None:
    rows = read_google_sheet_rows() if DATA_SOURCE == "google_sheets" else read_rows()
    summary = process_rows(rows)
    if DATA_SOURCE == "google_sheets":
        write_google_sheet_rows(rows)
    else:
        write_rows(rows)
    send_summary_email(build_summary_email(summary))


if __name__ == "__main__":
    run()
