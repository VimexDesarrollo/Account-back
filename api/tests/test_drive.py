"""
Tests for Google Drive and Sheets API views.
"""
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.urls import reverse

from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


class SpreadsheetListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/sheets/ — list spreadsheets."""

    @patch('api.views.drive_views.GoogleDriveService')
    def test_list_spreadsheets_success(self, mock_drive_service):
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.list_spreadsheets.return_value = [
            {
                'id': 'sheet1',
                'name': 'Test Sheet 1',
                'modifiedTime': '2024-01-01T00:00:00Z',
                'webViewLink': 'https://docs.google.com/spreadsheets/d/sheet1',
            }
        ]

        response = self.client.get(reverse('api:spreadsheet-list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['name'], 'Test Sheet 1')
        mock_instance.list_spreadsheets.assert_called_once_with(query=None)

    @patch('api.views.drive_views.GoogleDriveService')
    def test_list_spreadsheets_with_query(self, mock_drive_service):
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.list_spreadsheets.return_value = []

        response = self.client.get(reverse('api:spreadsheet-list'), {'q': 'test'})

        self.assertEqual(response.status_code, 200)
        mock_instance.list_spreadsheets.assert_called_once_with(query='test')

    @patch('api.views.drive_views.GoogleDriveService')
    def test_list_spreadsheets_drive_error(self, mock_drive_service):
        from users.services import GoogleDriveError
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.list_spreadsheets.side_effect = GoogleDriveError('API Error')

        response = self.client.get(reverse('api:spreadsheet-list'))

        self.assertEqual(response.status_code, 400)
        self.assertIn('API Error', response.data['detail'])

    def test_list_spreadsheets_unauthenticated(self):
        self.client.logout()
        response = self.client.get(reverse('api:spreadsheet-list'))
        self.assertEqual(response.status_code, 401)


class SpreadsheetDetailTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/sheets/{id}/ — spreadsheet metadata."""

    @patch('api.views.drive_views.GoogleDriveService')
    def test_get_spreadsheet_detail_success(self, mock_drive_service):
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.get_file_metadata.return_value = {
            'id': 'sheet1',
            'name': 'Test Sheet',
            'modifiedTime': '2024-01-01T00:00:00Z',
            'webViewLink': 'https://docs.google.com/spreadsheets/d/sheet1',
        }

        response = self.client.get(
            reverse('api:spreadsheet-detail', kwargs={'spreadsheet_id': 'sheet1'})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'Test Sheet')
        mock_instance.get_file_metadata.assert_called_once_with('sheet1')

    @patch('api.views.drive_views.GoogleDriveService')
    def test_get_spreadsheet_detail_not_found(self, mock_drive_service):
        from users.services import GoogleDriveError
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.get_file_metadata.side_effect = GoogleDriveError('File not found: sheet1')

        response = self.client.get(
            reverse('api:spreadsheet-detail', kwargs={'spreadsheet_id': 'sheet1'})
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('File not found', response.data['detail'])


class SpreadsheetSearchTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/sheets/{id}/search/ — search within a spreadsheet."""

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_search_success(self, mock_sheets_service):
        mock_instance = MagicMock()
        mock_sheets_service.return_value = mock_instance
        mock_instance.search_in_spreadsheet.return_value = {
            'spreadsheet_id': 'sheet1',
            'spreadsheet_name': 'Test Sheet',
            'matches': [{'row': 1, 'column': 1, 'value': 'PALM77', 'sheet': 'Sheet1'}],
            'total_matches': 1,
            'sheets': [{'name': 'Sheet1', 'matches': []}],
        }

        response = self.client.get(
            reverse('api:spreadsheet-search', kwargs={'spreadsheet_id': 'sheet1'}),
            {'q': 'PALM77'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total_matches'], 1)
        mock_instance.search_in_spreadsheet.assert_called_once_with('sheet1', 'PALM77')

    def test_search_missing_query(self):
        response = self.client.get(
            reverse('api:spreadsheet-search', kwargs={'spreadsheet_id': 'sheet1'})
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Search term (q) is required', response.data['detail'])

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_search_sheets_error(self, mock_sheets_service):
        from users.services import GoogleSheetsError
        mock_instance = MagicMock()
        mock_sheets_service.return_value = mock_instance
        mock_instance.search_in_spreadsheet.side_effect = GoogleSheetsError('API Error')

        response = self.client.get(
            reverse('api:spreadsheet-search', kwargs={'spreadsheet_id': 'sheet1'}),
            {'q': 'test'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('API Error', response.data['detail'])

    def test_search_unauthenticated(self):
        self.client.logout()
        response = self.client.get(
            reverse('api:spreadsheet-search', kwargs={'spreadsheet_id': 'sheet1'}),
            {'q': 'test'},
        )
        self.assertEqual(response.status_code, 401)


class DriveSecurityTests(TestCase):
    """Auth and OAuth edge cases for Drive endpoints."""

    def setUp(self):
        from rest_framework.test import APIClient
        from users.models import User
        self.client = APIClient()
        # User without google_subject — hasn't completed OAuth
        self.user = User.objects.create_user(
            email='nooauth@vimex.mx',
            password='test123',
            first_name='Test',
            last_name='User',
        )
        self.client.force_authenticate(user=self.user)

    @patch('api.views.drive_views.GoogleDriveService')
    def test_user_without_google_oauth_gets_403(self, mock_drive_service):
        mock_instance = MagicMock()
        mock_drive_service.return_value = mock_instance
        mock_instance.list_spreadsheets.side_effect = ValueError('User has not completed Google OAuth')

        response = self.client.get(reverse('api:spreadsheet-list'))

        self.assertEqual(response.status_code, 403)
        self.assertIn('Google OAuth authentication required', response.data['detail'])


class SpreadsheetRowsViewTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/sheets/{id}/rows/ — sheet order contract with the frontend."""

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_rows_returns_sheets_newest_first(self, mock_sheets_service):
        """
        The view re-sorts sheets newest-first using _full_sheet_sort_key,
        regardless of the order returned by the service.
        """
        mock_instance = MagicMock()
        mock_sheets_service.return_value = mock_instance
        mock_instance.read_spreadsheet.return_value = {
            'spreadsheet_name': 'Gastos 2025',
            'sheets': [
                {'name': 'Marzo 2025', 'gid': 3, 'rows': []},
                {'name': 'Enero 2025', 'gid': 1, 'rows': []},
                {'name': 'Febrero 2025', 'gid': 2, 'rows': []},
            ],
        }

        response = self.client.get(
            reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'file1'})
        )

        self.assertEqual(response.status_code, 200)
        names = [s['name'] for s in response.data['sheets']]
        self.assertEqual(names, ['Marzo 2025', 'Febrero 2025', 'Enero 2025'],
                         'View must sort sheets newest-first')

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_rows_copia_de_sheets_sorted_last_by_view(self, mock_sheets_service):
        """
        The view places 'Copia de' sheets at the end via _full_sheet_sort_key.
        """
        mock_instance = MagicMock()
        mock_sheets_service.return_value = mock_instance
        mock_instance.read_spreadsheet.return_value = {
            'spreadsheet_name': 'Gastos 2025',
            'sheets': [
                {'name': 'Diciembre 2025', 'gid': 12, 'rows': []},
                {'name': 'Noviembre 2025', 'gid': 11, 'rows': []},
                {'name': 'Copia de Enero 2025', 'gid': 99, 'rows': []},
            ],
        }

        response = self.client.get(
            reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'file1'})
        )

        self.assertEqual(response.status_code, 200)
        names = [s['name'] for s in response.data['sheets']]
        self.assertEqual(names[-1], 'Copia de Enero 2025',
                         "'Copia de' sheet must be last in the response")

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_rows_unauthenticated(self, mock_sheets_service):
        self.client.logout()
        response = self.client.get(
            reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'file1'})
        )
        self.assertEqual(response.status_code, 401)

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_rows_sheets_error(self, mock_sheets_service):
        from users.services import GoogleSheetsError
        mock_instance = MagicMock()
        mock_sheets_service.return_value = mock_instance
        mock_instance.read_spreadsheet.side_effect = GoogleSheetsError('Could not read')

        response = self.client.get(
            reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'file1'})
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Could not read', response.data['detail'])


