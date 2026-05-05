"""
Tests for the Owner Sync from Drive feature.

Covers:
- Permissions (contadora → 403, admin → 200/201, superadmin → 200)
- Config GET returns null when no config exists
- Config PATCH saves and updates
- Preview: email exact match, fuzzy name match, no match
- Preview: rows without identifier value are skipped
- Preview: only includes rows with actual changes
- Apply: updates correct fields only
- Apply: validates via OwnerSerializer (bad phone → 400)
- Apply: unknown owner_id → 400
"""
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from api.models import Owner, OwnerSyncConfig, Property
from users.models import User


def make_user(email, role, google_subject=None):
    u = User(email=email, first_name='Test', last_name='User', role=role)
    u.google_subject = google_subject or email
    u.set_unusable_password()
    u.save()
    return u


FAKE_SHEET_DATA = {
    'spreadsheet_name': 'INFO CONTACTO',
    'sheets': [{
        'name': 'Propietarios',
        'rows': [
            ['Juan García', 'juan@example.com', '', '+52 984 123 4567', 'MEXICANO'],
            ['Unknown Person', 'nobody@example.com', '', '+1 555 000 0000', ''],
            ['', '', '', '', ''],  # empty identifier row — should be skipped
        ],
    }],
}


class OwnerSyncPermissionsTests(TestCase):
    def setUp(self):
        self.contadora = make_user('c@vimex.mx', 'contadora', 'c-sub')
        self.admin = make_user('a@vimex.mx', 'admin', 'a-sub')
        self.superadmin = make_user('sa@vimex.mx', 'superadmin', 'sa-sub')

    def _client(self, user):
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    # ── Config GET ────────────────────────────────────────────────────────

    def test_config_get_unauthenticated_401(self):
        resp = APIClient().get(reverse('api:owner-sync-config'))
        self.assertEqual(resp.status_code, 401)

    def test_config_get_contadora_403(self):
        resp = self._client(self.contadora).get(reverse('api:owner-sync-config'))
        self.assertEqual(resp.status_code, 403)

    def test_config_get_admin_200(self):
        resp = self._client(self.admin).get(reverse('api:owner-sync-config'))
        self.assertEqual(resp.status_code, 200)

    def test_config_get_returns_null_when_empty(self):
        resp = self._client(self.admin).get(reverse('api:owner-sync-config'))
        self.assertIsNone(resp.data)

    # ── Config PATCH ──────────────────────────────────────────────────────

    def test_config_patch_contadora_403(self):
        resp = self._client(self.contadora).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': 'abc', 'drive_file_name': 'Test',
            'identifier_column': 'B', 'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        }, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_config_patch_admin_403(self):
        resp = self._client(self.admin).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': 'abc', 'drive_file_name': 'Test',
            'identifier_column': 'B', 'identifier_type': 'email',
            'field_mappings': [],
        }, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_config_patch_superadmin_saves(self):
        resp = self._client(self.superadmin).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': '1abc',
            'drive_file_name': 'INFO CONTACTO',
            'identifier_column': 'B',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        }, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(OwnerSyncConfig.objects.count(), 1)
        config = OwnerSyncConfig.objects.first()
        self.assertEqual(config.drive_file_id, '1abc')
        self.assertEqual(config.updated_by, self.superadmin)

    def test_config_patch_invalid_identifier_type(self):
        resp = self._client(self.superadmin).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': 'abc',
            'drive_file_name': 'Test',
            'identifier_column': 'A',
            'identifier_type': 'invalid_type',
            'field_mappings': [],
        }, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_config_patch_invalid_field_mapping_field(self):
        resp = self._client(self.superadmin).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': 'abc',
            'drive_file_name': 'Test',
            'identifier_column': 'A',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'nonexistent_field'}],
        }, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_config_patch_updates_existing(self):
        OwnerSyncConfig.objects.create(
            drive_file_id='old', drive_file_name='Old File',
            identifier_column='A', identifier_type='email', field_mappings=[],
        )
        resp = self._client(self.superadmin).patch(reverse('api:owner-sync-config'), {
            'drive_file_id': 'new',
        }, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(OwnerSyncConfig.objects.count(), 1)
        self.assertEqual(OwnerSyncConfig.objects.first().drive_file_id, 'new')

    # ── Preview ───────────────────────────────────────────────────────────

    def _preview(self, client, payload):
        return client.post(reverse('api:owner-sync-preview'), payload, format='json')

    def test_preview_contadora_403(self):
        resp = self._preview(self._client(self.contadora), {
            'drive_file_id': 'abc', 'identifier_column': 'B',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        })
        self.assertEqual(resp.status_code, 403)

    @patch('users.services.GoogleSheetsService')
    def test_preview_email_exact_match(self, MockSheets):
        MockSheets.return_value.read_spreadsheet.return_value = FAKE_SHEET_DATA
        owner = Owner.objects.create(name='Juan García', email='juan@example.com', telefono='')

        resp = self._preview(self._client(self.admin), {
            'drive_file_id': 'abc',
            'identifier_column': 'B',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data['exact_matches']), 1)
        match = resp.data['exact_matches'][0]
        self.assertEqual(match['owner']['id'], owner.id)
        self.assertEqual(match['identifier_value'], 'juan@example.com')
        self.assertEqual(match['changes'][0]['field'], 'telefono')
        self.assertEqual(match['changes'][0]['incoming'], '+52 984 123 4567')

    @patch('users.services.GoogleSheetsService')
    def test_preview_email_no_match(self, MockSheets):
        MockSheets.return_value.read_spreadsheet.return_value = FAKE_SHEET_DATA
        # nobody@example.com has no owner in DB

        resp = self._preview(self._client(self.admin), {
            'drive_file_id': 'abc',
            'identifier_column': 'B',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        })
        self.assertEqual(resp.status_code, 200)
        no_match_identifiers = [m['identifier_value'] for m in resp.data['no_matches']]
        self.assertIn('nobody@example.com', no_match_identifiers)

    @patch('users.services.GoogleSheetsService')
    def test_preview_skips_empty_identifier_rows(self, MockSheets):
        MockSheets.return_value.read_spreadsheet.return_value = FAKE_SHEET_DATA

        resp = self._preview(self._client(self.admin), {
            'drive_file_id': 'abc',
            'identifier_column': 'B',
            'identifier_type': 'email',
            'field_mappings': [{'column': 'D', 'field': 'telefono'}],
        })
        self.assertEqual(resp.status_code, 200)
        # Row with empty B column must never appear
        all_identifiers = (
            [m['identifier_value'] for m in resp.data['exact_matches']]
            + [m['identifier_value'] for m in resp.data['no_matches']]
            + [m['identifier_value'] for m in resp.data['fuzzy_matches']]
        )
        self.assertNotIn('', all_identifiers)

    @patch('users.services.GoogleSheetsService')
    def test_preview_fuzzy_name_match(self, MockSheets):
        fuzzy_data = {
            'spreadsheet_name': 'INFO',
            'sheets': [{'name': 'Sheet1', 'rows': [
                ['German Andrade Garza', '+52 664 111 2222', 'MEXICANO'],
            ]}],
        }
        MockSheets.return_value.read_spreadsheet.return_value = fuzzy_data
        owner = Owner.objects.create(name='German Andrade', email='gandrade@example.com', telefono='')

        resp = self._preview(self._client(self.admin), {
            'drive_file_id': 'abc',
            'identifier_column': 'A',
            'identifier_type': 'name',
            'field_mappings': [{'column': 'B', 'field': 'telefono'}],
        })
        self.assertEqual(resp.status_code, 200)
        fuzzy = resp.data['fuzzy_matches']
        self.assertTrue(len(fuzzy) >= 1)
        top_suggestion = fuzzy[0]['suggestions'][0]
        self.assertEqual(top_suggestion['owner']['id'], owner.id)
        self.assertGreaterEqual(top_suggestion['score'], 0.45)

    def test_preview_missing_required_field_400(self):
        resp = self._preview(self._client(self.admin), {
            'drive_file_id': 'abc',
            # missing identifier_column, identifier_type, field_mappings
        })
        self.assertEqual(resp.status_code, 400)

    # ── Apply ─────────────────────────────────────────────────────────────

    def _apply(self, client, payload):
        return client.post(reverse('api:owner-sync-apply'), payload, format='json')

    def test_apply_contadora_403(self):
        resp = self._apply(self._client(self.contadora), {'changes': []})
        self.assertEqual(resp.status_code, 403)

    def test_apply_updates_correct_fields(self):
        owner = Owner.objects.create(name='Ana López', email='ana@example.com', telefono='', nacionalidad='')
        resp = self._apply(self._client(self.admin), {
            'changes': [{'owner_id': owner.id, 'updates': {'telefono': '+52 984 111 2233'}}],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['updated'], 1)
        owner.refresh_from_db()
        # OwnerSerializer normalizes E.164 format for phone with +
        self.assertTrue(owner.telefono.startswith('+'))

    def test_apply_does_not_touch_unlisted_fields(self):
        owner = Owner.objects.create(
            name='Carlos Ruiz', email='carlos@example.com',
            telefono='', nacionalidad='MEXICANO',
        )
        resp = self._apply(self._client(self.admin), {
            'changes': [{'owner_id': owner.id, 'updates': {'telefono': '+52 984 999 8877'}}],
        })
        self.assertEqual(resp.status_code, 200)
        owner.refresh_from_db()
        self.assertEqual(owner.nacionalidad, 'MEXICANO')

    def test_apply_invalid_phone_returns_400(self):
        owner = Owner.objects.create(name='Test Owner', email='to@example.com')
        resp = self._apply(self._client(self.admin), {
            'changes': [{'owner_id': owner.id, 'updates': {'telefono': '+invalid'}}],
        })
        self.assertEqual(resp.status_code, 400)

    def test_apply_unknown_owner_id_returns_400(self):
        resp = self._apply(self._client(self.admin), {
            'changes': [{'owner_id': 99999, 'updates': {'telefono': '+52 984 000 0000'}}],
        })
        self.assertEqual(resp.status_code, 400)

    def test_apply_disallows_non_syncable_fields(self):
        owner = Owner.objects.create(name='Test 2', email='t2@example.com')
        resp = self._apply(self._client(self.admin), {
            'changes': [{'owner_id': owner.id, 'updates': {'name': 'Hacked'}}],
        })
        self.assertEqual(resp.status_code, 400)

    def test_apply_empty_changes_list_400(self):
        resp = self._apply(self._client(self.admin), {'changes': []})
        self.assertEqual(resp.status_code, 400)
