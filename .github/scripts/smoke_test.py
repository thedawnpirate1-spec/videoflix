"""Exercise the complete Docker stack with a disposable test account."""

import http.cookiejar
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

BASE_URL = 'http://127.0.0.1:8000/api/'
EMAIL = 'ci@example.com'
PASSWORD = 'CIstrongpass123!'
OPENER = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def compose(*args):
    """Run Docker Compose and return its output."""
    command = ['docker', 'compose', *args]
    return subprocess.check_output(
        command, text=True, stderr=subprocess.STDOUT
    )


def api(path, data=None):
    """Call the local API and return its status and decoded response."""
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(BASE_URL + path, data=body)
    request.add_header('Content-Type', 'application/json')
    try:
        response = OPENER.open(request, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, response.read()


def wait_for(condition, description, timeout=180):
    """Poll a condition until it succeeds or raises a useful timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = condition()
            if result:
                return result
        except (urllib.error.URLError, subprocess.CalledProcessError):
            pass
        time.sleep(2)
    raise RuntimeError(f'Timed out waiting for {description}')


def mail_link(page):
    """Find a frontend link printed by the real background email job."""
    log = compose('logs', '--no-color', 'worker')
    pattern = rf'http://127\.0\.0\.1:5500/pages/auth/{page}\?'
    pattern += r'uid=([^&\s]+)&token=([^\s]+)'
    found = re.findall(pattern, log)
    return found[-1] if found else None


def check_accounts():
    """Register, activate, authenticate and refresh through HTTP."""
    data = {
        'email': EMAIL,
        'password': PASSWORD,
        'confirmed_password': PASSWORD,
    }
    assert api('register/', data)[0] == 201
    uid, token = wait_for(
        lambda: mail_link('activate.html'), 'activation email'
    )
    assert api(f'activate/{uid}/{token}/')[0] == 200
    assert api('login/', {'email': EMAIL, 'password': PASSWORD})[0] == 200
    assert api('token/refresh/', {})[0] == 200


def shell(code):
    """Run a Django shell command inside the web container."""
    return compose(
        'exec', '-T', 'web', 'python', 'manage.py', 'shell', '-c', code
    )


def create_test_video():
    """Generate and upload a video through the Django admin interface."""
    command = ['exec', '-T', 'web', 'ffmpeg', '-y', '-loglevel', 'error']
    command += ['-f', 'lavfi', '-i', 'color=c=black:s=96x64:r=1:d=2']
    command += ['-c:v', 'libx264', '/app/media/ci.mp4']
    compose(*command)
    code = 'python manage.py shell < .github/scripts/admin_upload.py'
    compose('exec', '-T', 'web', 'sh', '-c', code)


def video_status():
    """Read the processing state without assuming queue timing."""
    code = 'from videos.models import Video; '
    code += "print('CI_STATUS=' + Video.objects.get(title='CI video').status)"
    output = shell(code)
    if 'CI_STATUS=failed' in output:
        raise RuntimeError('The video processing job failed')
    return 'CI_STATUS=ready' in output


def check_video():
    """Wait for the real worker and verify the playlist and segment."""
    create_test_video()
    wait_for(video_status, 'video processing')
    status, body = api('video/')
    items = json.loads(body)
    assert status == 200 and len(items) == 1
    video_id = items[0]['id']
    for resolution in ('480p', '720p', '1080p'):
        check_resolution(video_id, resolution)


def check_resolution(video_id, resolution):
    """Read a playlist and its first transport stream."""
    path = f'video/{video_id}/{resolution}/'
    status, playlist = api(path + 'index.m3u8')
    assert status == 200 and b'#EXTM3U' in playlist
    lines = playlist.decode().splitlines()
    segment = next(line for line in lines if line.endswith('.ts'))
    assert api(path + segment)[0] == 200


def check_reset_and_logout():
    """Verify reset delivery, replay protection and token blacklisting."""
    assert api('password_reset/', {'email': EMAIL})[0] == 200
    uid, token = wait_for(
        lambda: mail_link('confirm_password.html'), 'reset email'
    )
    path = f'password_confirm/{uid}/{token}/'
    password = 'ChangedCIpass123!'
    data = {'new_password': password, 'confirm_password': password}
    assert api(path, data)[0] == 200
    assert api(path, data)[0] == 400
    assert api('logout/', {})[0] == 200
    assert api('token/refresh/', {})[0] == 400


def main():
    """Run the Docker-backed smoke test."""
    wait_for(lambda: api('video/')[0] in (401, 403), 'web service')
    check_accounts()
    check_video()
    check_reset_and_logout()
    print('Docker integration smoke test passed.')


if __name__ == '__main__':
    main()
