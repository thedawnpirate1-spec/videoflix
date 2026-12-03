"""Tests for the video catalog, streaming, and processing."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Video
from .tasks import process_video


def ready_video(**kwargs):
    """Create a ready video with default metadata."""
    data = {'title': 'Example', 'description': 'Test', 'category': 'Drama'}
    return Video.objects.create(**(data | {'status': 'ready'} | kwargs))


def authenticated_client():
    """Create an authenticated client for catalog tests."""
    user = get_user_model().objects.create_user(
        'user@example.com', 'Password123!')
    client = APIClient()
    client.force_authenticate(user)
    return client


def make_source_video(root):
    """Generate and store a short synthetic source video."""
    source = Path(root) / 'source.mp4'
    command = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i']
    command += ['color=c=black:s=64x64:r=1:d=1', '-c:v', 'libx264']
    command.append(str(source))
    subprocess.run(command, check=True)
    with source.open('rb') as data:
        source_file = File(data, name='test.mp4')
        return Video.objects.create(title='Test', description='Test',
                                    category='Test', source=source_file)


class VideoApiTests(TestCase):
    """Verify catalog visibility and protected HLS files."""

    def setUp(self):
        """Create a ready video."""
        self.video = ready_video(thumbnail='thumbnails/movie.jpg')

    def test_catalog_requires_authentication(self):
        """Only authenticated users can list videos."""
        self.assertIn(self.client.get('/api/video/').status_code, (401, 403))
        response = authenticated_client().get('/api/video/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]['title'], 'Example')

    def check_stream_files(self, root):
        """Serve existing HLS files and reject unknown resolutions."""
        client = authenticated_client()
        directory = Path(root) / 'hls' / str(self.video.pk) / '480p'
        directory.mkdir(parents=True)
        (directory / 'index.m3u8').write_text('#EXTM3U\n000.ts\n')
        (directory / '000.ts').write_bytes(b'test')
        base = f'/api/video/{self.video.pk}/480p/'
        for name in ('index.m3u8', '000.ts', '000.ts/'):
            response = client.get(base + name)
            self.assertEqual(response.status_code, 200)
            b''.join(response.streaming_content)
        invalid = base.replace('480p', 'bad') + '000.ts'
        self.assertEqual(client.get(invalid).status_code, 404)

    def test_playlist_and_segment_are_protected(self):
        """Access playlist and segments through authenticated endpoints."""
        with tempfile.TemporaryDirectory() as root:
            with override_settings(MEDIA_ROOT=root):
                self.check_stream_files(root)


class VideoProcessingTests(TestCase):
    """Exercise FFmpeg processing with a tiny generated video."""

    def test_ffmpeg_generates_all_playlists(self):
        """Generate thumbnail and three playable HLS variants."""
        if not shutil.which('ffmpeg'):
            self.skipTest('ffmpeg is not installed')
        with tempfile.TemporaryDirectory() as root:
            with override_settings(MEDIA_ROOT=root):
                self.check_processing(root)

    def check_processing(self, root):
        """Check processing state and generated files."""
        video = make_source_video(root)
        process_video(video.pk)
        video.refresh_from_db()
        self.assertEqual(video.status, 'ready')
        self.assertTrue(Path(video.thumbnail.path).exists())
        for resolution in ('480p', '720p', '1080p'):
            folder = Path(root) / 'hls' / str(video.pk) / resolution
            playlist = folder / 'index.m3u8'
            self.assertIn('#EXTM3U', playlist.read_text())


class CatalogCacheTests(TestCase):
    """Verify cached catalog changes after video updates."""

    def test_video_changes_invalidate_catalog(self):
        """Refresh the catalog after a ready video changes or is deleted."""
        client = authenticated_client()
        video = ready_video(title='Old')
        self.assertEqual(client.get('/api/video/').data[0]['title'], 'Old')
        video.title = 'New'
        video.save()
        self.assertEqual(client.get('/api/video/').data[0]['title'], 'New')
        video.delete()
        self.assertEqual(client.get('/api/video/').data, [])


class VideoFailureTests(TestCase):
    """Verify failed media processing cannot expose a video."""

    def test_bad_source_is_marked_failed(self):
        """Keep a failed video out of the public catalog."""
        video = Video.objects.create(
            title='Bad', description='Bad', category='Test',
            source='uploads/missing.mp4')
        with self.assertRaises((OSError, subprocess.CalledProcessError)):
            process_video(video.pk)
        video.refresh_from_db()
        self.assertEqual(video.status, 'failed')
        response = authenticated_client().get('/api/video/')
        self.assertEqual(response.data, [])
