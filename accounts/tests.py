"""Tests for registration, authentication, and email links."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.test import TestCase
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from .utils import activation_token, send_account_mail

EMAIL = 'user@example.com'
PASSWORD = 'StrongPass123!'


def make_user(**kwargs):
    """Create a test user with known credentials."""
    return get_user_model().objects.create_user(EMAIL, PASSWORD, **kwargs)


def post_json(client, path, data):
    """Send a JSON request using Django's test client."""
    return client.post(path, data, content_type='application/json')


def login(client):
    """Log in using the standard test credentials."""
    data = {'email': EMAIL, 'password': PASSWORD}
    return post_json(client, '/api/login/', data)


class UserModelTests(TestCase):
    """Verify user creation and password storage."""

    def test_create_user_uses_email_and_hashes_password(self):
        """Normalize the address and never store a plain text password."""
        user = get_user_model().objects.create_user(
            'USER@Example.com', PASSWORD)
        self.assertEqual(user.email, EMAIL)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)


class RegistrationTests(TestCase):
    """Verify registration and activation behavior."""

    @patch('accounts.utils.django_rq.enqueue')
    def test_registration_creates_inactive_user_and_queues_mail(self, enqueue):
        """Queue activation after commit without returning the token."""
        data = {'email': EMAIL, 'password': PASSWORD}
        data['confirmed_password'] = PASSWORD
        with self.captureOnCommitCallbacks(execute=True):
            response = post_json(self.client, '/api/register/', data)
        user = get_user_model().objects.get(email=EMAIL)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('token', response.json())
        self.assertFalse(user.is_active)
        enqueue.assert_called_once()

    def test_activation_cannot_be_replayed(self):
        """Activate once and reject subsequent use of the same link."""
        user = make_user(is_active=False)
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        path = f'/api/activate/{uid}/{activation_token.make_token(user)}/'
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 400)


class LoginTests(TestCase):
    """Verify cookies, refresh blacklisting and origin protection."""

    def setUp(self):
        """Create an active account."""
        make_user()
        self.client = APIClient()

    def test_login_refresh_and_logout(self):
        """Issue cookies and reject a refresh token after logout."""
        response = login(self.client)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies['access_token']['httponly'])
        refresh_url = '/api/token/refresh/'
        result = post_json(self.client, refresh_url, {})
        self.assertEqual(result.status_code, 200)
        token = self.client.cookies['refresh_token'].value
        result = post_json(self.client, '/api/logout/', {})
        self.assertEqual(result.status_code, 200)
        self.client.cookies['refresh_token'] = token
        result = post_json(self.client, refresh_url, {})
        self.assertEqual(result.status_code, 401)

    def test_untrusted_origin_is_rejected(self):
        """Block state-changing requests from unrelated browser origins."""
        response = self.client.post('/api/login/', {}, format='json',
                                    HTTP_ORIGIN='https://evil.example')
        self.assertEqual(response.status_code, 403)


class PasswordResetTests(TestCase):
    """Verify password reset privacy and token reuse protection."""

    @patch('accounts.views.queue_account_mail')
    def test_known_and_unknown_email_get_same_response(self, queue):
        """Do not disclose whether an email belongs to an account."""
        make_user()
        url = '/api/password_reset/'
        known = post_json(self.client, url, {'email': EMAIL})
        unknown = post_json(self.client, url, {'email': 'missing@example.com'})
        self.assertEqual((known.status_code, known.json()),
                         (unknown.status_code, unknown.json()))
        queue.assert_called_once()

    def test_password_change_invalidates_reset_link(self):
        """Accept a reset token once and reject its reuse."""
        user = make_user()
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        path = f'/api/password_confirm/{uid}/{token}/'
        new = 'NewStrongPass123!'
        data = {'new_password': new, 'confirm_password': new}
        self.assertEqual(post_json(self.client, path, data).status_code, 200)
        self.assertEqual(post_json(self.client, path, data).status_code, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        self.assertFalse(user.check_password(PASSWORD))


class RefreshDisabledUserTests(TestCase):
    """Prevent disabled users from renewing their access."""

    def test_inactive_user_cannot_refresh(self):
        """Reject a previously issued refresh cookie after deactivation."""
        user = make_user()
        client = APIClient()
        login(client)
        user.is_active = False
        user.save(update_fields=['is_active'])
        response = post_json(client, '/api/token/refresh/', {})
        self.assertEqual(response.status_code, 401)


class AccountEmailTests(TestCase):
    """Verify generated activation and reset email links."""

    def test_account_emails_point_to_frontend_pages(self):
        """Include encoded user and token parameters in both emails."""
        user = make_user()
        for kind in ('activate', 'reset'):
            send_account_mail(user.pk, kind)
        self.assertIn('/pages/auth/activate.html?uid=', mail.outbox[0].body)
        reset_link = '/pages/auth/confirm_password.html?uid='
        self.assertIn(reset_link, mail.outbox[1].body)
        self.assertTrue(all('token=' in m.body for m in mail.outbox))


class RegistrationValidationTests(TestCase):
    """Check invalid and inactive account behavior."""

    def test_weak_password_is_rejected(self):
        """Return a client error for an invalid password."""
        data = {'email': EMAIL, 'password': '123', 'confirmed_password': '123'}
        response = post_json(self.client, '/api/register/', data)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(email=EMAIL).exists())

    def test_inactive_account_cannot_log_in(self):
        """Require activation before the first login."""
        make_user(is_active=False)
        self.assertEqual(login(self.client).status_code, 401)

    def test_invalid_activation_link_is_rejected(self):
        """Reject an activation request for an invalid user and token."""
        response = self.client.get('/api/activate/invalid/invalid/')
        self.assertEqual(response.status_code, 400)


class ExpiredTokenTests(TestCase):
    """Reject activation and reset tokens after their configured lifetime."""

    def test_expired_tokens_are_rejected(self):
        """Reject both token types after 24 hours."""
        from datetime import datetime, timedelta
        from django.test import override_settings
        user = make_user(is_active=False)
        now = datetime.now()
        method = 'django.contrib.auth.tokens.PasswordResetTokenGenerator._now'
        generators = (activation_token, default_token_generator)
        with override_settings(PASSWORD_RESET_TIMEOUT=86400):
            with patch(method, return_value=now):
                tokens = [g.make_token(user) for g in generators]
            with patch(method, return_value=now + timedelta(hours=25)):
                for generator, token in zip(generators, tokens):
                    self.assertFalse(generator.check_token(user, token))

