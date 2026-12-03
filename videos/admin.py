"""Administration for video uploads and processing."""

import django_rq
from django.contrib import admin
from django.db import transaction
from .models import Video
from .tasks import process_video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    """Allow administrators to upload and reprocess videos."""

    list_display = ('title', 'category', 'status', 'created_at')
    readonly_fields = ('status', 'thumbnail', 'created_at')
    actions = ['reprocess_videos']

    def save_model(self, request, obj, form, change):
        """Queue processing for new or replaced video files."""
        should_process = not change or 'source' in form.changed_data
        if should_process:
            obj.status = 'pending'
        super().save_model(request, obj, form, change)
        if should_process:
            transaction.on_commit(
                lambda: django_rq.enqueue(process_video, obj.pk)
            )

    @admin.action(description='Reprocess selected videos')
    def reprocess_videos(self, request, queryset):
        """Queue processing for selected video records."""
        for video in queryset:
            video.status = 'pending'
            video.save(update_fields=['status'])
            transaction.on_commit(
                lambda pk=video.pk: django_rq.enqueue(process_video, pk)
            )
