from django.conf import settings
from django.db import models


class AnimeScheduleCache(models.Model):
    episode = models.IntegerField()
    total_episodes = models.IntegerField(null=True, blank=True)
    airing_at = models.IntegerField()
    title = models.CharField(max_length=500)
    day_of_week = models.CharField(max_length=10)
    anilist_id = models.IntegerField(unique=True)
    cached_at = models.BigIntegerField()
    cover_image = models.URLField(max_length=500, blank=True, default="")
    description = models.TextField(blank=True, default="")
    genres = models.CharField(max_length=500, blank=True, default="")
    studio = models.CharField(max_length=200, blank=True, default="")
    is_adult = models.BooleanField(default=False)

    class Meta:
        ordering = ["day_of_week", "airing_at"]
        indexes = [
            models.Index(fields=["day_of_week", "airing_at"]),
            models.Index(fields=["cached_at"]),
        ]

    def __str__(self):
        return f"{self.title} - {self.day_of_week}"


class AniListAuth(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    access_token = models.TextField()
    token_type = models.CharField(max_length=50, blank=True, default="")
    refresh_token = models.TextField(blank=True, default="")
    expires_at = models.BigIntegerField(null=True, blank=True)
    scopes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AniListAuth({self.user_id})"
