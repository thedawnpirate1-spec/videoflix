"""Upload the synthetic CI video through the Django admin."""

from django.contrib.auth import get_user_model
from django.test import Client

user = get_user_model().objects.create_superuser(
    'admin@example.com', 'AdminPass123!'
)
client = Client(HTTP_HOST='localhost')
client.force_login(user)
with open('/app/media/ci.mp4', 'rb') as video:
    data = {
        'title': 'CI video',
        'description': 'CI',
        'category': 'Drama',
        'source': video,
    }
    response = client.post('/admin/videos/video/add/', data)
assert response.status_code == 302, response.status_code
