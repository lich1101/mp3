from django.urls import path
from . import views

app_name = 'karaoke'

urlpatterns = [
    path('', views.home, name='home'),
    path('upload/', views.upload_song, name='upload'),
    path('play/<int:song_id>/', views.play_song, name='play'),
    path('delete/<int:song_id>/', views.delete_song, name='delete'),
    path('api/update-timing/<int:song_id>/', views.update_lyrics_timing, name='update_timing'),
]
