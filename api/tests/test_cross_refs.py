"""
Tests for FileCrossReference views.
Covers: list, create, delete, permissions, join_fields calculation, edge cases.
"""
from django.test import TestCase
from django.urls import reverse

from api.models import CategoryDriveFile, ExpenseCategory, FileCrossReference
from rest_framework.test import APIClient
from users.models import User

from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


# ── Helpers ────────────────────────────────────────────────────────────────────

def make_admin(email='admin@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.ADMIN)


def make_superadmin(email='super@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.SUPERADMIN)


def make_contadora(email='conta@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.CONTADORA)


def make_category(slug='test_cat', name='Test Category'):
    cat, _ = ExpenseCategory.objects.get_or_create(slug=slug, defaults={'name': name, 'sort_order': 99})
    return cat


def make_drive_file(category, drive_id, name='', mapping=None):
    return CategoryDriveFile.objects.create(
        category=category,
        drive_file_id=drive_id,
        drive_file_name=name or drive_id,
        column_mapping=mapping or {},
    )


LIST_URL = 'api:cross-ref-list'
DETAIL_URL = 'api:cross-ref-detail'


# ── GET /api/cross-refs/?source_file=<id> ─────────────────────────────────────

class CrossRefListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """Any authenticated user can list cross-refs for a source file."""

    def setUp(self):
        super().setUp()
        cat = make_category()
        self.src = make_drive_file(cat, 'src-001', mapping={'A': 'date', 'B': 'payee'})
        self.tgt = make_drive_file(cat, 'tgt-001', name='Target File', mapping={'C': 'date', 'D': 'expense'})
        self.ref = FileCrossReference.objects.create(source_file=self.src, target_file=self.tgt)

    def test_returns_refs_for_source_file(self):
        resp = self.client.get(reverse(LIST_URL), {'source_file': self.src.pk})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['id'], self.ref.pk)

    def test_includes_target_file_name(self):
        resp = self.client.get(reverse(LIST_URL), {'source_file': self.src.pk})
        self.assertEqual(resp.data[0]['target_file_name'], 'Target File')

    def test_join_fields_are_intersection_of_mappings(self):
        # src maps A=date, B=payee; tgt maps C=date, D=expense → shared: date
        resp = self.client.get(reverse(LIST_URL), {'source_file': self.src.pk})
        self.assertEqual(resp.data[0]['join_fields'], ['date'])

    def test_join_fields_multiple_shared(self):
        cat = make_category(slug='cat2')
        src2 = make_drive_file(cat, 'src-002', mapping={'A': 'date', 'B': 'payee', 'C': 'income'})
        tgt2 = make_drive_file(cat, 'tgt-002', mapping={'X': 'date', 'Y': 'payee', 'Z': 'expense'})
        FileCrossReference.objects.create(source_file=src2, target_file=tgt2)
        resp = self.client.get(reverse(LIST_URL), {'source_file': src2.pk})
        self.assertIn('date', resp.data[0]['join_fields'])
        self.assertIn('payee', resp.data[0]['join_fields'])
        self.assertNotIn('income', resp.data[0]['join_fields'])

    def test_join_fields_empty_when_no_shared_fields(self):
        cat = make_category(slug='cat3')
        src3 = make_drive_file(cat, 'src-003', mapping={'A': 'income'})
        tgt3 = make_drive_file(cat, 'tgt-003', mapping={'A': 'expense'})
        FileCrossReference.objects.create(source_file=src3, target_file=tgt3)
        resp = self.client.get(reverse(LIST_URL), {'source_file': src3.pk})
        self.assertEqual(resp.data[0]['join_fields'], [])

    def test_missing_source_file_returns_400(self):
        resp = self.client.get(reverse(LIST_URL))
        self.assertEqual(resp.status_code, 400)

    def test_invalid_source_file_returns_400(self):
        resp = self.client.get(reverse(LIST_URL), {'source_file': 'not-an-int'})
        self.assertEqual(resp.status_code, 400)

    def test_nonexistent_source_file_returns_empty_list(self):
        resp = self.client.get(reverse(LIST_URL), {'source_file': 99999})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, [])

    def test_unauthenticated_rejected(self):
        client = APIClient()
        resp = client.get(reverse(LIST_URL), {'source_file': self.src.pk})
        self.assertEqual(resp.status_code, 401)


# ── POST /api/cross-refs/ ─────────────────────────────────────────────────────

class CrossRefCreateTests(TestCase):
    """Only admin/superadmin can create cross-references."""

    def setUp(self):
        cat = make_category(slug='cat_create')
        self.src = make_drive_file(cat, 'c-src', mapping={'A': 'date'})
        self.tgt = make_drive_file(cat, 'c-tgt', mapping={'B': 'date'})

    def _post(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client.post(reverse(LIST_URL), {
            'source_file': self.src.pk,
            'target_file': self.tgt.pk,
        })

    def test_admin_can_create(self):
        resp = self._post(make_admin())
        self.assertEqual(resp.status_code, 201)
        self.assertIn('join_fields', resp.data)

    def test_superadmin_can_create(self):
        resp = self._post(make_superadmin())
        self.assertEqual(resp.status_code, 201)

    def test_contadora_is_forbidden(self):
        resp = self._post(make_contadora())
        self.assertEqual(resp.status_code, 403)

    def test_unauthenticated_rejected(self):
        client = APIClient()
        resp = client.post(reverse(LIST_URL), {'source_file': self.src.pk, 'target_file': self.tgt.pk})
        self.assertEqual(resp.status_code, 401)

    def test_duplicate_returns_409(self):
        admin = make_admin('admin2@vimex.mx')
        self._post(admin)
        resp = self._post(admin)
        self.assertEqual(resp.status_code, 409)

    def test_self_reference_returns_400(self):
        admin = make_admin('admin3@vimex.mx')
        client = APIClient()
        client.force_authenticate(user=admin)
        resp = client.post(reverse(LIST_URL), {
            'source_file': self.src.pk,
            'target_file': self.src.pk,
        })
        self.assertEqual(resp.status_code, 400)

    def test_missing_source_file_returns_400(self):
        admin = make_admin('admin4@vimex.mx')
        client = APIClient()
        client.force_authenticate(user=admin)
        resp = client.post(reverse(LIST_URL), {'target_file': self.tgt.pk})
        self.assertEqual(resp.status_code, 400)

    def test_invalid_target_file_returns_400(self):
        admin = make_admin('admin5@vimex.mx')
        client = APIClient()
        client.force_authenticate(user=admin)
        resp = client.post(reverse(LIST_URL), {
            'source_file': self.src.pk,
            'target_file': 99999,
        })
        self.assertEqual(resp.status_code, 400)


# ── DELETE /api/cross-refs/<pk>/ ──────────────────────────────────────────────

class CrossRefDeleteTests(TestCase):
    """Only admin/superadmin can delete cross-references."""

    def setUp(self):
        cat = make_category(slug='cat_delete')
        src = make_drive_file(cat, 'd-src')
        tgt = make_drive_file(cat, 'd-tgt')
        self.ref = FileCrossReference.objects.create(source_file=src, target_file=tgt)

    def _delete(self, user, pk=None):
        client = APIClient()
        client.force_authenticate(user=user)
        return client.delete(reverse(DETAIL_URL, kwargs={'pk': pk or self.ref.pk}))

    def test_admin_can_delete(self):
        resp = self._delete(make_admin('del-admin@vimex.mx'))
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(FileCrossReference.objects.filter(pk=self.ref.pk).exists())

    def test_superadmin_can_delete(self):
        resp = self._delete(make_superadmin('del-super@vimex.mx'))
        self.assertEqual(resp.status_code, 204)

    def test_contadora_is_forbidden(self):
        resp = self._delete(make_contadora('del-conta@vimex.mx'))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(FileCrossReference.objects.filter(pk=self.ref.pk).exists())

    def test_unauthenticated_rejected(self):
        client = APIClient()
        resp = client.delete(reverse(DETAIL_URL, kwargs={'pk': self.ref.pk}))
        self.assertEqual(resp.status_code, 401)

    def test_nonexistent_returns_404(self):
        resp = self._delete(make_admin('del-admin2@vimex.mx'), pk=99999)
        self.assertEqual(resp.status_code, 404)


# ── Model constraint ──────────────────────────────────────────────────────────

class CrossRefModelTests(TestCase):
    def test_unique_together_enforced(self):
        from django.db import IntegrityError
        cat = make_category(slug='cat_model')
        src = make_drive_file(cat, 'm-src')
        tgt = make_drive_file(cat, 'm-tgt')
        FileCrossReference.objects.create(source_file=src, target_file=tgt)
        with self.assertRaises(IntegrityError):
            FileCrossReference.objects.create(source_file=src, target_file=tgt)

    def test_cascade_delete_on_source_file(self):
        cat = make_category(slug='cat_cascade_src')
        src = make_drive_file(cat, 'cs-src')
        tgt = make_drive_file(cat, 'cs-tgt')
        ref = FileCrossReference.objects.create(source_file=src, target_file=tgt)
        src.delete()
        self.assertFalse(FileCrossReference.objects.filter(pk=ref.pk).exists())

    def test_cascade_delete_on_target_file(self):
        cat = make_category(slug='cat_cascade_tgt')
        src = make_drive_file(cat, 'ct-src')
        tgt = make_drive_file(cat, 'ct-tgt')
        ref = FileCrossReference.objects.create(source_file=src, target_file=tgt)
        tgt.delete()
        self.assertFalse(FileCrossReference.objects.filter(pk=ref.pk).exists())
