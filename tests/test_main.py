import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import MagicMock, patch

import main


class ZipApiTests(unittest.TestCase):
    @patch("main.requests.get")
    def test_call_zip_api_uses_timeout_and_maps_response(self, mock_get):
        response = mock_get.return_value
        response.json.return_value = {
            "country abbreviation": "US",
            "places": [
                {"place name": "Portland", "state abbreviation": "OR"}
            ],
        }

        result = main.call_zip_api("97201")

        mock_get.assert_called_once_with(
            "https://api.zippopotam.us/us/97201", timeout=15
        )
        response.raise_for_status.assert_called_once_with()
        self.assertEqual(
            {"city": "Portland", "state": "OR", "country": "US"}, result
        )


class ProcessRowsTests(unittest.TestCase):
    @patch("main.append_log")
    @patch("main.call_zip_api")
    def test_process_rows_tracks_success_failure_and_skipped_rows(
        self, mock_call_zip_api, mock_append_log
    ):
        mock_call_zip_api.side_effect = [
            {"city": "Portland", "state": "OR", "country": "US"},
            RuntimeError("ZIP code not found"),
        ]
        rows = [
            {"id": "1", "zip_code": "97201", "status": "pending"},
            {"id": "2", "zip_code": "00000", "status": "pending"},
            {"id": "3", "zip_code": "10001", "status": "complete"},
        ]

        summary = main.process_rows(rows)

        self.assertEqual(main.Summary(processed=1, failed=1, skipped=1), summary)
        self.assertEqual("complete", rows[0]["status"])
        self.assertEqual(
            {"city": "Portland", "state": "OR", "country": "US"},
            json.loads(rows[0]["api_result"]),
        )
        self.assertEqual("", rows[0]["error_message"])
        self.assertTrue(rows[0]["processed_at"])

        self.assertEqual("error", rows[1]["status"])
        self.assertEqual("", rows[1]["api_result"])
        self.assertEqual("ZIP code not found", rows[1]["error_message"])
        self.assertTrue(rows[1]["processed_at"])

        mock_call_zip_api.assert_any_call("97201")
        mock_call_zip_api.assert_any_call("00000")
        self.assertEqual(2, mock_append_log.call_count)


class GoogleSheetsTests(unittest.TestCase):
    @patch("main.get_sheets_service")
    def test_read_google_sheet_rows_pads_missing_cells(self, mock_get_service):
        service = MagicMock()
        mock_get_service.return_value = service
        service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
            "values": [
                ["id", "name", "email", "zip_code", "status"],
                ["1", "Acme Supplies", "a@example.com", "97201", "pending"],
                ["2", "Short Row"],
            ]
        }

        with patch.object(main, "GOOGLE_SHEET_ID", "demo-sheet"):
            rows = main.read_google_sheet_rows()

        self.assertEqual("pending", rows[0]["status"])
        self.assertEqual("", rows[1]["email"])
        self.assertEqual("", rows[1]["status"])

    @patch("main.get_sheets_service")
    def test_read_google_sheet_rows_returns_empty_list_for_empty_sheet(
        self, mock_get_service
    ):
        service = MagicMock()
        mock_get_service.return_value = service
        service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
            "values": []
        }

        with patch.object(main, "GOOGLE_SHEET_ID", "demo-sheet"):
            self.assertEqual([], main.read_google_sheet_rows())

    @patch("main.get_sheets_service")
    def test_write_google_sheet_rows_sends_expected_update(self, mock_get_service):
        service = MagicMock()
        mock_get_service.return_value = service
        execute = (
            service.spreadsheets.return_value.values.return_value.update.return_value.execute
        )
        row = {
            "id": "1",
            "name": "Acme Supplies",
            "email": "a@example.com",
            "zip_code": "97201",
            "status": "complete",
            "api_result": '{"city": "Portland"}',
            "error_message": "",
            "processed_at": "2026-08-06T10:00:00",
        }

        with patch.object(main, "GOOGLE_SHEET_ID", "demo-sheet"):
            main.write_google_sheet_rows([row])

        service.spreadsheets.return_value.values.return_value.update.assert_called_once_with(
            spreadsheetId="demo-sheet",
            range="Sheet1!A2:H",
            valueInputOption="RAW",
            body={
                "values": [
                    [
                        "1",
                        "Acme Supplies",
                        "a@example.com",
                        "97201",
                        "complete",
                        '{"city": "Portland"}',
                        "",
                        "2026-08-06T10:00:00",
                    ]
                ]
            },
        )
        execute.assert_called_once_with()


class SummaryEmailTests(unittest.TestCase):
    @patch("main.smtplib.SMTP")
    def test_send_summary_email_uses_tls_and_authenticated_smtp(self, mock_smtp):
        server = mock_smtp.return_value.__enter__.return_value
        settings = {
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "2525",
            "SMTP_USER": "sender@example.com",
            "SMTP_PASSWORD": "test-password",
            "EMAIL_TO": "recipient@example.com",
        }

        with patch.dict(main.os.environ, settings, clear=True):
            main.send_summary_email("Processed: 2")

        mock_smtp.assert_called_once_with("smtp.example.com", 2525)
        server.starttls.assert_called_once_with()
        server.login.assert_called_once_with("sender@example.com", "test-password")
        message = server.send_message.call_args.args[0]
        self.assertEqual("Automation Demo Summary", message["Subject"])
        self.assertEqual("recipient@example.com", message["To"])
        self.assertIn("Processed: 2", message.get_content())

    @patch("main.smtplib.SMTP")
    def test_send_summary_email_prints_when_smtp_is_not_configured(self, mock_smtp):
        output = StringIO()

        with patch.dict(main.os.environ, {}, clear=True), redirect_stdout(output):
            main.send_summary_email("Processed: 2")

        mock_smtp.assert_not_called()
        self.assertIn("Email not sent", output.getvalue())
        self.assertIn("Processed: 2", output.getvalue())


if __name__ == "__main__":
    unittest.main()
