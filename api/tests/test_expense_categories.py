"""
Tests for ExpenseCategory views and CategoryAutofillView.
Covers: list, link/unlink files (permissions), autofill logic.
"""
import io
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.urls import reverse

from api.models import AccountStatement, CategoryDriveFile, ExpenseCategory, Property, StatementSection
from users.models import User
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_admin(email='admin@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.ADMIN)


def make_superadmin(email='super@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.SUPERADMIN)


def make_contadora(email='conta@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.CONTADORA)


# ── GET /api/expense-categories/ ─────────────────────────────────────────────

class ExpenseCategoryListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """Any authenticated user can list categories."""

    def test_returns_seeded_categories(self):
        response = self.client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 200)
        slugs = [cat['slug'] for cat in response.data]
        self.assertIn('property_management', slugs)
        self.assertIn('housekeeping', slugs)
        self.assertIn('mantenimiento', slugs)
        self.assertEqual(len(response.data), 9)

    def test_includes_drive_files_field(self):
        response = self.client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 200)
        for cat in response.data:
            self.assertIn('drive_files', cat)

    def test_unauthenticated_is_rejected(self):
        from rest_framework.test import APIClient
        client = APIClient()
        response = client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 401)


# ── POST /api/expense-categories/<id>/files/ ──────────────────────────────────

