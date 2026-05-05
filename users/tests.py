from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken


class UserModelTests(TestCase):
    def test_create_user_uses_email_as_username(self):
        user = get_user_model().objects.create_user(
            email='ana@vimex.mx',
            password='secret123',
            first_name='Ana',
            last_name='Gonzalez',
        )

        self.assertEqual(user.username, 'ana@vimex.mx')
        self.assertEqual(user.role, 'contadora')


class GoogleOAuthTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            email='ana@vimex.mx',
            password='secret123',
            first_name='Ana',
            last_name='Gonzalez',
        )

    def test_login_returns_authorization_url_and_state(self):
        response = self.client.get(reverse('google-login'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('authorization_url', response.data)
        self.assertIn('state=', response.data['authorization_url'])
        session = self.client.session
        self.assertEqual(session['google_oauth_state'], response.data['state'])

    def test_browser_login_redirects_to_google(self):
        response = self.client.get(reverse('google-login-browser'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('accounts.google.com', response['Location'])

    @patch('users.views.exchange_google_code')
    @patch('users.views.parse_google_id_token')
    def test_callback_rejects_invalid_state(self, parse_id_token_mock, exchange_code_mock):
        session = self.client.session
        session['google_oauth_state'] = 'expected-state'
        session.save()

        response = self.client.get(
            reverse('google-callback'),
            {'code': 'abc123', 'state': 'unexpected-state'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['detail'], 'Invalid OAuth state.')
        exchange_code_mock.assert_not_called()
        parse_id_token_mock.assert_not_called()

    @patch('users.views.exchange_google_code')
    @patch('users.views.parse_google_id_token')
    def test_callback_rejects_google_user_not_preapproved(self, parse_id_token_mock, exchange_code_mock):
        session = self.client.session
        session['google_oauth_state'] = 'expected-state'
        session.save()

        exchange_code_mock.return_value = {'id_token': 'token'}
        parse_id_token_mock.return_value.subject = 'google-subject'
        parse_id_token_mock.return_value.email = 'otro@vimex.mx'
        parse_id_token_mock.return_value.email_verified = True
        parse_id_token_mock.return_value.given_name = 'Otra'
        parse_id_token_mock.return_value.family_name = 'Persona'

        response = self.client.get(
            reverse('google-callback'),
            {'code': 'abc123', 'state': 'expected-state'},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['detail'], 'This Google account is not authorized in Vimex.')

    @patch('users.views.exchange_google_code')
    @patch('users.views.parse_google_id_token')
    def test_callback_returns_tokens_for_preapproved_user(self, parse_id_token_mock, exchange_code_mock):
        session = self.client.session
        session['google_oauth_state'] = 'expected-state'
        session.save()

        exchange_code_mock.return_value = {'id_token': 'token'}
        parse_id_token_mock.return_value.subject = 'google-subject'
        parse_id_token_mock.return_value.email = 'ana@vimex.mx'
        parse_id_token_mock.return_value.email_verified = True
        parse_id_token_mock.return_value.given_name = 'Ana'
        parse_id_token_mock.return_value.family_name = 'Gonzalez'

        response = self.client.get(
            reverse('google-callback'),
            {'code': 'abc123', 'state': 'expected-state'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['user']['email'], 'ana@vimex.mx')

        self.user.refresh_from_db()
        self.assertEqual(self.user.google_subject, 'google-subject')
        self.assertTrue(self.user.is_google_account_verified)

    @patch('users.views.exchange_google_code')
    @patch('users.views.parse_google_id_token')
    def test_browser_callback_redirects_to_frontend_with_tokens(self, parse_id_token_mock, exchange_code_mock):
        session = self.client.session
        session['google_oauth_state'] = 'expected-state'
        session.save()

        exchange_code_mock.return_value = {'id_token': 'token'}
        parse_id_token_mock.return_value.subject = 'google-subject'
        parse_id_token_mock.return_value.email = 'ana@vimex.mx'
        parse_id_token_mock.return_value.email_verified = True
        parse_id_token_mock.return_value.given_name = 'Ana'
        parse_id_token_mock.return_value.family_name = 'Gonzalez'

        response = self.client.get(
            reverse('google-callback-browser'),
            {'code': 'abc123', 'state': 'expected-state'},
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('http://localhost:3000/login#access='))


class TokenRefreshTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            email='refresh@vimex.mx',
            password='secret123',
            first_name='Refresh',
            last_name='Token',
        )

    def test_refresh_returns_new_access_token(self):
        refresh = RefreshToken.for_user(self.user)

        response = self.client.post(
            reverse('token-refresh'),
            {'refresh': str(refresh)},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)

    def test_refresh_rejects_invalid_token(self):
        response = self.client.post(
            reverse('token-refresh'),
            {'refresh': 'invalid-token'},
            format='json',
        )

        self.assertEqual(response.status_code, 401)
