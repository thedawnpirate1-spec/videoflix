"""Token and background mail helpers for account workflows."""

from urllib.parse import urlencode

import django_rq
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode


class ActivationTokenGenerator(PasswordResetTokenGenerator):
    """Invalidate an activation token as soon as the account becomes active."""

    def _make_hash_value(self, user, timestamp):
        """Include activation status in the token signature."""
        return f'{user.pk}{user.password}{user.is_active}{timestamp}'


activation_token = ActivationTokenGenerator()


def get_token_user(uid):
    """Resolve an encoded user id, returning None for malformed ids."""
    try:
        return get_user_model().objects.get(
            pk=force_str(urlsafe_base64_decode(uid))
        )
    except (
        ValueError,
        TypeError,
        OverflowError,
        UnicodeDecodeError,
        get_user_model().DoesNotExist,
    ):
        return None


def queue_account_mail(user, kind):
    """Enqueue email after the surrounding database transaction commits."""
    transaction.on_commit(
        lambda: django_rq.enqueue(send_account_mail, user.pk, kind)
    )


def account_mail_details(user, kind):
    """Build the subject and frontend link for an account email."""
    generator = PasswordResetTokenGenerator()
    if kind == 'activate':
        generator = activation_token
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    query = urlencode({'uid': uid, 'token': generator.make_token(user)})
    page = 'activate.html' if kind == 'activate' else 'confirm_password.html'
    link = f'{settings.FRONTEND_URL}/pages/auth/{page}?{query}'
    subject = 'Activate your account'
    if kind != 'activate':
        subject = 'Reset your password'
    return subject, link


def send_account_mail(user_id, kind):
    """Send the activation or password reset email from the worker."""
    user = get_user_model().objects.get(pk=user_id)
    subject, link = account_mail_details(user, kind)
    context = {'link': link, 'subject': subject, 'kind': kind}
    html = render_to_string('accounts/email.html', context)
    sender = settings.DEFAULT_FROM_EMAIL
    message = EmailMultiAlternatives(
        subject, f'{subject}: {link}', sender, [user.email])
    message.attach_alternative(html, 'text/html')
    message.send()


def valid_access_token(raw_token):
    """Issue an access token only for an existing active user."""
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken(raw_token)
    if (
        not get_user_model()
        .objects.filter(pk=refresh['user_id'], is_active=True)
        .exists()
    ):
        raise TokenError('User is inactive or missing.')
    return refresh.access_token
