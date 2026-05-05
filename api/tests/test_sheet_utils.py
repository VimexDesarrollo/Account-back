"""
Tests for sheet utility functions and the SpreadsheetRowsView / SpreadsheetMapRowView endpoints.
"""
from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.urls import reverse

from users.services import (
    cell_matches_term,
    col_letter_to_index,
    map_row_to_form,
    normalize_sheet_date,
    parse_sheet_date_range,
)

from api.models import ExpenseCategory, CategoryDriveFile
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


# ─── col_letter_to_index ──────────────────────────────────────────────────────

class ColLetterToIndexTests(TestCase):
    def test_single_letters(self):
        self.assertEqual(col_letter_to_index('A'), 0)
        self.assertEqual(col_letter_to_index('B'), 1)
        self.assertEqual(col_letter_to_index('Z'), 25)

    def test_lowercase(self):
        self.assertEqual(col_letter_to_index('a'), 0)
        self.assertEqual(col_letter_to_index('z'), 25)

    def test_double_letters(self):
        self.assertEqual(col_letter_to_index('AA'), 26)
        self.assertEqual(col_letter_to_index('AB'), 27)


# ─── normalize_sheet_date ─────────────────────────────────────────────────────

class NormalizeSheetDateTests(TestCase):
    def test_iso_date(self):
        self.assertEqual(normalize_sheet_date('2026-04-15'), date(2026, 4, 15))

    def test_iso_with_time(self):
        self.assertEqual(normalize_sheet_date('2026-04-15T10:30:00Z'), date(2026, 4, 15))

    def test_dd_mm_yyyy_slash(self):
        self.assertEqual(normalize_sheet_date('15/04/2026'), date(2026, 4, 15))

    def test_dd_mm_yyyy_dash(self):
        self.assertEqual(normalize_sheet_date('15-04-2026'), date(2026, 4, 15))

    def test_dd_mm_yy(self):
        self.assertEqual(normalize_sheet_date('15/04/26'), date(2026, 4, 15))

    def test_yyyy_slash_mm_dd(self):
        self.assertEqual(normalize_sheet_date('2026/04/15'), date(2026, 4, 15))

    def test_spanish_month_name(self):
        result = normalize_sheet_date('15 abril 2026')
        self.assertEqual(result, date(2026, 4, 15))

    def test_spanish_month_abbrev(self):
        result = normalize_sheet_date('15-abr-2026')
        self.assertEqual(result, date(2026, 4, 15))

    def test_excel_serial(self):
        # 44926 = 2023-01-01 in Excel
        result = normalize_sheet_date('44927')
        self.assertIsNotNone(result)
        self.assertIsInstance(result, date)

    def test_empty_string(self):
        self.assertIsNone(normalize_sheet_date(''))

    def test_non_date_string(self):
        self.assertIsNone(normalize_sheet_date('Proveedor ABC'))

    def test_none_input(self):
        self.assertIsNone(normalize_sheet_date(None))


# ─── parse_sheet_date_range ───────────────────────────────────────────────────

class ParseSheetDateRangeTests(TestCase):
    def test_compact_format(self):
        result = parse_sheet_date_range('1-7-03-2025')
        self.assertIsNotNone(result)
        self.assertEqual(result[0], date(2025, 3, 1))
        self.assertEqual(result[1], date(2025, 3, 7))

    def test_al_format(self):
        result = parse_sheet_date_range('1 al 7 de marzo 2025')
        self.assertIsNotNone(result)
        self.assertEqual(result[0].day, 1)
        self.assertEqual(result[1].day, 7)
        self.assertEqual(result[0].month, 3)

    def test_a_format_without_de(self):
        result = parse_sheet_date_range('1 a 7 marzo 2025')
        self.assertIsNotNone(result)
        self.assertEqual(result[0].day, 1)
        self.assertEqual(result[1].day, 7)

    def test_day_range_with_month(self):
        result = parse_sheet_date_range('01-07 mar 2025')
        self.assertIsNotNone(result)
        self.assertEqual(result[0].day, 1)
        self.assertEqual(result[1].day, 7)

    def test_two_full_dates(self):
        result = parse_sheet_date_range('01/03/2025 - 07/03/2025')
        self.assertIsNotNone(result)
        self.assertEqual(result[0], date(2025, 3, 1))
        self.assertEqual(result[1], date(2025, 3, 7))

    def test_single_date_returns_none(self):
        self.assertIsNone(parse_sheet_date_range('15/04/2026'))

    def test_empty_returns_none(self):
        self.assertIsNone(parse_sheet_date_range(''))

    def test_none_returns_none(self):
        self.assertIsNone(parse_sheet_date_range(None))


