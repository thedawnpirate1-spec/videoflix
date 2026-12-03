"""Video application configuration."""

from django.apps import AppConfig


class VideosConfig(AppConfig):
    """Register video signals when the application starts."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'videos'

    def ready(self):
        """Connect catalog invalidation signals."""
        from . import signals  # noqa: F401
