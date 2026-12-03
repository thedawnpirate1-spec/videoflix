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



class VideoProcessingTests(TestCase):
    """Exercise FFmpeg processing with a tiny generated video."""

    def make_source_video(self, root):
        """Generate and store a short synthetic source video."""
        import subprocess
        from django.core.files import File
        source = Path(root) / 'source.mp4'
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i',
                        'color=c=black:s=64x64:r=1:d=1', '-c:v', 'libx264', str(source)], check=True)
        with source.open('rb') as data:
            return Video.objects.create(title='Test', description='Test', category='Test', source=File(data, name='test.mp4'))

    def test_ffmpeg_generates_all_playlists(self):
        """Generate and validate the thumbnail and all three HLS variants."""
        import shutil
        from .tasks import process_video
        if not shutil.which('ffmpeg'):
            self.skipTest('ffmpeg is not installed')
        with tempfile.TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            video = self.make_source_video(root)
            process_video(video.pk)
            video.refresh_from_db()
            self.assertEqual(video.status, 'ready')
            self.assertTrue(Path(video.thumbnail.path).exists())
            self.assert_playlists_exist(root, video.pk)

    def assert_playlists_exist(self, root, pk):
        """Check each generated playlist."""
        for resolution in ('480p', '720p', '1080p'):
            playlist = Path(root) / 'hls' / str(pk) / resolution / 'index.m3u8'
            self.assertIn('#EXTM3U', playlist.read_text())


class CatalogCacheTests(TestCase):
    """Verify cached catalog changes after video updates."""

    def test_video_changes_invalidate_catalog(self):
        """Refresh the catalog after a ready video changes or is deleted."""
        user = get_user_model().objects.create_user('cache@example.com', 'StrongPass123!')
        client = APIClient()
        client.force_authenticate(user)
        video = Video.objects.create(title='Old', description='Test', category='Drama', status='ready')
        self.assertEqual(client.get('/api/video/').data[0]['title'], 'Old')
        video.title = 'New'
        video.save()
        self.assertEqual(client.get('/api/video/').data[0]['title'], 'New')
        video.delete()
        self.assertEqual(client.get('/api/video/').data, [])
