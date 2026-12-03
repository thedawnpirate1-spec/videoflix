"""Tests for registration and account activation."""
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from .utils import activation_token


class UserModelTests(TestCase):
    """Verify user creation and password storage."""

    def test_create_user_uses_email_and_hashes_password(self):
        """Normalize the address and never store a plain text password."""
        user = get_user_model().objects.create_user('USER@Example.com', 'secure-pass')
        self.assertEqual(user.email, 'user@example.com')
        self.assertTrue(user.check_password('secure-pass'))
        self.assertNotEqual(user.password, 'secure-pass')


class RegistrationTests(TestCase):
    """Verify registration and activation behavior."""

    @patch('accounts.utils.django_rq.enqueue')
    def test_registration_creates_inactive_user_and_queues_mail(self, enqueue):
        """Only enqueue after commit and never return the activation token."""
        data = {'email': 'new@example.com', 'password': 'StrongPass123!', 'confirmed_password': 'StrongPass123!'}
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post('/api/register/', data, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('token', response.json())
        self.assertFalse(get_user_model().objects.get(email=data['email']).is_active)
        enqueue.assert_called_once()

    def test_activation_cannot_be_replayed(self):
        """Activate once and reject subsequent use of the same link."""
        user = get_user_model().objects.create_user('new@example.com', 'pass', is_active=False)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        path = f'/api/activate/{uid}/{activation_token.make_token(user)}/'
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 400)


class LoginTests(TestCase):
    """Verify cookies, refresh blacklisting and origin protection."""

    def setUp(self):
        """Create an active account."""
        get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        self.client = APIClient()

    def test_login_refresh_and_logout(self):
        """Issue cookies and reject a refresh token after logout."""
        response = self.client.post('/api/login/', {'email': 'user@example.com', 'password': 'StrongPass123!'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies['access_token']['httponly'])
        self.assertEqual(self.client.post('/api/token/refresh/', {}, format='json').status_code, 200)
        refresh = self.client.cookies['refresh_token'].value
        self.assertEqual(self.client.post('/api/logout/', {}, format='json').status_code, 200)
        self.client.cookies['refresh_token'] = refresh
        self.assertEqual(self.client.post('/api/token/refresh/', {}, format='json').status_code, 401)

    def test_untrusted_origin_is_rejected(self):
        """Block state-changing requests from unrelated browser origins."""
        response = self.client.post('/api/login/', {}, format='json', HTTP_ORIGIN='https://evil.example')
        self.assertEqual(response.status_code, 403)
