"""Video catalog and protected HLS endpoints."""
import re
from pathlib import Path
from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Video
from .serializers import VideoSerializer


class VideoListView(APIView):
    """List fully processed videos for authenticated users."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Return an unpaginated newest-first catalog."""
        ids = cache.get('video_catalog_ids')
        if ids is None:
            ids = list(Video.objects.filter(status='ready').order_by('-created_at', '-id').values_list('id', flat=True))
            cache.set('video_catalog_ids', ids, timeout=300)
        videos = Video.objects.in_bulk(ids)
        ordered = [videos[pk] for pk in ids if pk in videos and videos[pk].status == 'ready']
        return Response(VideoSerializer(ordered, many=True, context={'request': request}).data)


class StreamView(APIView):
    """Serve an authenticated HLS playlist or transport stream."""
    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution, filename):
        """Validate the requested video and return its media file."""
        if resolution not in ('480p', '720p', '1080p'):
            raise Http404
        if filename != 'index.m3u8' and not re.fullmatch(r'\d+\.ts', filename):
            raise Http404
        get_object_or_404(Video, pk=movie_id, status='ready')
        path = Path(settings.MEDIA_ROOT) / 'hls' / str(movie_id) / resolution / filename
        if not path.is_file():
            raise Http404
        content_type = 'application/vnd.apple.mpegurl' if filename.endswith('.m3u8') else 'video/MP2T'
        return FileResponse(path.open('rb'), content_type=content_type)


class ThumbnailView(APIView):
    """Serve thumbnails for ready videos to ordinary image elements."""
    authentication_classes = []
    permission_classes = []

    def get(self, request, movie_id):
        """Return the thumbnail belonging to a ready video."""
        video = get_object_or_404(Video, pk=movie_id, status='ready')
        if not video.thumbnail or not Path(video.thumbnail.path).is_file():
            raise Http404
        return FileResponse(video.thumbnail.open('rb'), content_type='image/jpeg')