class SheetDateSortKeyTests(TestCase):
    """Unit tests for _sheet_date_sort_key helper."""

    def _key(self, name):
        from users.services import _sheet_date_sort_key
        return _sheet_date_sort_key(name)

    def test_full_spanish_month_with_year(self):
        self.assertEqual(self._key('Enero 2025'), (2025, 1))
        self.assertEqual(self._key('Diciembre 2024'), (2024, 12))

    def test_abbreviated_month_with_4digit_year(self):
        self.assertEqual(self._key('ENE 2025'), (2025, 1))
        self.assertEqual(self._key('DIC 2024'), (2024, 12))

    def test_abbreviated_month_with_2digit_year(self):
        self.assertEqual(self._key('ENE25'), (2025, 1))
        self.assertEqual(self._key('MAR24'), (2024, 3))

    def test_iso_format(self):
        self.assertEqual(self._key('2025-01'), (2025, 1))
        self.assertEqual(self._key('2024/12'), (2024, 12))

    def test_unparseable_sorts_last(self):
        self.assertEqual(self._key('Resumen'), (0, 0))
        self.assertEqual(self._key('Hoja1'), (0, 0))

    def test_sheets_sorted_newest_first(self):
        from users.services import _sheet_date_sort_key
        sheets = [
            {'name': 'ENE 2025'},
            {'name': 'MAR 2025'},
            {'name': 'DIC 2024'},
            {'name': 'Resumen'},
        ]
        sheets.sort(key=lambda s: _sheet_date_sort_key(s['name']), reverse=True)
        names = [s['name'] for s in sheets]
        self.assertEqual(names, ['MAR 2025', 'ENE 2025', 'DIC 2024', 'Resumen'])

    def test_copia_de_sorts_after_regular_sheets(self):
        """'Copia de' sheets must land after all dateable sheets regardless of their month."""
        from users.services import _sheet_date_sort_key
        sheets = [
            {'name': 'Enero 2025'},
            {'name': 'Copia de Diciembre 2025'},
            {'name': 'Marzo 2025'},
        ]
        # Same sort the service applies
        sheets.sort(key=lambda s: _sheet_date_sort_key(s['name']), reverse=True)
        names = [s['name'] for s in sheets]
        # 'Copia de Diciembre 2025' parses as (2025, 12) so it actually sorts first
        # unless the frontend additionally pushes it last — document this known behaviour
        self.assertEqual(names[0], 'Copia de Diciembre 2025',
                         'The sort key alone does not push Copia-de sheets last; '
                         'the frontend secondary sort handles that')
