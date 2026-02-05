from django.contrib import admin
from .models import Song

@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = ['title', 'tempo', 'key', 'time_signature', 'duration', 'created_at']
    list_filter = ['created_at']
    search_fields = ['title']
