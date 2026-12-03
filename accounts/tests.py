"""Tests for the email-based user model."""
from django.contrib.auth import get_user_model
from django.test import TestCase


class UserModelTests(TestCase):
    """Verify user creation and password storage."""

    def test_create_user_uses_email_and_hashes_password(self):
        """Normalize the address and never store a plain text password."""
        user = get_user_model().objects.create_user('USER@Example.com', 'secure-pass')
        self.assertEqual(user.email, 'user@example.com')
        self.assertTrue(user.check_password('secure-pass'))
        self.assertNotEqual(user.password, 'secure-pass')
