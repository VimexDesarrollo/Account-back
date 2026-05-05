"""
Tests for GoogleSheetsService.get_pm_fee_mxn().
All Drive I/O is mocked — no real HTTP calls.
"""
import io
import openpyxl
from datetime import date
from unittest.mock import MagicMock, patch, PropertyMock

from django.test import TestCase

from users.services import GoogleSheetsError, GoogleSheetsService
from users.models import User


def _build_pm_excel(sheets: dict) -> bytes:
    """
    Helper: create an in-memory Excel workbook with given sheets.
    Each sheet entry is a list of rows (each row is a list of values).
    """
    wb = openpyxl.Workbook()
    first = True
    for sheet_name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(sheet_name)
        if first:
            ws.title = sheet_name
            first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_service(user=None):
    if user is None:
        user = MagicMock()
        user.google_access_token = 'fake-token'
        user.google_refresh_token = None
    svc = GoogleSheetsService.__new__(GoogleSheetsService)
    svc.user = user
    svc._drive_service = MagicMock()
    # Patch credentials to avoid real OAuth
    type(svc).credentials = PropertyMock(return_value=MagicMock())
    return svc


def _patch_download(svc, excel_bytes):
    """Patch the Drive download to return the given bytes."""
    mock_drive = MagicMock()
    mock_request = MagicMock()
    mock_drive.files.return_value.get_media.return_value = mock_request

    # Simulate MediaIoBaseDownload writing the bytes in one chunk
    def fake_downloader(buf, request):
        dl = MagicMock()
        buf.write(excel_bytes)
        dl.next_chunk.return_value = (None, True)
        return dl

    return mock_drive, fake_downloader


class GetPmFeeMxnTests(TestCase):

    def _make_excel_and_service(self, sheets):
        excel_bytes = _build_pm_excel(sheets)
        svc = _make_service()
        return svc, excel_bytes

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_returns_fee_for_matching_unit(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Mar 2026': [
                ['#', 'UNIT', 'SUBTOTAL MXN', 'PM FEE MXN'],
                [1, 'ANAHA4', 2437.93, 2437.93],
                [2, 'PALM77', 2828.00, 2828.00],
            ]
        })
        svc = _make_service()

        mock_drive = MagicMock()
        mock_build.return_value = mock_drive

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        result = svc.get_pm_fee_mxn('FILE_ID', 'ANAHA4', date(2026, 3, 1))
        self.assertEqual(result, '2437.93')

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_case_insensitive_unit_match(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Mar 2026': [
                ['UNIT', 'PM FEE MXN'],
                ['anaha4', 1500.00],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        result = svc.get_pm_fee_mxn('FILE_ID', 'ANAHA4', date(2026, 3, 1))
        self.assertEqual(result, '1500.0')

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_spanish_abbreviated_sheet_name_matches(self, MockDownloader, mock_build):
        """Sheets named "Ene 2026" should match period_date 2026-01-XX."""
        excel_bytes = _build_pm_excel({
            'Ene 2026': [
                ['UNIT', 'PM FEE MXN'],
                ['PALM77', 2828.00],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        result = svc.get_pm_fee_mxn('FILE_ID', 'PALM77', date(2026, 1, 1))
        self.assertEqual(result, '2828.0')

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_sheet_not_found_raises_error(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Feb 2026': [
                ['UNIT', 'PM FEE MXN'],
                ['PALM77', 2828.00],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        with self.assertRaises(GoogleSheetsError) as ctx:
            svc.get_pm_fee_mxn('FILE_ID', 'PALM77', date(2026, 3, 1))
        self.assertIn('Mar', str(ctx.exception))

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_unit_not_found_raises_error(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Mar 2026': [
                ['UNIT', 'PM FEE MXN'],
                ['PALM77', 2828.00],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        with self.assertRaises(GoogleSheetsError) as ctx:
            svc.get_pm_fee_mxn('FILE_ID', 'UNKNOWN_UNIT', date(2026, 3, 1))
        self.assertIn('UNKNOWN_UNIT', str(ctx.exception))

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_missing_pm_fee_column_raises_error(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Mar 2026': [
                ['UNIT', 'SUBTOTAL MXN'],  # No "PM FEE MXN" column
                ['PALM77', 2828.00],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        with self.assertRaises(GoogleSheetsError) as ctx:
            svc.get_pm_fee_mxn('FILE_ID', 'PALM77', date(2026, 3, 1))
        self.assertIn('PM FEE MXN', str(ctx.exception))

    @patch('users.services.build')
    @patch('users.services.MediaIoBaseDownload')
    def test_empty_fee_value_raises_error(self, MockDownloader, mock_build):
        excel_bytes = _build_pm_excel({
            'Mar 2026': [
                ['UNIT', 'PM FEE MXN'],
                ['PALM77', None],
            ]
        })
        svc = _make_service()
        mock_build.return_value = MagicMock()

        def fake_dl(buf, request):
            dl = MagicMock()
            buf.write(excel_bytes)
            dl.next_chunk.return_value = (None, True)
            return dl

        MockDownloader.side_effect = fake_dl

        with self.assertRaises(GoogleSheetsError) as ctx:
            svc.get_pm_fee_mxn('FILE_ID', 'PALM77', date(2026, 3, 1))
        self.assertIn('vacío', str(ctx.exception))
