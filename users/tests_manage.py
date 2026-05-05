from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User

LIST_URL = 'users-manage-list'
DETAIL_URL = 'users-manage-detail'


def _auth_client(user: User) -> APIClient:
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def _make_user(email: str, role: str = User.Role.CONTADORA, **kw) -> User:
    u = User(email=email, role=role, first_name=kw.get('first_name', 'A'), last_name=kw.get('last_name', 'B'))
    u.set_unusable_password()
    u.save()
    return u


class UserManagePermissionsTests(TestCase):
    def setUp(self):
        self.superadmin = _make_user('super@vimex.mx', User.Role.SUPERADMIN)
        self.admin = _make_user('admin@vimex.mx', User.Role.ADMIN)
        self.contadora = _make_user('conta@vimex.mx', User.Role.CONTADORA)

    # --- LIST ---

    def test_superadmin_can_list_users(self):
        client = _auth_client(self.superadmin)
        r = client.get(reverse(LIST_URL))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIsInstance(r.data, list)

    def test_admin_cannot_list_users(self):
        client = _auth_client(self.admin)
        r = client.get(reverse(LIST_URL))
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_contadora_cannot_list_users(self):
        client = _auth_client(self.contadora)
        r = client.get(reverse(LIST_URL))
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_cannot_list_users(self):
        r = APIClient().get(reverse(LIST_URL))
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- CREATE ---

    def test_superadmin_can_create_user(self):
        client = _auth_client(self.superadmin)
        r = client.post(reverse(LIST_URL), {
            'email': 'new@vimex.mx',
            'first_name': 'Nuevo',
            'last_name': 'Usuario',
            'role': 'contadora',
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data['email'], 'new@vimex.mx')

    def test_admin_cannot_create_user(self):
        client = _auth_client(self.admin)
        r = client.post(reverse(LIST_URL), {'email': 'x@vimex.mx', 'role': 'contadora'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_cannot_create_user(self):
        r = APIClient().post(reverse(LIST_URL), {'email': 'x@vimex.mx'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- PATCH ---

    def test_superadmin_can_patch_user(self):
        target = _make_user('target@vimex.mx')
        client = _auth_client(self.superadmin)
        r = client.patch(reverse(DETAIL_URL, args=[target.pk]), {'first_name': 'Editado'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data['first_name'], 'Editado')

    def test_admin_cannot_patch_user(self):
        target = _make_user('target2@vimex.mx')
        client = _auth_client(self.admin)
        r = client.patch(reverse(DETAIL_URL, args=[target.pk]), {'first_name': 'X'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_cannot_patch_user(self):
        target = _make_user('target3@vimex.mx')
        r = APIClient().patch(reverse(DETAIL_URL, args=[target.pk]), {'first_name': 'X'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)


class UserManageValidationTests(TestCase):
    def setUp(self):
        self.superadmin = _make_user('super@vimex.mx', User.Role.SUPERADMIN)
        self.client = _auth_client(self.superadmin)

    def test_create_duplicate_email_returns_400(self):
        _make_user('dup@vimex.mx')
        r = self.client.post(reverse(LIST_URL), {
            'email': 'dup@vimex.mx',
            'first_name': 'Dup',
            'last_name': 'User',
            'role': 'contadora',
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', r.data)

    def test_create_with_invalid_role_returns_400(self):
        r = self.client.post(reverse(LIST_URL), {
            'email': 'bad@vimex.mx',
            'first_name': 'Bad',
            'last_name': 'Role',
            'role': 'gerente',
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('role', r.data)

    def test_create_with_missing_email_returns_400(self):
        r = self.client.post(reverse(LIST_URL), {'first_name': 'No', 'last_name': 'Email', 'role': 'contadora'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', r.data)

    def test_patch_duplicate_email_returns_400(self):
        existing = _make_user('taken@vimex.mx')
        target = _make_user('target@vimex.mx')
        r = self.client.patch(reverse(DETAIL_URL, args=[target.pk]), {'email': 'taken@vimex.mx'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', r.data)

    def test_patch_invalid_role_returns_400(self):
        target = _make_user('patchme@vimex.mx')
        r = self.client.patch(reverse(DETAIL_URL, args=[target.pk]), {'role': 'jefe'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('role', r.data)

    def test_patch_nonexistent_user_returns_404(self):
        r = self.client.patch(reverse(DETAIL_URL, args=[99999]), {'first_name': 'X'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_patch_deactivate_user(self):
        target = _make_user('active@vimex.mx')
        self.assertTrue(target.is_active)
        r = self.client.patch(reverse(DETAIL_URL, args=[target.pk]), {'is_active': False}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        target.refresh_from_db()
        self.assertFalse(target.is_active)

    def test_patch_change_role(self):
        target = _make_user('rolechg@vimex.mx', role=User.Role.CONTADORA)
        r = self.client.patch(reverse(DETAIL_URL, args=[target.pk]), {'role': 'admin'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        target.refresh_from_db()
        self.assertEqual(target.role, 'admin')

    def test_list_returns_all_users(self):
        _make_user('u1@vimex.mx')
        _make_user('u2@vimex.mx')
        r = self.client.get(reverse(LIST_URL))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        emails = [u['email'] for u in r.data]
        self.assertIn('u1@vimex.mx', emails)
        self.assertIn('u2@vimex.mx', emails)
        # superadmin itself is also listed
        self.assertIn('super@vimex.mx', emails)

    def test_create_email_is_normalised_to_lowercase(self):
        r = self.client.post(reverse(LIST_URL), {
            'email': 'UPPER@VIMEX.MX',
            'first_name': 'Up',
            'last_name': 'Case',
            'role': 'contadora',
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data['email'], 'upper@vimex.mx')

    def test_response_does_not_expose_google_tokens(self):
        r = self.client.get(reverse(LIST_URL))
        for user_data in r.data:
            self.assertNotIn('google_access_token', user_data)
            self.assertNotIn('google_refresh_token', user_data)
