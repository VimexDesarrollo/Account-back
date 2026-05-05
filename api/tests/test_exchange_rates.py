"""
Tests for ExchangeRate views.
Covers: list/filter, manual create (upsert), patch, fetch-banxico, validation, permissions.
"""
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.urls import reverse

from api.models import ExchangeRate
from users.models import User
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_contadora(email='conta@vimex.mx'):
    return User.objects.create_user(email=email, password='pass', role=User.Role.CONTADORA)


def make_rate(rate_date=date(2026, 4, 10), banxico=17.5, bank_sale=18.0, bank_purchase=17.8):
    return ExchangeRate.objects.create(
        date=rate_date,
        banxico_rate=Decimal(str(banxico)),
        bank_sale=Decimal(str(bank_sale)),
        bank_purchase=Decimal(str(bank_purchase)),
    )


# ── GET /api/exchange-rates/ ──────────────────────────────────────────────────

class ExchangeRateListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        anon = APIClient()
        response = anon.get(reverse('api:exchange-rate-list'))
        self.assertEqual(response.status_code, 401)

    def test_returns_empty_list_when_no_rates(self):
        response = self.client.get(reverse('api:exchange-rate-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_returns_all_rates_without_month_filter(self):
        make_rate(date(2026, 4, 10))
        make_rate(date(2026, 3, 15))
        response = self.client.get(reverse('api:exchange-rate-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_filters_by_month(self):
        make_rate(date(2026, 4, 10))
        make_rate(date(2026, 4, 20))
        make_rate(date(2026, 3, 15))
        response = self.client.get(reverse('api:exchange-rate-list'), {'month': '2026-04'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        for item in response.data:
            self.assertTrue(item['date'].startswith('2026-04'))

    def test_month_filter_invalid_format_returns_400(self):
        response = self.client.get(reverse('api:exchange-rate-list'), {'month': '04-2026'})
        self.assertEqual(response.status_code, 400)

    def test_month_with_no_rates_returns_empty_list(self):
        make_rate(date(2026, 4, 10))
        response = self.client.get(reverse('api:exchange-rate-list'), {'month': '2026-05'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_contadora_can_list(self):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=make_contadora())
        make_rate()
        response = client.get(reverse('api:exchange-rate-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_response_contains_expected_fields(self):
        make_rate()
        response = self.client.get(reverse('api:exchange-rate-list'))
        item = response.data[0]
        for field in ('id', 'date', 'banxico_rate', 'bank_name', 'bank_sale', 'bank_purchase', 'created_at', 'updated_at'):
            self.assertIn(field, item)


# ── POST /api/exchange-rates/ ─────────────────────────────────────────────────

class ExchangeRateCreateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        anon = APIClient()
        response = anon.post(reverse('api:exchange-rate-list'), {'date': '2026-04-10', 'banxico_rate': '17.50'}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_contadora_can_create(self):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=make_contadora())
        response = client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'banxico_rate': '17.5000', 'bank_sale': '18.0000', 'bank_purchase': '17.8000'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ExchangeRate.objects.filter(date='2026-04-10').exists())

    def test_creates_new_rate(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'banxico_rate': '17.5000'},
            format='json',
        )
        self.assertIn(response.status_code, (200, 201))
        self.assertTrue(ExchangeRate.objects.filter(date='2026-04-10').exists())

    def test_upsert_same_date_updates_instead_of_duplicate(self):
        make_rate(date(2026, 4, 10), banxico=17.0)
        count_before = ExchangeRate.objects.count()
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'banxico_rate': '18.0000'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ExchangeRate.objects.count(), count_before)
        self.assertEqual(
            ExchangeRate.objects.get(date='2026-04-10').banxico_rate,
            Decimal('18.0000'),
        )

    def test_missing_date_returns_400(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'banxico_rate': '17.5000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_negative_banxico_rate_rejected(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'banxico_rate': '-1.0000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_zero_banxico_rate_rejected(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'banxico_rate': '0.0000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_negative_bank_sale_rejected(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'bank_sale': '-5.0000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_negative_bank_purchase_rejected(self):
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'bank_purchase': '-5.0000'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_partial_data_allowed(self):
        """Only bank fields provided, no Banxico rate."""
        response = self.client.post(
            reverse('api:exchange-rate-list'),
            {'date': '2026-04-10', 'bank_name': 'BBVA', 'bank_sale': '18.0000', 'bank_purchase': '17.6000'},
            format='json',
        )
        self.assertIn(response.status_code, (200, 201))
        obj = ExchangeRate.objects.get(date='2026-04-10')
        self.assertIsNone(obj.banxico_rate)
        self.assertEqual(obj.bank_name, 'BBVA')


# ── PATCH /api/exchange-rates/<pk>/ ──────────────────────────────────────────

class ExchangeRatePatchTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def setUp(self):
        super().setUp()
        self.rate = make_rate()

    def _url(self):
        return reverse('api:exchange-rate-detail', kwargs={'pk': self.rate.pk})

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        anon = APIClient()
        response = anon.patch(self._url(), {'bank_sale': '18.5000'}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_contadora_can_patch(self):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=make_contadora())
        response = client.patch(self._url(), {'bank_sale': '18.5000'}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_patch_updates_bank_sale(self):
        response = self.client.patch(self._url(), {'bank_sale': '18.5000'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.rate.refresh_from_db()
        self.assertEqual(self.rate.bank_sale, Decimal('18.5000'))

    def test_patch_updates_bank_name(self):
        response = self.client.patch(self._url(), {'bank_name': 'BBVA'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.rate.refresh_from_db()
        self.assertEqual(self.rate.bank_name, 'BBVA')

    def test_patch_nonexistent_returns_404(self):
        response = self.client.patch(reverse('api:exchange-rate-detail', kwargs={'pk': 99999}), {'bank_sale': '18.0'}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_patch_negative_rate_rejected(self):
        response = self.client.patch(self._url(), {'banxico_rate': '-1.0000'}, format='json')
        self.assertEqual(response.status_code, 400)


# ── POST /api/exchange-rates/fetch-banxico/ ───────────────────────────────────

MOCK_BANXICO_RESPONSE = {
    'bmx': {
        'series': [{
            'datos': [
                {'fecha': '01/04/2026', 'dato': '17.1234'},
                {'fecha': '02/04/2026', 'dato': '17.2500'},
                {'fecha': '05/04/2026', 'dato': 'N/E'},
                {'fecha': '07/04/2026', 'dato': '17.3000'},
            ]
        }]
    }
}


class ExchangeRateFetchBanxicoTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):

    def _url(self):
        return reverse('api:exchange-rate-fetch-banxico')

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        anon = APIClient()
        response = anon.post(self._url(), {'month': '2026-04'}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_missing_token_returns_503(self):
        with self.settings(BANXICO_TOKEN=''):
            response = self.client.post(self._url(), {'month': '2026-04'}, format='json')
        self.assertEqual(response.status_code, 503)

    def test_missing_month_returns_400(self):
        with self.settings(BANXICO_TOKEN='test-token'):
            response = self.client.post(self._url(), {}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_invalid_month_format_returns_400(self):
        with self.settings(BANXICO_TOKEN='test-token'):
            response = self.client.post(self._url(), {'month': '04/2026'}, format='json')
        self.assertEqual(response.status_code, 400)

    @patch('api.views.exchange_rate_views.requests.get')
    def test_successful_fetch_upserts_habil_days(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_BANXICO_RESPONSE
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with self.settings(BANXICO_TOKEN='test-token'):
            response = self.client.post(self._url(), {'month': '2026-04'}, format='json')

        self.assertEqual(response.status_code, 200)
        # 3 valid days (N/E skipped)
        self.assertEqual(response.data['updated'], 3)
        self.assertEqual(len(response.data['rates']), 3)

    @patch('api.views.exchange_rate_views.requests.get')
    def test_ne_values_are_skipped(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_BANXICO_RESPONSE
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with self.settings(BANXICO_TOKEN='test-token'):
            self.client.post(self._url(), {'month': '2026-04'}, format='json')

        self.assertFalse(ExchangeRate.objects.filter(date=date(2026, 4, 5)).exists())

    @patch('api.views.exchange_rate_views.requests.get')
    def test_fetch_upserts_existing_rate(self, mock_get):
        existing = make_rate(date(2026, 4, 1), banxico=16.0)
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_BANXICO_RESPONSE
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with self.settings(BANXICO_TOKEN='test-token'):
            self.client.post(self._url(), {'month': '2026-04'}, format='json')

        existing.refresh_from_db()
        self.assertEqual(existing.banxico_rate, Decimal('17.1234'))
        self.assertEqual(ExchangeRate.objects.filter(date__year=2026, date__month=4).count(), 3)

    @patch('api.views.exchange_rate_views.requests.get')
    def test_banxico_api_error_returns_502(self, mock_get):
        import requests as req
        mock_get.side_effect = req.RequestException('timeout')

        with self.settings(BANXICO_TOKEN='test-token'):
            response = self.client.post(self._url(), {'month': '2026-04'}, format='json')

        self.assertEqual(response.status_code, 502)

    @patch('api.views.exchange_rate_views.requests.get')
    def test_unexpected_banxico_response_returns_502(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {'unexpected': 'payload'}
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with self.settings(BANXICO_TOKEN='test-token'):
            response = self.client.post(self._url(), {'month': '2026-04'}, format='json')

        self.assertEqual(response.status_code, 502)

    @patch('api.views.exchange_rate_views.requests.get')
    def test_correct_token_sent_in_header(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_BANXICO_RESPONSE
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        with self.settings(BANXICO_TOKEN='my-secret-token'):
            self.client.post(self._url(), {'month': '2026-04'}, format='json')

        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs['headers']['Bmx-Token'], 'my-secret-token')

    @patch('api.views.exchange_rate_views.requests.get')
    def test_contadora_can_fetch_banxico(self, mock_get):
        from rest_framework.test import APIClient
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_BANXICO_RESPONSE
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        client = APIClient()
        client.force_authenticate(user=make_contadora())

        with self.settings(BANXICO_TOKEN='test-token'):
            response = client.post(self._url(), {'month': '2026-04'}, format='json')

        self.assertEqual(response.status_code, 200)
