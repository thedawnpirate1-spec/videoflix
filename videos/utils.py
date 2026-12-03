"""Helpers for cached video metadata and protected files."""

import re
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import get_object_or_404

from .models import Video


def cached_videos():
    """Return ready videos in cached, newest-first order."""
    ids = cache.get('video_catalog_ids')
    if ids is None:
        ready = Video.objects.filter(status='ready')
        ordered = ready.order_by('-created_at', '-id')
        ids = list(ordered.values_list('id', flat=True))
        cache.set('video_catalog_ids', ids, timeout=300)
    videos = Video.objects.in_bulk(ids)
    return [videos[pk] for pk in ids
            if pk in videos and videos[pk].status == 'ready']


def stream_file(movie_id, resolution, filename):
    """Resolve an allowed HLS file belonging to a ready video."""
    if resolution not in ('480p', '720p', '1080p'):
        raise Http404
    if filename != 'index.m3u8' and not re.fullmatch(r'\d+\.ts', filename):
        raise Http404
    get_object_or_404(Video, pk=movie_id, status='ready')
    directory = Path(settings.MEDIA_ROOT) / 'hls' / str(movie_id) / resolution
    path = directory / filename
    if not path.is_file():
        raise Http404
    return path
