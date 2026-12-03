"""Tests for the video catalog and stream endpoints."""
import tempfile
from pathlib import Path
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import Video


class VideoApiTests(TestCase):
    """Verify catalog visibility and protected HLS files."""

    def setUp(self):
        """Create an authenticated user and a ready video."""
        self.user = get_user_model().objects.create_user('user@example.com', 'StrongPass123!')
        self.client = APIClient()
        self.video = Video.objects.create(title='Example', description='Description', category='Drama',
                                          source='uploads/movie.mp4', thumbnail='thumbnails/movie.jpg', status='ready')

    def test_catalog_requires_authentication(self):
        """Only authenticated users can list videos."""
        self.assertIn(self.client.get('/api/video/').status_code, (401, 403))
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/video/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['title'], 'Example')

    def test_playlist_and_segment_are_protected(self):
        """Serve existing HLS files and reject unknown resolutions."""
        self.client.force_authenticate(self.user)
        with tempfile.TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            directory = Path(root) / 'hls' / str(self.video.pk) / '480p'
            directory.mkdir(parents=True)
            (directory / 'index.m3u8').write_text('#EXTM3U\n000.ts\n')
            (directory / '000.ts').write_bytes(b'test')
            base = f'/api/video/{self.video.pk}/480p/'
            for name in ('index.m3u8', '000.ts', '000.ts/'):
                response = self.client.get(base + name)
                self.assertEqual(response.status_code, 200)
                response.close()
            self.assertEqual(self.client.get(f'/api/video/{self.video.pk}/bad/000.ts').status_code, 404)

