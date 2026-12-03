"""Serialization of the public video catalog."""

from rest_framework import serializers
from .models import Video


class VideoSerializer(serializers.ModelSerializer):
    """Return the fields used by the provided frontend."""

    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        """Select public video metadata."""

        model = Video
        fields = (
            'id',
            'created_at',
            'title',
            'description',
            'thumbnail_url',
            'category',
        )

    def get_thumbnail_url(self, video):
        """Build an absolute URL for the thumbnail."""
        return self.context['request'].build_absolute_uri(
            f'/api/video/{video.pk}/thumbnail/'
        )
