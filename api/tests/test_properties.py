"""
Tests for Property and Owner views.
"""
from django.test import TestCase
from django.urls import reverse

from api.models import Owner, Property
from .mixins import AuthenticatedClientMixin, ThrottleDisabledTestCase


class PropertyListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/properties/"""

    def test_list_properties(self):
        Property.objects.create(name='PROP A', company='vimex')
        Property.objects.create(name='PROP B', company='stella')
        response = self.client.get(reverse('api:property-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)

    def test_list_properties_unauthenticated(self):
        self.client.logout()
        response = self.client.get(reverse('api:property-list'))
        self.assertEqual(response.status_code, 401)


class PropertyCreateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """POST /api/properties/"""

    def setUp(self):
        super().setUp()
        self.owner = Owner.objects.create(name='Propietario Test', language='es')

    def test_create_minimal(self):
        response = self.client.post(reverse('api:property-list'), {
            'name': 'NUEVA PROP', 'company': 'stella',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['name'], 'NUEVA PROP')
        self.assertEqual(response.data['company'], 'stella')
        self.assertTrue(response.data['is_active'])
        self.assertIsNone(response.data['owner_id'])

    def test_create_with_all_fields(self):
        response = self.client.post(reverse('api:property-list'), {
            'name': 'FULL PROP',
            'company': 'vimex',
            'property_id': 'A12345',
            'nom_code': 'FULL01',
            'reservation_code': 'A12345-PDC-FULL01',
            'city': 'Playa del Carmen',
            'address': 'Calle 38 Norte',
            'maps_link': 'https://maps.google.com/?q=test',
            'is_active': False,
            'owner': self.owner.pk,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['owner_id'], self.owner.pk)
        self.assertEqual(response.data['owner_name'], 'Propietario Test')
        self.assertFalse(response.data['is_active'])

    def test_create_missing_name(self):
        response = self.client.post(reverse('api:property-list'), {
            'company': 'vimex',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)

    def test_create_blank_name(self):
        response = self.client.post(reverse('api:property-list'), {
            'name': '   ', 'company': 'vimex',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('name', response.data)

    def test_create_invalid_company(self):
        response = self.client.post(reverse('api:property-list'), {
            'name': 'X', 'company': 'inexistente',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('company', response.data)

    def test_create_invalid_maps_link(self):
        response = self.client.post(reverse('api:property-list'), {
            'name': 'X', 'company': 'vimex', 'maps_link': 'no-es-una-url',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('maps_link', response.data)

    def test_create_unauthenticated(self):
        self.client.logout()
        response = self.client.post(reverse('api:property-list'), {
            'name': 'X', 'company': 'vimex',
        }, format='json')
        self.assertEqual(response.status_code, 401)


class PropertyUpdateTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """PATCH /api/properties/{pk}/"""

    def setUp(self):
        super().setUp()
        self.owner = Owner.objects.create(name='Propietario Test', language='es')

    def test_update_name_and_city(self):
        prop = Property.objects.create(name='ANTES', company='vimex')
        response = self.client.patch(
            reverse('api:property-detail', kwargs={'pk': prop.pk}),
            {'name': 'DESPUES', 'city': 'Tulum'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], 'DESPUES')
        self.assertEqual(response.data['city'], 'Tulum')

    def test_update_assign_owner(self):
        prop = Property.objects.create(name='PROP', company='stella')
        response = self.client.patch(
            reverse('api:property-detail', kwargs={'pk': prop.pk}),
            {'owner': self.owner.pk},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['owner_id'], self.owner.pk)
        self.assertEqual(response.data['owner_name'], 'Propietario Test')

    def test_update_remove_owner(self):
        prop = Property.objects.create(name='PROP', company='stella', owner=self.owner)
        response = self.client.patch(
            reverse('api:property-detail', kwargs={'pk': prop.pk}),
            {'owner': None},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data['owner_id'])

    def test_update_not_found(self):
        response = self.client.patch(
            reverse('api:property-detail', kwargs={'pk': 99999}),
            {'name': 'X'}, format='json',
        )
        self.assertEqual(response.status_code, 404)

    def test_update_unauthenticated(self):
        prop = Property.objects.create(name='PROP', company='vimex')
        self.client.logout()
        response = self.client.patch(
            reverse('api:property-detail', kwargs={'pk': prop.pk}),
            {'name': 'X'}, format='json',
        )
        self.assertEqual(response.status_code, 401)


class PropertyDeleteTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """DELETE /api/properties/{pk}/"""

    def test_delete_property(self):
        prop = Property.objects.create(name='BORRAR', company='vimex')
        response = self.client.delete(
            reverse('api:property-detail', kwargs={'pk': prop.pk})
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Property.objects.filter(pk=prop.pk).exists())

    def test_delete_not_found(self):
        response = self.client.delete(
            reverse('api:property-detail', kwargs={'pk': 99999})
        )
        self.assertEqual(response.status_code, 404)

    def test_delete_unauthenticated(self):
        prop = Property.objects.create(name='PROP', company='vimex')
        self.client.logout()
        response = self.client.delete(
            reverse('api:property-detail', kwargs={'pk': prop.pk})
        )
        self.assertEqual(response.status_code, 401)


# ── Owner tests ───────────────────────────────────────────────────────────────

class OwnerListTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """GET /api/owners/"""

    def test_list_includes_new_fields(self):
        Owner.objects.create(name='Ana', nacionalidad='Mexicana', rfc='AABJ801231ABC', telefono='+52 984 123 4567')
        response = self.client.get(reverse('api:owner-list'))
        self.assertEqual(response.status_code, 200)
        owner = response.data[0]
        self.assertIn('nacionalidad', owner)
        self.assertIn('rfc', owner)
        self.assertIn('telefono', owner)
        self.assertEqual(owner['nacionalidad'], 'Mexicana')
        self.assertEqual(owner['rfc'], 'AABJ801231ABC')

    def test_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        response = APIClient().get(reverse('api:owner-list'))
        self.assertEqual(response.status_code, 401)


class OwnerPatchTests(AuthenticatedClientMixin, ThrottleDisabledTestCase):
    """PATCH /api/owners/<pk>/"""

    def setUp(self):
        super().setUp()
        self.owner = Owner.objects.create(name='Luis')

    def _url(self):
        return reverse('api:owner-detail', kwargs={'pk': self.owner.pk})

    def test_patch_nacionalidad(self):
        response = self.client.patch(self._url(), {'nacionalidad': 'Americana'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.nacionalidad, 'Americana')

    def test_patch_telefono_with_country_code_normalizes_to_e164(self):
        response = self.client.patch(self._url(), {'telefono': '+52 984 000 0000'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.telefono, '+529840000000')

    def test_patch_telefono_us_with_country_code_normalizes_to_e164(self):
        response = self.client.patch(self._url(), {'telefono': '+1 (416) 999-5439'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.telefono, '+14169995439')

    def test_patch_telefono_without_country_code_stored_as_is(self):
        response = self.client.patch(self._url(), {'telefono': '984 233 1698'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.telefono, '984 233 1698')

    def test_patch_telefono_invalid_plus_returns_400(self):
        response = self.client.patch(self._url(), {'telefono': '+1 234'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('telefono', response.data)

    def test_patch_rfc_valid(self):
        response = self.client.patch(self._url(), {'rfc': 'GARJ801231ABC'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.rfc, 'GARJ801231ABC')

    def test_patch_rfc_uppercase_normalized(self):
        response = self.client.patch(self._url(), {'rfc': 'garj801231abc'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.rfc, 'GARJ801231ABC')

    def test_patch_rfc_invalid_returns_400(self):
        response = self.client.patch(self._url(), {'rfc': 'INVALIDO!!!'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('rfc', response.data)

    def test_patch_telefono_invalid_returns_400(self):
        response = self.client.patch(self._url(), {'telefono': 'abc_no_valido'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('telefono', response.data)

    def test_patch_telefono_too_short_returns_400(self):
        response = self.client.patch(self._url(), {'telefono': '123'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('telefono', response.data)

    def test_patch_telefono_empty_accepted(self):
        response = self.client.patch(self._url(), {'telefono': ''}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_patch_empty_rfc_accepted(self):
        self.owner.rfc = 'GARJ801231ABC'
        self.owner.save()
        response = self.client.patch(self._url(), {'rfc': ''}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_patch_nonexistent_returns_404(self):
        response = self.client.patch(
            reverse('api:owner-detail', kwargs={'pk': 99999}),
            {'nacionalidad': 'X'}, format='json'
        )
        self.assertEqual(response.status_code, 404)

    def test_patch_unauthenticated_returns_401(self):
        from rest_framework.test import APIClient
        response = APIClient().patch(self._url(), {'nacionalidad': 'X'}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_patch_contadora_can_edit(self):
        from rest_framework.test import APIClient
        from users.models import User
        client = APIClient()
        client.force_authenticate(User.objects.create_user(
            email='conta@vimex.mx', password='pass', role=User.Role.CONTADORA
        ))
        response = client.patch(self._url(), {'telefono': '+52 984 000 1111'}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_response_includes_properties(self):
        response = self.client.patch(self._url(), {'nacionalidad': 'Mexicana'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertIn('properties', response.data)
