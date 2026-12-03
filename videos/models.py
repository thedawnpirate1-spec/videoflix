"""Video metadata and processing state."""

from django.db import models


class Video(models.Model):
    """Store an uploaded video and its public metadata."""

    title = models.CharField(max_length=200)
    description = models.TextField()
    category = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    source = models.FileField(upload_to='uploads/')
    thumbnail = models.ImageField(upload_to='thumbnails/', blank=True)
    status = models.CharField(
        max_length=20,
        default='pending',
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('ready', 'Ready'),
            ('failed', 'Failed'),
        ],
    )

    def __str__(self):
        """Return the title in the admin interface."""
        return self.title
