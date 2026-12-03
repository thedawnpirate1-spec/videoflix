"""Helpers for JWT cookies."""

from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken


def set_token_cookie(response, name, token):
    """Set an HttpOnly token cookie with the configured security attributes."""
    lifetime = int(token.lifetime.total_seconds())
    response.set_cookie(
        name,
        str(token),
        max_age=lifetime,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        path='/api/',
    )


def set_login_cookies(response, user):
    """Issue a refresh token and its associated access token."""
    refresh = RefreshToken.for_user(user)
    set_token_cookie(response, 'refresh_token', refresh)
    set_token_cookie(response, 'access_token', refresh.access_token)


def clear_token_cookies(response):
    """Remove cookies using the same path and SameSite policy."""
    for name in ('access_token', 'refresh_token'):
        response.delete_cookie(
            name, path='/api/', samesite=settings.COOKIE_SAMESITE
        )
