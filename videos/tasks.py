"""Background processing for uploaded videos."""

import subprocess
from pathlib import Path

from django.conf import settings
from django.core.files import File
from .models import Video


def run_ffmpeg(arguments):
    """Run FFmpeg and raise an error if processing fails."""
    subprocess.run(
        ['ffmpeg', '-y', '-loglevel', 'error', *arguments], check=True
    )


def create_thumbnail(video, directory):
    """Extract a thumbnail from the first frame."""
    output = directory / 'thumbnail.jpg'
    run_ffmpeg(['-i', video.source.path, '-frames:v', '1', str(output)])
    with output.open('rb') as image:
        video.thumbnail.save(f'{video.pk}.jpg', File(image), save=False)


def create_hls(video, directory, resolution):
    """Create one HLS playlist and its transport stream segments."""
    output = directory / resolution
    output.mkdir(parents=True, exist_ok=True)
    height = resolution[:-1]
    arguments = ['-i', video.source.path, '-vf', f'scale=-2:{height}']
    arguments += ['-c:v', 'libx264', '-c:a', 'aac', '-hls_time', '6']
    arguments += ['-hls_playlist_type', 'vod', '-hls_segment_filename']
    arguments += [str(output / '%03d.ts'), str(output / 'index.m3u8')]
    run_ffmpeg(arguments)


def process_video(video_id):
    """Generate the thumbnail and all required qualities in the worker."""
    video = Video.objects.get(pk=video_id)
    directory = Path(settings.MEDIA_ROOT) / 'hls' / str(video.pk)
    video.status = 'processing'
    video.save(update_fields=['status'])
    try:
        create_video_files(video, directory)
        video.status = 'ready'
    except (OSError, subprocess.CalledProcessError):
        video.status = 'failed'
        raise
    finally:
        video.save(update_fields=['status', 'thumbnail'])


def create_video_files(video, directory):
    """Create the thumbnail and all supported stream qualities."""
    directory.mkdir(parents=True, exist_ok=True)
    create_thumbnail(video, directory)
    for resolution in ('480p', '720p', '1080p'):
        create_hls(video, directory, resolution)
