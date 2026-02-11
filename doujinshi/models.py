from django.db import models
from django.contrib.auth.models import User
import os


class Doujinshi(models.Model):
    """Model for storing doujinshi metadata and information"""
    
    id = models.IntegerField(primary_key=True)  # External ID
    title = models.CharField(max_length=2000)  # Increased to 2000 for longer titles
    title_japanese = models.CharField(max_length=2000, blank=True, null=True)  # Increased to 2000 for longer titles
    pages = models.IntegerField(default=0)
    cover_url = models.URLField(blank=True, null=True)
    thumbnail_url = models.URLField(blank=True, null=True)
    
    # Local file storage
    local_file = models.FileField(
        upload_to='doujinshi_files/',
        blank=True,
        null=True,
        help_text='Upload ZIP file containing page images (numbered: 1.jpg, 2.jpg, etc.)'
    )
    is_local = models.BooleanField(default=False, help_text='Whether this doujinshi is stored locally')
    
    # Content metadata
    artists = models.JSONField(default=list)  # List of artist IDs
    tags = models.JSONField(default=list)  # List of tag objects
    parodies = models.JSONField(default=list)  # List of parody tags
    characters = models.JSONField(default=list)  # List of character tags
    groups = models.JSONField(default=list)  # List of group tags
    
    # Statistics
    num_favorites = models.IntegerField(default=0)
    upload_date = models.DateTimeField(blank=True, null=True)
    
    # Storage
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-upload_date']
        verbose_name = 'Doujinshi'
        verbose_name_plural = 'Doujinshi'
        indexes = [
            models.Index(fields=['is_local'], name='doujinshi_is_local_idx'),
            models.Index(fields=['title'], name='doujinshi_title_idx'),
            models.Index(fields=['-updated_at'], name='doujinshi_updated_idx'),
        ]
    
    def __str__(self):
        return self.title
    
    def get_local_file_path(self):
        """Get the path to the local file"""
        if self.local_file:
            return self.local_file.path
        return None


class DoujinshiPage(models.Model):
    """Model for storing individual pages of doujinshi"""
    
    doujinshi = models.ForeignKey(Doujinshi, on_delete=models.CASCADE, related_name='page_images')
    page_num = models.IntegerField()
    image_url = models.URLField()
    
    class Meta:
        unique_together = ('doujinshi', 'page_num')
        ordering = ['page_num']
    
    def __str__(self):
        return f"{self.doujinshi.title} - Page {self.page_num}"


class UserDoujinshiBookmark(models.Model):
    """Track user bookmarks/favorites"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='doujinshi_bookmarks')
    doujinshi = models.ForeignKey(Doujinshi, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ('user', 'doujinshi')
        indexes = [
            models.Index(fields=['user'], name='doujinshi_bookmark_user_idx'),
        ]
    
    def __str__(self):
        return f"{self.user.username} bookmarked {self.doujinshi.title}"


class UserDoujinshiProgress(models.Model):
    """Track user reading progress"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='doujinshi_progress')
    doujinshi = models.ForeignKey(Doujinshi, on_delete=models.CASCADE)
    current_page = models.IntegerField(default=1)
    last_read_at = models.DateTimeField(auto_now=True)
    completed = models.BooleanField(default=False)
    
    class Meta:
        unique_together = ('user', 'doujinshi')
    
    def __str__(self):
        return f"{self.user.username} - {self.doujinshi.title}: {self.current_page}/{self.doujinshi.pages}"
