"""
Shared test helpers used across multiple test modules.
"""
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from users.models import User


class ThrottleDisabledTestCase(TestCase):
    """Base TestCase with throttling disabled for all tests."""

    def setUp(self):
        # Disable throttling by patching all throttle classes
        self._patches = [
            patch('rest_framework.throttling.UserRateThrottle.allow_request', return_value=True),
            patch('rest_framework.throttling.AnonRateThrottle.allow_request', return_value=True),
            patch('rest_framework.throttling.ScopedRateThrottle.allow_request', return_value=True),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        super().tearDown() if hasattr(super(), 'tearDown') else None


class AuthenticatedClientMixin:
    """
    Sets up an authenticated APIClient for each test.
    Override `email` and `google_subject` in subclasses if needed.
    """
    email = 'test@vimex.mx'
    google_subject = 'test-subject-123'

    def setUp(self):
        super().setUp() if hasattr(super(), 'setUp') else None
        self.client = APIClient()
        self.user = User.objects.create_user(
            email=self.email,
            password='test123',
            first_name='Test',
            last_name='User',
            google_subject=self.google_subject,
        )
        self.client.force_authenticate(user=self.user)
