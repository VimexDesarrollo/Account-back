"""
Tests for AccountStatement, StatementSection and StatementLine views.
"""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from api.models import AccountStatement, Property, StatementLine, StatementSection
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_statement(prop, start='2026-03-01', end='2026-03-31', **kwargs):
    return AccountStatement.objects.create(
        property=prop, period_start=start, period_end=end, **kwargs
    )


def make_section(stmt, section_type='expenses', currency='MXN', opening_balance=0, **kwargs):
    return StatementSection.objects.create(
        statement=stmt,
        section_type=section_type,
        currency=currency,
        opening_balance=opening_balance,
        **kwargs,
    )


# ── AccountStatement tests ────────────────────────────────────────────────────

class StatementListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/statements/"""

    def setUp(self):
        super().setUp()
        self.prop = Property.objects.create(name='Santamar 101', company='vimex')
        self.prop2 = Property.objects.create(name='Anah B31', company='stella')

    def test_list_all(self):
        make_statement(self.prop)
        make_statement(self.prop2)
        response = self.client.get(reverse('api:statement-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_filter_by_property(self):
        make_statement(self.prop)
        make_statement(self.prop2)
        response = self.client.get(reverse('api:statement-list'), {'property': self.prop.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['property'], self.prop.pk)

    def test_filter_by_status(self):
        make_statement(self.prop)
        make_statement(self.prop2, start='2026-02-01', end='2026-02-28', status='published')
        response = self.client.get(reverse('api:statement-list'), {'status': 'published'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['status'], 'published')

    def test_unauthenticated(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('api:statement-list')).status_code, 401)


class StatementCreateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """POST /api/statements/"""

    def setUp(self):
        super().setUp()
        self.prop = Property.objects.create(name='Santamar 101', company='vimex')

    def test_create_minimal(self):
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['status'], 'draft')
        self.assertEqual(response.data['sections'], [])

    def test_create_with_notes_and_published_status(self):
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
            'status': 'published',
            'usd_exchange_rate': '17.2500',
            'notes': 'Revisado',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['status'], 'published')
        self.assertEqual(Decimal(response.data['usd_exchange_rate']), Decimal('17.2500'))
        self.assertEqual(response.data['notes'], 'Revisado')

    def test_create_end_before_start_rejected(self):
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
            'period_start': '2026-03-31',
            'period_end': '2026-03-01',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('period_end', response.data)

    def test_create_single_global_date_rejected(self):
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
            'period_start': '2026-03-01',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_duplicate_period_rejected(self):
        make_statement(self.prop)
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
            'period_start': '2026-03-01',
            'period_end': '2026-03-31',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_missing_property(self):
        response = self.client.post(reverse('api:statement-list'), {
            'notes': 'Sin propiedad',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('property', response.data)

    def test_create_unauthenticated(self):
        self.client.logout()
        response = self.client.post(reverse('api:statement-list'), {
            'property': self.prop.pk,
        }, format='json')
        self.assertEqual(response.status_code, 401)


class StatementDetailTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET / PATCH / DELETE /api/statements/{pk}/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Syrena 101', company='vimex')
        self.stmt = make_statement(prop)

    def test_get_detail(self):
        make_section(self.stmt, currency='USD', opening_balance=100, period_start='2026-02-16', period_end='2026-03-15')
        response = self.client.get(reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], self.stmt.pk)
        self.assertIn('sections', response.data)
        self.assertIn('section_summaries', response.data)

    def test_get_not_found(self):
        self.assertEqual(
            self.client.get(reverse('api:statement-detail', kwargs={'pk': 99999})).status_code,
            404,
        )

    def test_update_status(self):
        response = self.client.patch(
            reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}),
            {'status': 'published'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'published')

    def test_update_notes(self):
        response = self.client.patch(
            reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}),
            {'notes': 'Nota actualizada'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['notes'], 'Nota actualizada')

    def test_update_exchange_rate(self):
        response = self.client.patch(
            reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}),
            {'usd_exchange_rate': '18.1250'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.data['usd_exchange_rate']), Decimal('18.1250'))

    def test_update_invalid_exchange_rate(self):
        response = self.client.patch(
            reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}),
            {'usd_exchange_rate': '0'}, format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_update_invalid_dates(self):
        # period_start is 2026-03-01; pushing end before it should fail
        response = self.client.patch(
            reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}),
            {'period_end': '2026-02-01'}, format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_update_not_found(self):
        self.assertEqual(
            self.client.patch(
                reverse('api:statement-detail', kwargs={'pk': 99999}),
                {'status': 'published'}, format='json',
            ).status_code,
            404,
        )

    def test_delete(self):
        response = self.client.delete(reverse('api:statement-detail', kwargs={'pk': self.stmt.pk}))
        self.assertEqual(response.status_code, 204)
        # Registro debe estar en papelera (no en objects activos)
        self.assertFalse(AccountStatement.objects.filter(pk=self.stmt.pk).exists())
        # Pero debe estar en trash
        self.assertTrue(AccountStatement.trash.filter(pk=self.stmt.pk).exists())
        # Y en all_objects
        self.assertTrue(AccountStatement.all_objects.filter(pk=self.stmt.pk).exists())

    def test_delete_not_found(self):
        self.assertEqual(
            self.client.delete(reverse('api:statement-detail', kwargs={'pk': 99999})).status_code,
            404,
        )

    def test_delete_unauthenticated(self):
        self.client.logout()
        self.assertEqual(
            self.client.delete(reverse('api:statement-detail', kwargs={'pk': self.stmt.pk})).status_code,
            401,
        )


# ── StatementSection tests ────────────────────────────────────────────────────

class SectionListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/statements/{id}/sections/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Anah B31', company='stella')
        self.stmt = make_statement(prop)

    def test_list_sections(self):
        make_section(self.stmt)
        response = self.client.get(
            reverse('api:statement-section-list', kwargs={'statement_pk': self.stmt.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_list_statement_not_found(self):
        self.assertEqual(
            self.client.get(
                reverse('api:statement-section-list', kwargs={'statement_pk': 99999})
            ).status_code,
            404,
        )


class SectionCreateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """POST /api/statements/{id}/sections/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Anah B31', company='stella')
        self.stmt = make_statement(prop)

    def _url(self):
        return reverse('api:statement-section-list', kwargs={'statement_pk': self.stmt.pk})

    def test_create_expenses_mxn(self):
        response = self.client.post(self._url(), {
            'section_type': 'expenses',
            'currency': 'MXN',
            'period_start': '2026-03-01',
            'period_end': '2026-03-31',
            'opening_balance': '1500.00',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['section_type'], 'expenses')
        self.assertEqual(response.data['currency'], 'MXN')
        self.assertEqual(response.data['period_start'], '2026-03-01')
        self.assertEqual(Decimal(response.data['opening_balance']), Decimal('1500.00'))
        self.assertEqual(response.data['lines'], [])

    def test_create_rents_usd(self):
        response = self.client.post(self._url(), {
            'section_type': 'rents',
            'currency': 'USD',
            'period_start': '2026-02-16',
            'period_end': '2026-03-15',
            'opening_balance': '0.00',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['currency'], 'USD')

    def test_create_section_invalid_dates(self):
        response = self.client.post(self._url(), {
            'section_type': 'rents',
            'currency': 'USD',
            'period_start': '2026-03-31',
            'period_end': '2026-03-01',
            'opening_balance': '0.00',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_duplicate_rejected(self):
        make_section(self.stmt)
        response = self.client.post(self._url(), {
            'section_type': 'expenses', 'currency': 'MXN', 'opening_balance': '0',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_invalid_type(self):
        response = self.client.post(self._url(), {
            'section_type': 'invalid', 'currency': 'MXN', 'opening_balance': '0',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_unauthenticated(self):
        self.client.logout()
        self.assertEqual(
            self.client.post(self._url(), {
                'section_type': 'expenses', 'currency': 'MXN', 'opening_balance': '0',
            }, format='json').status_code,
            401,
        )


class SectionUpdateDeleteTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """PATCH / DELETE /api/sections/{pk}/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Anah B31', company='stella')
        stmt = make_statement(prop)
        self.section = make_section(stmt)

    def test_update_opening_balance(self):
        response = self.client.patch(
            reverse('api:section-detail', kwargs={'pk': self.section.pk}),
            {'opening_balance': '2500.50'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.data['opening_balance']), Decimal('2500.50'))

    def test_update_section_period(self):
        response = self.client.patch(
            reverse('api:section-detail', kwargs={'pk': self.section.pk}),
            {'period_start': '2026-03-01', 'period_end': '2026-03-31'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['period_start'], '2026-03-01')

    def test_delete_section(self):
        response = self.client.delete(reverse('api:section-detail', kwargs={'pk': self.section.pk}))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(StatementSection.objects.filter(pk=self.section.pk).exists())

    def test_delete_not_found(self):
        self.assertEqual(
            self.client.delete(reverse('api:section-detail', kwargs={'pk': 99999})).status_code,
            404,
        )


# ── StatementLine tests ───────────────────────────────────────────────────────

class LineListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/sections/{id}/lines/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Syrena 101', company='vimex')
        stmt = make_statement(prop)
        self.section = make_section(stmt, opening_balance=Decimal('1000.00'))

    def test_list_lines(self):
        StatementLine.objects.create(section=self.section, date='2026-03-01', payee='CFE', income=0, expense=300)
        StatementLine.objects.create(section=self.section, date='2026-03-15', payee='Airbnb', income=5000, expense=0)
        response = self.client.get(
            reverse('api:section-line-list', kwargs={'section_pk': self.section.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)


class LineCreateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """POST /api/sections/{id}/lines/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Syrena 101', company='vimex')
        stmt = make_statement(prop)
        self.section = make_section(stmt, opening_balance=Decimal('1000.00'))

    def _url(self):
        return reverse('api:section-line-list', kwargs={'section_pk': self.section.pk})

    def test_create_expense_line(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-05',
            'payee': 'Telmex',
            'category': 'Servicios',
            'memo': 'Internet marzo',
            'income': '0.00',
            'expense': '499.00',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['payee'], 'Telmex')
        self.assertEqual(Decimal(response.data['expense']), Decimal('499.00'))

    def test_create_income_line(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': 'Airbnb', 'income': '3500.00', 'expense': '0.00',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Decimal(response.data['income']), Decimal('3500.00'))

    def test_create_negative_expense_rejected(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'expense': '-100.00',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_section_not_found(self):
        response = self.client.post(
            reverse('api:section-line-list', kwargs={'section_pk': 99999}),
            {'date': '2026-03-10', 'payee': 'X', 'income': '0', 'expense': '0'},
            format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_create_unauthenticated(self):
        self.client.logout()
        self.assertEqual(
            self.client.post(self._url(), {
                'date': '2026-03-05', 'income': '0', 'expense': '100',
            }, format='json').status_code,
            401,
        )

    def test_both_income_and_expense_rejected(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': 'X', 'income': '100.00', 'expense': '50.00',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_zero_income_and_expense_rejected(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': 'X', 'income': '0', 'expense': '0',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_missing_payee_rejected(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': '', 'income': '0', 'expense': '200.00',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_duplicate_property_management_rejected(self):
        StatementLine.objects.create(
            section=self.section, payee='Property Management',
            category='property_management', income=0, expense=1500,
        )
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': 'Property Management',
            'category': 'property_management', 'income': '0', 'expense': '1500.00',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_first_property_management_allowed(self):
        response = self.client.post(self._url(), {
            'date': '2026-03-10', 'payee': 'Property Management',
            'category': 'property_management', 'income': '0', 'expense': '1500.00',
        }, format='json')
        self.assertEqual(response.status_code, 201)

    def test_property_management_allowed_in_different_section(self):
        prop = Property.objects.create(name='Otra 101', company='vimex')
        stmt2 = make_statement(prop)
        section2 = make_section(stmt2, opening_balance=Decimal('0.00'))
        StatementLine.objects.create(
            section=self.section, payee='Property Management',
            category='property_management', income=0, expense=1500,
        )
        response = self.client.post(
            reverse('api:section-line-list', kwargs={'section_pk': section2.pk}),
            {'date': '2026-03-10', 'payee': 'Property Management',
             'category': 'property_management', 'income': '0', 'expense': '1500.00'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)


class LineUpdateDeleteTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """PATCH / DELETE /api/lines/{pk}/"""

    def setUp(self):
        super().setUp()
        prop = Property.objects.create(name='Syrena 101', company='vimex')
        stmt = make_statement(prop)
        section = make_section(stmt, opening_balance=Decimal('1000.00'))
        self.line = StatementLine.objects.create(
            section=section, date='2026-03-01', payee='Draft', income=0, expense=100
        )

    def test_update_payee(self):
        response = self.client.patch(
            reverse('api:line-detail', kwargs={'pk': self.line.pk}),
            {'payee': 'Updated Payee'}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['payee'], 'Updated Payee')

    def test_delete_line(self):
        response = self.client.delete(reverse('api:line-detail', kwargs={'pk': self.line.pk}))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(StatementLine.objects.filter(pk=self.line.pk).exists())

    def test_delete_not_found(self):
        self.assertEqual(
            self.client.delete(reverse('api:line-detail', kwargs={'pk': 99999})).status_code,
            404,
        )

    def test_delete_unauthenticated(self):
        self.client.logout()
        self.assertEqual(
            self.client.delete(reverse('api:line-detail', kwargs={'pk': self.line.pk})).status_code,
            401,
        )


class ClosingBalanceTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """Unit tests for the closing_balance computed property."""

    def test_closing_balance_formula(self):
        """closing_balance = opening_balance + income − expense"""
        prop = Property.objects.create(name='Test', company='vimex')
        stmt = make_statement(prop)
        section = make_section(stmt, opening_balance=Decimal('1000.00'))
        StatementLine.objects.create(section=section, date='2026-03-05', payee='Airbnb', income=3000, expense=0)
        StatementLine.objects.create(section=section, date='2026-03-10', payee='CFE', income=0, expense=400)

        section.refresh_from_db()
        self.assertEqual(section.closing_balance, Decimal('3600.00'))