# ─── cell_matches_term ────────────────────────────────────────────────────────

class CellMatchesTermTests(TestCase):
    def test_simple_string_match(self):
        self.assertTrue(cell_matches_term('PALM77', 'PALM77 hotel'))
        self.assertTrue(cell_matches_term('palm77', 'PALM77 hotel'))

    def test_simple_string_no_match(self):
        self.assertFalse(cell_matches_term('SAN102', 'PALM77 hotel'))

    def test_date_term_matches_iso_cell(self):
        self.assertTrue(cell_matches_term('15/04/2026', '2026-04-15'))

    def test_date_term_matches_formatted_cell(self):
        self.assertTrue(cell_matches_term('15/04/2026', '15-04-2026'))

    def test_date_term_matches_range_cell(self):
        # April 15 falls in a 1-30 April range
        self.assertTrue(cell_matches_term('15/04/2026', '1 al 30 de abril 2026'))

    def test_date_term_outside_range(self):
        self.assertFalse(cell_matches_term('15/05/2026', '1 al 30 de abril 2026'))

    def test_non_date_term_no_string_match(self):
        self.assertFalse(cell_matches_term('XYZ', '2026-04-15'))

    def test_empty_cell_returns_false(self):
        self.assertFalse(cell_matches_term('PALM77', ''))

    def test_spanish_month_term(self):
        self.assertTrue(cell_matches_term('15-abr-2026', '2026-04-15'))


# ─── map_row_to_form ──────────────────────────────────────────────────────────

class MapRowToFormTests(TestCase):
    MAPPING = {'A': 'date', 'B': 'payee', 'C': 'expense', 'D': 'memo'}

    def test_basic_mapping(self):
        row = ['15/04/2026', 'Proveedor A', '1500.00', 'Nota']
        result = map_row_to_form(row, self.MAPPING)
        self.assertEqual(result['date'], '2026-04-15')
        self.assertEqual(result['payee'], 'Proveedor A')
        self.assertEqual(result['expense'], '1500.00')
        self.assertEqual(result['memo'], 'Nota')

    def test_empty_cells_skipped(self):
        row = ['', 'Proveedor A', '1500.00', '']
        result = map_row_to_form(row, self.MAPPING)
        self.assertNotIn('date', result)
        self.assertNotIn('memo', result)
        self.assertIn('payee', result)

    def test_date_from_range_uses_start(self):
        row = ['1-7-03-2025', 'Proveedor', '200', '']
        result = map_row_to_form(row, self.MAPPING)
        self.assertEqual(result['date'], '2025-03-01')

    def test_notes_appended_to_memo(self):
        mapping = {'A': 'memo', 'B': 'notes'}
        row = ['Primera nota', 'Segunda nota']
        result = map_row_to_form(row, mapping)
        self.assertIn('Primera nota', result['memo'])
        self.assertIn('Segunda nota', result['memo'])

    def test_row_shorter_than_mapping(self):
        row = ['15/04/2026']
        result = map_row_to_form(row, self.MAPPING)
        self.assertEqual(result['date'], '2026-04-15')
        self.assertNotIn('payee', result)

    def test_empty_mapping(self):
        row = ['foo', 'bar']
        result = map_row_to_form(row, {})
        self.assertEqual(result, {})

    def test_income_field(self):
        mapping = {'A': 'date', 'B': 'income'}
        row = ['15/04/2026', '5000.00']
        result = map_row_to_form(row, mapping)
        self.assertEqual(result['income'], '5000.00')


# ─── SpreadsheetRowsView ──────────────────────────────────────────────────────

MOCK_SPREADSHEET_DATA = {
    'spreadsheet_name': 'Test File',
    'sheets': [
        {
            'name': 'Abril 2026',
            'rows': [
                ['15/04/2026', 'Proveedor A', '1000'],
                ['20/04/2026', 'Proveedor B', '2000'],
                ['texto libre', 'Sin fecha', '500'],
            ],
        },
        {
            'name': 'Copia de Enero 2025',
            'rows': [
                ['01/01/2025', 'Proveedor C', '300'],
            ],
        },
    ],
}


class SpreadsheetRowsViewTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_returns_all_rows_without_query(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('sheets', response.data)
        total_rows = sum(len(s['rows']) for s in response.data['sheets'])
        self.assertEqual(total_rows, 4)
        self.assertNotIn('match_counts', response.data)

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_copia_de_sorted_last(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        names = [s['name'] for s in response.data['sheets']]
        # "Copia de..." must come after regular sheets
        copia_idx = next(i for i, n in enumerate(names) if n.lower().startswith('copia de'))
        regular_idx = next(i for i, n in enumerate(names) if not n.lower().startswith('copia de'))
        self.assertGreater(copia_idx, regular_idx)

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_keyword_filter_returns_matching_rows(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        # Search for exact unique string that appears in only one row
        response = self.client.get(url, {'q': 'Sin fecha'})
        self.assertEqual(response.status_code, 200)
        sheets = response.data['sheets']
        all_rows = [r for s in sheets for r in s['rows']]
        # Only the one row with "Sin fecha" should be returned
        self.assertEqual(len(all_rows), 1)
        self.assertTrue(any('Sin fecha' in cell for cell in all_rows[0]))

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_keyword_filter_returns_match_counts(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url, {'q': 'Proveedor'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('match_counts', response.data)

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_keyword_no_match_returns_empty_sheets(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url, {'q': 'NADA_QUE_NO_EXISTE'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['sheets'], [])

    @patch('api.views.drive_views.GoogleSheetsService')
    def test_date_keyword_matches_formatted_date_in_cell(self, mock_svc):
        mock_svc.return_value.read_spreadsheet.return_value = MOCK_SPREADSHEET_DATA
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url, {'q': '15/04/2026'})
        self.assertEqual(response.status_code, 200)
        sheets = response.data['sheets']
        self.assertGreater(len(sheets), 0)
        rows = sheets[0]['rows']
        self.assertEqual(len(rows), 1)
        self.assertIn('15/04/2026', rows[0])

    def test_unauthenticated_returns_401(self):
        self.client.logout()
        url = reverse('api:spreadsheet-rows', kwargs={'spreadsheet_id': 'abc'})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 401)


# ─── SpreadsheetMapRowView ────────────────────────────────────────────────────

class SpreadsheetMapRowViewTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.category = ExpenseCategory.objects.create(name='Test Cat', slug='test-cat')
        self.drive_file = CategoryDriveFile.objects.create(
            category=self.category,
            drive_file_id='file123',
            column_mapping={'A': 'date', 'B': 'payee', 'C': 'expense'},
        )
        self.url = reverse('api:sheet-map-row')

    def test_maps_row_correctly(self):
        response = self.client.post(
            self.url,
            {'row': ['15/04/2026', 'Proveedor A', '1500.00'], 'category_id': self.category.id},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['date'], '2026-04-15')
        self.assertEqual(response.data['payee'], 'Proveedor A')
        self.assertEqual(response.data['expense'], '1500.00')

    def test_normalizes_date_from_spanish_format(self):
        response = self.client.post(
            self.url,
            {'row': ['15-abr-2026', 'Proveedor', '500'], 'category_id': self.category.id},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['date'], '2026-04-15')

    def test_missing_row_returns_400(self):
        response = self.client.post(
            self.url,
            {'category_id': self.category.id},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_missing_category_id_returns_400(self):
        response = self.client.post(
            self.url,
            {'row': ['foo', 'bar']},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_invalid_row_type_returns_400(self):
        response = self.client.post(
            self.url,
            {'row': 'not a list', 'category_id': self.category.id},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_category_without_mapping_returns_404(self):
        empty_cat = ExpenseCategory.objects.create(name='Empty', slug='empty')
        CategoryDriveFile.objects.create(
            category=empty_cat,
            drive_file_id='file_empty',
            column_mapping={},
        )
        response = self.client.post(
            self.url,
            {'row': ['foo'], 'category_id': empty_cat.id},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_returns_401(self):
        self.client.logout()
        response = self.client.post(
            self.url,
            {'row': ['foo'], 'category_id': self.category.id},
            format='json',
        )
        self.assertEqual(response.status_code, 401)
