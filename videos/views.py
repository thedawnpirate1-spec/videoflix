"""Video catalog and protected HLS endpoints."""

from pathlib import Path

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Video
from .serializers import VideoSerializer
from .utils import cached_videos, stream_file


class VideoListView(APIView):
    """List fully processed videos for authenticated users."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Return an unpaginated newest-first catalog."""
        serializer = VideoSerializer(
            cached_videos(), many=True, context={'request': request}
        )
        return Response(serializer.data)


class StreamView(APIView):
    """Serve an authenticated HLS playlist or transport stream."""

    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution, filename):
        """Validate the requested video and return its media file."""
        path = stream_file(movie_id, resolution, filename)
        content_type = 'video/MP2T'
        if filename.endswith('.m3u8'):
            content_type = 'application/vnd.apple.mpegurl'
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
        return FileResponse(
            video.thumbnail.open('rb'), content_type='image/jpeg'
        )
