"""Invalidate cached catalog entries when video metadata changes."""

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from .models import Video


@receiver([post_save, post_delete], sender=Video)
def invalidate_catalog(sender, **kwargs):
    """Clear the cached video IDs after a save or deletion."""
    cache.delete('video_catalog_ids')
