from django.db import models
import os

def upload_to(instance, filename):
    return f'audio/{filename}'

class Song(models.Model):
    title = models.CharField(max_length=200, default="Bài hát không tên")
    audio_file = models.FileField(upload_to=upload_to)
    lyrics = models.TextField(blank=True, help_text="Nhập lời bài hát, mỗi dòng một câu")
    lyrics_timing = models.JSONField(default=list, blank=True, help_text="Thời gian cho mỗi câu lời (tự động tạo)")
    
    # Phân tích nhạc lý
    tempo = models.FloatField(null=True, blank=True, help_text="Tempo (BPM)")
    key = models.CharField(max_length=10, blank=True, help_text="Giọng (Key)")
    time_signature = models.CharField(max_length=10, default="4/4", help_text="Nhịp")
    duration = models.FloatField(null=True, blank=True, help_text="Độ dài bài hát (giây)")
    
    # Phân tích hợp âm và nhạc lý
    chords = models.JSONField(default=list, blank=True, help_text="Danh sách hợp âm")
    beats = models.JSONField(default=list, blank=True, help_text="Vị trí các nhịp")
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return self.title
    
    def delete(self, *args, **kwargs):
        if self.audio_file:
            if os.path.isfile(self.audio_file.path):
                os.remove(self.audio_file.path)
        super().delete(*args, **kwargs)
