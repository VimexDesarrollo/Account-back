"""
Tests for statement soft-delete (trash) functionality.

Covers: soft-delete, trash list, restore, permanent delete,
visibility rules, and protection against acting on wrong state.
"""
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from api.models import AccountStatement, Property
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


def make_property(**kwargs):
    defaults = dict(
        property_id='TEST01',
        name='Test Property',
        company='vimex',
    )
    defaults.update(kwargs)
    return Property.objects.create(**defaults)


def make_statement(prop, **kwargs):
    defaults = dict(
        property=prop,
        period_start='2025-01-01',
        period_end='2025-01-31',
        status='draft',
    )
    defaults.update(kwargs)
    return AccountStatement.objects.create(**defaults)


# ── Manager tests (ActiveManager & TrashManager) ────────────────────────────────

class ManagerTests(ThrottleDisabledTestCase):
    """Tests for ActiveManager and TrashManager queryset filtering."""

    def setUp(self):
        super().setUp()
        self.prop = make_property()
        self.active_stmt = make_statement(self.prop, period_start='2025-01-01')
        self.trash_stmt = make_statement(self.prop, period_start='2025-02-01', deleted_at=timezone.now())

    def test_objects_manager_excludes_deleted(self):
        """objects manager should only return active statements."""
        ids = [s.id for s in AccountStatement.objects.all()]
        self.assertIn(self.active_stmt.pk, ids)
        self.assertNotIn(self.trash_stmt.pk, ids)

    def test_trash_manager_includes_only_deleted(self):
        """trash manager should only return deleted statements."""
        ids = [s.id for s in AccountStatement.trash.all()]
        self.assertNotIn(self.active_stmt.pk, ids)
        self.assertIn(self.trash_stmt.pk, ids)

    def test_all_objects_manager_includes_all(self):
        """all_objects manager should return active and deleted."""
        ids = [s.id for s in AccountStatement.all_objects.all()]
        self.assertIn(self.active_stmt.pk, ids)
        self.assertIn(self.trash_stmt.pk, ids)

    def test_delete_moves_to_trash(self):
        """After soft-delete, statement should be accessible via trash manager."""
        stmt = make_statement(self.prop, period_start='2025-03-01')

        # Before delete: in objects, not in trash
        self.assertTrue(AccountStatement.objects.filter(pk=stmt.pk).exists())
        self.assertFalse(AccountStatement.trash.filter(pk=stmt.pk).exists())

        # After delete: not in objects, in trash
        stmt.deleted_at = timezone.now()
        stmt.save(update_fields=['deleted_at'])

        self.assertFalse(AccountStatement.objects.filter(pk=stmt.pk).exists())
        self.assertTrue(AccountStatement.trash.filter(pk=stmt.pk).exists())


# ── Soft-delete (DELETE /statements/{id}/) ────────────────────────────────────

class SoftDeleteTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.prop = make_property()
        self.stmt = make_statement(self.prop)

    def test_delete_sets_deleted_at(self):
        url = reverse('api:statement-detail', args=[self.stmt.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 204)
        self.stmt.refresh_from_db()
        self.assertIsNotNone(self.stmt.deleted_at)

    def test_deleted_statement_absent_from_list(self):
        self.stmt.deleted_at = timezone.now()
        self.stmt.save()
        url = reverse('api:statement-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        ids = [s['id'] for s in response.data]
        self.assertNotIn(self.stmt.pk, ids)

    def test_active_statement_present_in_list(self):
        url = reverse('api:statement-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        ids = [s['id'] for s in response.data]
        self.assertIn(self.stmt.pk, ids)

    def test_cannot_get_deleted_statement_via_detail(self):
        self.stmt.deleted_at = timezone.now()
        self.stmt.save()
        url = reverse('api:statement-detail', args=[self.stmt.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_cannot_patch_deleted_statement(self):
        self.stmt.deleted_at = timezone.now()
        self.stmt.save()
        url = reverse('api:statement-detail', args=[self.stmt.pk])
        response = self.client.patch(url, {'notes': 'edit attempt'}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_double_delete_returns_404(self):
        self.stmt.deleted_at = timezone.now()
        self.stmt.save()
        url = reverse('api:statement-detail', args=[self.stmt.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 404)

    def test_delete_nonexistent_returns_404(self):
        url = reverse('api:statement-detail', args=[99999])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_cannot_delete(self):
        self.client.force_authenticate(user=None)
        url = reverse('api:statement-detail', args=[self.stmt.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 401)


# ── Trash list (GET /statements/trash/) ───────────────────────────────────────

class TrashListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.prop = make_property()

    def test_trash_empty_when_nothing_deleted(self):
        make_statement(self.prop)
        url = reverse('api:statement-trash')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_trash_shows_deleted_statements(self):
        stmt = make_statement(self.prop, deleted_at=timezone.now())
        url = reverse('api:statement-trash')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        ids = [s['id'] for s in response.data]
        self.assertIn(stmt.pk, ids)

    def test_trash_does_not_show_active_statements(self):
        active = make_statement(self.prop)
        url = reverse('api:statement-trash')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        ids = [s['id'] for s in response.data]
        self.assertNotIn(active.pk, ids)

    def test_trash_includes_deleted_at_field(self):
        make_statement(self.prop, deleted_at=timezone.now())
        url = reverse('api:statement-trash')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data[0]['deleted_at'])

    def test_unauthenticated_cannot_view_trash(self):
        self.client.force_authenticate(user=None)
        url = reverse('api:statement-trash')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 401)


# ── Restore (POST /statements/{id}/restore/) ─────────────────────────────────

class RestoreTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.prop = make_property()
        self.stmt = make_statement(self.prop, deleted_at=timezone.now())

    def test_restore_clears_deleted_at(self):
        url = reverse('api:statement-restore', args=[self.stmt.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.stmt.refresh_from_db()
        self.assertIsNone(self.stmt.deleted_at)

    def test_restore_returns_statement_data(self):
        url = reverse('api:statement-restore', args=[self.stmt.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], self.stmt.pk)
        self.assertIsNone(response.data['deleted_at'])

    def test_restored_statement_appears_in_active_list(self):
        url = reverse('api:statement-restore', args=[self.stmt.pk])
        self.client.post(url)
        list_url = reverse('api:statement-list')
        response = self.client.get(list_url)
        ids = [s['id'] for s in response.data]
        self.assertIn(self.stmt.pk, ids)

    def test_restore_active_statement_returns_404(self):
        active = make_statement(self.prop, period_start='2025-02-01', period_end='2025-02-28')
        url = reverse('api:statement-restore', args=[active.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 404)

    def test_restore_nonexistent_returns_404(self):
        url = reverse('api:statement-restore', args=[99999])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_cannot_restore(self):
        self.client.force_authenticate(user=None)
        url = reverse('api:statement-restore', args=[self.stmt.pk])
        response = self.client.post(url)
        self.assertEqual(response.status_code, 401)


# ── Permanent delete (DELETE /statements/{id}/permanent/) ────────────────────

class PermanentDeleteTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.prop = make_property()
        self.stmt = make_statement(self.prop, deleted_at=timezone.now())

    def test_permanent_delete_removes_record(self):
        pk = self.stmt.pk
        url = reverse('api:statement-permanent-delete', args=[pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(AccountStatement.objects.filter(pk=pk).exists())

    def test_permanent_delete_active_statement_returns_404(self):
        active = make_statement(self.prop, period_start='2025-03-01', period_end='2025-03-31')
        url = reverse('api:statement-permanent-delete', args=[active.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 404)
        self.assertTrue(AccountStatement.objects.filter(pk=active.pk).exists())

    def test_permanent_delete_nonexistent_returns_404(self):
        url = reverse('api:statement-permanent-delete', args=[99999])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_cannot_permanently_delete(self):
        self.client.force_authenticate(user=None)
        url = reverse('api:statement-permanent-delete', args=[self.stmt.pk])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, 401)
