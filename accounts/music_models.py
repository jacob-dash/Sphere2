from django.conf import settings
from django.db import models


class MusicTrack(models.Model):
    """Model for storing music tracks"""
    
    title = models.CharField(max_length=500)
    artist = models.CharField(max_length=500, blank=True, default="Unknown Artist")
    duration = models.IntegerField(default=0, help_text="Duration in seconds")
    
    # File storage
    audio_file = models.FileField(
        upload_to='music/',
        help_text='Upload MP3, M4A, or OGG audio file'
    )
    
    # Metadata
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='music_tracks'
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    play_count = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-uploaded_at']
        indexes = [
            models.Index(fields=['uploaded_by']),
            models.Index(fields=['-uploaded_at']),
        ]
    
    def __str__(self):
        return f"{self.artist} - {self.title}"