class CategoryDriveFileLinkTests(TestCase):
    """Only admin/superadmin can link Drive files."""

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.pm = ExpenseCategory.objects.get(slug='property_management')

    def _post(self, user, payload):
        self.client.force_authenticate(user=user)
        return self.client.post(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            payload,
            format='json',
        )

    def test_admin_can_link_file(self):
        admin = make_admin()
        response = self._post(admin, {'drive_file_id': 'FILE_123', 'drive_file_name': 'PM 2025'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['drive_file_id'], 'FILE_123')
        self.assertTrue(CategoryDriveFile.objects.filter(category=self.pm, drive_file_id='FILE_123').exists())

    def test_superadmin_can_link_file(self):
        sup = make_superadmin()
        response = self._post(sup, {'drive_file_id': 'FILE_456', 'drive_file_name': 'PM 2026'})
        self.assertEqual(response.status_code, 201)

    def test_contadora_cannot_link_file(self):
        conta = make_contadora()
        response = self._post(conta, {'drive_file_id': 'FILE_789'})
        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_cannot_link_file(self):
        from rest_framework.test import APIClient
        response = APIClient().post(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {'drive_file_id': 'FILE_000'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_duplicate_link_returns_200(self):
        admin = make_admin()
        self._post(admin, {'drive_file_id': 'FILE_DUP'})
        response = self._post(admin, {'drive_file_id': 'FILE_DUP'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CategoryDriveFile.objects.filter(category=self.pm, drive_file_id='FILE_DUP').count(), 1)

    def test_missing_file_id_returns_400(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.post(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {'drive_file_id': '   '},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_nonexistent_category_returns_404(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.post(
            reverse('api:expense-category-files', args=[999999]),
            {'drive_file_id': 'FILE_X'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)


# ── DELETE /api/expense-categories/<id>/files/ ────────────────────────────────

class CategoryDriveFileUnlinkTests(TestCase):
    """Only admin/superadmin can unlink Drive files."""

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.pm = ExpenseCategory.objects.get(slug='property_management')
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='FILE_TO_DEL', drive_file_name='PM')

    def test_admin_can_unlink_file(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.delete(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {'drive_file_id': 'FILE_TO_DEL'},
            format='json',
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(CategoryDriveFile.objects.filter(drive_file_id='FILE_TO_DEL').exists())

    def test_contadora_cannot_unlink(self):
        conta = make_contadora()
        self.client.force_authenticate(user=conta)
        response = self.client.delete(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {'drive_file_id': 'FILE_TO_DEL'},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_unlink_nonexistent_file_returns_404(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.delete(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {'drive_file_id': 'DOES_NOT_EXIST'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_unlink_without_file_id_returns_400(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.delete(
            reverse('api:expense-category-files', args=[self.pm.pk]),
            {},
            format='json',
        )
        self.assertEqual(response.status_code, 400)


# ── PATCH /api/expense-categories/<id>/files/ (column_mapping) ───────────────

class ColumnMappingTests(TestCase):
    """PATCH column_mapping on a linked Drive file."""

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.pm = ExpenseCategory.objects.get(slug='property_management')
        self.linked = CategoryDriveFile.objects.create(
            category=self.pm, drive_file_id='FILE1', drive_file_name='PM 2026'
        )

    def _url(self):
        return reverse('api:expense-category-files', args=[self.pm.pk])

    def test_admin_can_update_column_mapping(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'column_mapping': {'A': 'date', 'F': 'expense'}},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.linked.refresh_from_db()
        self.assertEqual(self.linked.column_mapping, {'A': 'date', 'F': 'expense'})

    def test_contadora_cannot_update_column_mapping(self):
        conta = make_contadora()
        self.client.force_authenticate(user=conta)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'column_mapping': {'A': 'date'}},
            format='json',
        )
        self.assertEqual(response.status_code, 403)

    def test_invalid_field_value_returns_400(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'column_mapping': {'A': 'invalid_field'}},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_property_fields_accepted(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        mapping = {'A': 'property_code', 'B': 'property_name', 'C': 'nom_code', 'D': 'city', 'E': 'zone'}
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'column_mapping': mapping},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.linked.refresh_from_db()
        self.assertEqual(self.linked.column_mapping, mapping)

    def test_owner_fields_accepted(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        mapping = {'A': 'owner_name', 'B': 'owner_email'}
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'column_mapping': mapping},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.linked.refresh_from_db()
        self.assertEqual(self.linked.column_mapping, mapping)

    def test_nonexistent_file_returns_404(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'NO_EXIST', 'column_mapping': {}},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_list_includes_column_mapping(self):
        self.linked.column_mapping = {'B': 'payee'}
        self.linked.save()
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 200)
        pm_data = next(c for c in response.data if c['slug'] == 'property_management')
        self.assertEqual(pm_data['drive_files'][0]['column_mapping'], {'B': 'payee'})


# ── PATCH /api/expense-categories/<id>/files/ (frozen_rows & frozen_columns) ──

class CategoryDriveFileFreezeTests(TestCase):
    """PATCH frozen_rows and frozen_columns on a linked Drive file."""

    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.pm = ExpenseCategory.objects.get(slug='property_management')
        self.linked = CategoryDriveFile.objects.create(
            category=self.pm, drive_file_id='FILE1', drive_file_name='PM 2026'
        )

    def _url(self):
        return reverse('api:expense-category-files', args=[self.pm.pk])

    def test_patch_frozen_columns_persists(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'frozen_columns': 3},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.linked.refresh_from_db()
        self.assertEqual(self.linked.frozen_columns, 3)

    def test_patch_frozen_rows_persists(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'frozen_rows': 2},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.linked.refresh_from_db()
        self.assertEqual(self.linked.frozen_rows, 2)

    def test_frozen_columns_negative_rejected(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'frozen_columns': -1},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_frozen_rows_over_max_rejected(self):
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'frozen_rows': 11},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_frozen_defaults_to_zero(self):
        new_file = CategoryDriveFile.objects.create(
            category=self.pm, drive_file_id='FILE2', drive_file_name='New File'
        )
        self.assertEqual(new_file.frozen_rows, 0)
        self.assertEqual(new_file.frozen_columns, 0)

    def test_freeze_included_in_get_response(self):
        self.linked.frozen_rows = 2
        self.linked.frozen_columns = 3
        self.linked.save()
        admin = make_admin()
        self.client.force_authenticate(user=admin)
        response = self.client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 200)
        pm_data = next(c for c in response.data if c['slug'] == 'property_management')
        file_data = pm_data['drive_files'][0]
        self.assertEqual(file_data['frozen_rows'], 2)
        self.assertEqual(file_data['frozen_columns'], 3)

    def test_contadora_cannot_patch_freeze(self):
        conta = make_contadora()
        self.client.force_authenticate(user=conta)
        response = self.client.patch(
            self._url(),
            {'drive_file_id': 'FILE1', 'frozen_columns': 2},
            format='json',
        )
        self.assertEqual(response.status_code, 403)


# ── POST /api/expense-categories/<id>/autofill/ ───────────────────────────────

class CategoryAutofillTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.pm = ExpenseCategory.objects.get(slug='property_management')
        self.prop = Property.objects.create(name='Anah A4', company='vimex', nom_code='ANAHA4')
        stmt = AccountStatement.objects.create(
            property=self.prop, period_start='2026-03-01', period_end='2026-03-31'
        )
        self.section = StatementSection.objects.create(
            statement=stmt, section_type='expenses', currency='MXN',
            period_start='2026-03-01', period_end='2026-03-31',
        )

    def _url(self):
        return reverse('api:expense-category-autofill', args=[self.pm.pk])

    def test_no_drive_files_returns_400(self):
        response = self.client.post(self._url(), {'section_id': self.section.pk}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('archivos', response.data['detail'])

    def test_unsupported_category_returns_400(self):
        other = ExpenseCategory.objects.get(slug='housekeeping')
        url = reverse('api:expense-category-autofill', args=[other.pk])
        response = self.client.post(url, {'section_id': self.section.pk}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_missing_section_id_returns_400(self):
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        response = self.client.post(self._url(), {}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_nonexistent_section_returns_404(self):
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        response = self.client.post(self._url(), {'section_id': 999999}, format='json')
        self.assertEqual(response.status_code, 404)

    @patch('api.views.statement_views.GoogleSheetsService')
    def test_successful_autofill(self, MockSheets):
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1', drive_file_name='PM 2025')
        MockSheets.return_value.get_pm_fee_mxn.return_value = '2437.93'

        response = self.client.post(self._url(), {'section_id': self.section.pk}, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['expense'], '2437.93')
        MockSheets.return_value.get_pm_fee_mxn.assert_called_once_with(
            'F1', 'ANAHA4', date(2026, 3, 1)
        )

    @patch('api.views.statement_views.GoogleSheetsService')
    def test_drive_error_returns_404(self, MockSheets):
        from users.services import GoogleSheetsError
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        MockSheets.return_value.get_pm_fee_mxn.side_effect = GoogleSheetsError('No encontrado')

        response = self.client.post(self._url(), {'section_id': self.section.pk}, format='json')

        self.assertEqual(response.status_code, 404)
        self.assertIn('errors', response.data)

    @patch('api.views.statement_views.GoogleSheetsService')
    def test_uses_nom_code_over_property_id(self, MockSheets):
        """nom_code takes priority over property_id for unit matching."""
        self.prop.nom_code = 'ANAHA4'
        self.prop.property_id = 'PROP-001'
        self.prop.save()

        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        MockSheets.return_value.get_pm_fee_mxn.return_value = '2828.00'

        self.client.post(self._url(), {'section_id': self.section.pk}, format='json')

        args, _ = MockSheets.return_value.get_pm_fee_mxn.call_args
        self.assertEqual(args[1], 'ANAHA4')

    @patch('api.views.statement_views.GoogleSheetsService')
    def test_falls_back_to_property_id_when_no_nom_code(self, MockSheets):
        self.prop.nom_code = ''
        self.prop.property_id = 'PROP-001'
        self.prop.save()

        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        MockSheets.return_value.get_pm_fee_mxn.return_value = '1800.00'

        self.client.post(self._url(), {'section_id': self.section.pk}, format='json')

        args, _ = MockSheets.return_value.get_pm_fee_mxn.call_args
        self.assertEqual(args[1], 'PROP-001')

    def test_unauthenticated_cannot_autofill(self):
        from rest_framework.test import APIClient
        CategoryDriveFile.objects.create(category=self.pm, drive_file_id='F1')
        response = APIClient().post(self._url(), {'section_id': self.section.pk}, format='json')
        self.assertEqual(response.status_code, 401)


# ── PATCH /api/expense-categories/<id>/step-sequence/ ────────────────────────

class CategoryStepSequenceTests(ThrottleDisabledTestCase):
    """Save and retrieve step sequences for the chained-search modal."""

    def setUp(self):
        super().setUp()
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.pm = ExpenseCategory.objects.get(slug='property_management')

    def _url(self, pk=None):
        return reverse('api:expense-category-step-sequence', args=[pk or self.pm.pk])

    def _patch(self, user, payload, pk=None):
        self.client.force_authenticate(user=user)
        return self.client.patch(self._url(pk), payload, format='json')

    def test_authenticated_user_can_save_sequence(self):
        conta = make_contadora()
        sequence = [
            {'primaryFileId': 'FILE_A', 'fallbackFileId': None},
            {'primaryFileId': 'FILE_B', 'fallbackFileId': 'FILE_C'},
        ]
        response = self._patch(conta, {'step_sequence': sequence})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['step_sequence'], sequence)
        self.pm.refresh_from_db()
        self.assertEqual(self.pm.step_sequence, sequence)

    def test_empty_list_clears_sequence(self):
        self.pm.step_sequence = [{'primaryFileId': 'FILE_X', 'fallbackFileId': None}]
        self.pm.save()
        conta = make_contadora()
        response = self._patch(conta, {'step_sequence': []})
        self.assertEqual(response.status_code, 200)
        self.pm.refresh_from_db()
        self.assertEqual(self.pm.step_sequence, [])

    def test_sequence_returned_in_category_list(self):
        self.pm.step_sequence = [{'primaryFileId': 'FILE_A', 'fallbackFileId': None}]
        self.pm.save()
        conta = make_contadora()
        self.client.force_authenticate(user=conta)
        response = self.client.get(reverse('api:expense-category-list'))
        self.assertEqual(response.status_code, 200)
        pm_data = next(c for c in response.data if c['slug'] == 'property_management')
        self.assertEqual(pm_data['step_sequence'], [{'primaryFileId': 'FILE_A', 'fallbackFileId': None}])

    def test_non_list_payload_returns_400(self):
        conta = make_contadora()
        response = self._patch(conta, {'step_sequence': 'not-a-list'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('lista', response.data['detail'])

    def test_non_dict_item_returns_400(self):
        conta = make_contadora()
        response = self._patch(conta, {'step_sequence': ['FILE_A']})
        self.assertEqual(response.status_code, 400)
        self.assertIn('objeto', response.data['detail'])

    def test_missing_keys_returns_400(self):
        conta = make_contadora()
        response = self._patch(conta, {'step_sequence': [{'primaryFileId': 'FILE_A'}]})
        self.assertEqual(response.status_code, 400)
        self.assertIn('fallbackFileId', response.data['detail'])

    def test_nonexistent_category_returns_404(self):
        conta = make_contadora()
        response = self._patch(conta, {'step_sequence': []}, pk=999999)
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        response = APIClient().patch(self._url(), {'step_sequence': []}, format='json')
        self.assertEqual(response.status_code, 401)
