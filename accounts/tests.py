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


class PasswordResetTests(TestCase):
    """Verify password reset privacy and token reuse protection."""

    @patch('accounts.views.queue_account_mail')
    def test_known_and_unknown_email_get_same_response(self, queue):
        """Do not disclose whether an email belongs to an account."""
        get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        known = self.client.post('/api/password_reset/', {'email': 'user@example.com'}, content_type='application/json')
        unknown = self.client.post('/api/password_reset/', {'email': 'missing@example.com'}, content_type='application/json')
        self.assertEqual((known.status_code, known.json()), (unknown.status_code, unknown.json()))
        queue.assert_called_once()

    def test_password_change_invalidates_reset_link(self):
        """Accept a reset token once and reject its reuse."""
        from django.contrib.auth.tokens import default_token_generator
        user = get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        path = f'/api/password_confirm/{uid}/{default_token_generator.make_token(user)}/'
        data = {'new_password': 'NewStrongPass123!', 'confirm_password': 'NewStrongPass123!'}
        self.assertEqual(self.client.post(path, data, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.post(path, data, content_type='application/json').status_code, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password(data['new_password']))
        self.assertFalse(user.check_password('StrongPass123!'))


class RefreshDisabledUserTests(TestCase):
    """Prevent disabled users from renewing their access."""

    def test_inactive_user_cannot_refresh(self):
        """Reject a previously issued refresh cookie after deactivation."""
        user = get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        client = APIClient()
        client.post('/api/login/', {'email': user.email, 'password': 'StrongPass123!'}, format='json')
        user.is_active = False
        user.save(update_fields=['is_active'])
        self.assertEqual(client.post('/api/token/refresh/', {}, format='json').status_code, 401)


class AccountEmailTests(TestCase):
    """Verify generated activation and reset email links."""

    def test_account_emails_point_to_frontend_pages(self):
        """Include encoded user and token parameters in both emails."""
        from django.core import mail
        from .utils import send_account_mail
        user = get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        for kind in ('activate', 'reset'):
            send_account_mail(user.pk, kind)
        self.assertIn('/pages/auth/activate.html?uid=', mail.outbox[0].body)
        self.assertIn('/pages/auth/confirm_password.html?uid=', mail.outbox[1].body)
        self.assertTrue(all('token=' in message.body for message in mail.outbox))
