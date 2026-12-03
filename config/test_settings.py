"""Test settings using isolated, in-memory services."""

from .settings import *  # noqa: F403

DATABASES = {
    'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}
}
CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}
}
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
