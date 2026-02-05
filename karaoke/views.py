import os
import json
import tempfile
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.core.files import File
from .models import Song
from .utils import analyze_audio, sync_lyrics_with_audio, extract_lyrics_with_whisper, download_from_url

def home(request):
    songs = Song.objects.all()
    return render(request, 'karaoke/home.html', {'songs': songs})

@csrf_exempt
def upload_song(request):
    if request.method == 'POST':
        title = request.POST.get('title', 'Bài hát không tên')
        audio_file = request.FILES.get('audio_file')
        url = request.POST.get('url', '').strip()
        lyrics = request.POST.get('lyrics', '')
        auto_extract_lyrics = request.POST.get('auto_extract_lyrics', 'off') == 'on'
        language = request.POST.get('language', '') or None
        
        try:
            audio_path = None
            
            # Xử lý upload từ URL (YouTube/TikTok)
            if url:
                try:
                    print(f"Downloading from URL: {url}")
                    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.mp3')
                    temp_file.close()
                    audio_path = download_from_url(url, temp_file.name)
                    print(f"Downloaded to: {audio_path}")
                    
                    # Tạo Song với file đã download
                    with open(audio_path, 'rb') as f:
                        song = Song.objects.create(
                            title=title,
                            audio_file=File(f, name=os.path.basename(audio_path)),
                            lyrics=lyrics
                        )
                except Exception as e:
                    return JsonResponse({
                        'success': False,
                        'error': f'Lỗi download từ URL: {str(e)}'
                    })
            # Xử lý upload file
            elif audio_file:
                song = Song.objects.create(
                    title=title,
                    audio_file=audio_file,
                    lyrics=lyrics
                )
                audio_path = song.audio_file.path
            else:
                return JsonResponse({
                    'success': False,
                    'error': 'Vui lòng chọn file hoặc nhập URL'
                })
            
            # Phân tích audio
            audio_path = song.audio_file.path
            
            # Tự động extract lyrics (truyền song_id để lưu vocals với tên vocals_song_{id}.mp3)
            whisper_timing = None
            if auto_extract_lyrics:
                try:
                    print("Đang extract lyrics bằng Whisper...")
                    whisper_result = extract_lyrics_with_whisper(audio_path, language=language, song_id=song.id)
                    if whisper_result['text']:
                        if not lyrics or lyrics.strip() == '':
                            song.lyrics = whisper_result['text']
                        # Chỉ dùng whisper_timing nếu có timestamps thực sự (không phải empty list)
                        if whisper_result.get('timing') and len(whisper_result['timing']) > 0:
                            # Kiểm tra xem có timestamps hợp lệ không (không phải tất cả đều 0.0)
                            has_valid_timestamps = any(
                                item.get('start', 0) > 0 or item.get('end', 0) > 0 
                                for item in whisper_result['timing']
                            )
                            if has_valid_timestamps:
                                whisper_timing = whisper_result['timing']
                except Exception as e:
                    print(f"Lỗi extract lyrics: {e}")
            
            # Phân tích nhạc lý
            analysis = analyze_audio(audio_path)
            
            song.tempo = analysis['tempo']
            song.key = analysis['key']
            song.time_signature = analysis['time_signature']
            song.duration = analysis['duration']
            song.chords = analysis['chords']
            song.beats = analysis['beats']
            
            # Đồng bộ lời với audio
            if song.lyrics:
                print(f"DEBUG: song.lyrics có {len(song.lyrics.splitlines())} dòng")
                print(f"DEBUG: whisper_timing = {whisper_timing}")
                
                lyrics_timing = sync_lyrics_with_audio(
                    song.lyrics, 
                    analysis['beats'], 
                    analysis['duration'],
                    whisper_timing=whisper_timing,
                    audio_path=audio_path  # Truyền audio_path để dùng advanced sync
                )
                
                print(f"DEBUG: Sau sync_lyrics_with_audio có {len(lyrics_timing)} items trong lyrics_timing")
                
                # Đảm bảo lyrics_timing được sắp xếp theo thời gian
                if lyrics_timing:
                    lyrics_timing.sort(key=lambda x: x.get('start', 0))
                    # Debug: In ra vài items đầu
                    for i, item in enumerate(lyrics_timing[:3]):
                        print(f"  Item {i}: start={item.get('start')}, end={item.get('end')}, line={item.get('line', '')[:50]}")
                
                song.lyrics_timing = lyrics_timing
            
            song.save()
            
            # Xóa file temp nếu có (chỉ xóa file trong temp directory)
            if url:
                try:
                    if 'temp_file' in locals() and os.path.exists(temp_file.name):
                        # Chỉ xóa temp file, không xóa file đã lưu trong media
                        if temp_file.name != song.audio_file.path:
                            os.unlink(temp_file.name)
                except:
                    pass
            
            return JsonResponse({
                'success': True,
                'song_id': song.id,
                'redirect_url': f'/play/{song.id}/'
            })
            
        except Exception as e:
            import traceback
            error_detail = traceback.format_exc()
            print(f"Lỗi chi tiết: {error_detail}")
            return JsonResponse({
                'success': False,
                'error': f'Lỗi phân tích audio: {str(e)}'
            })
    
    return render(request, 'karaoke/upload.html')

def play_song(request, song_id):
    song = get_object_or_404(Song, id=song_id)
    # Serialize JSON fields để truyền vào template
    import json
    
    # Đảm bảo lyrics_timing được sắp xếp theo thời gian
    lyrics_timing = song.lyrics_timing if song.lyrics_timing else []
    if lyrics_timing:
        lyrics_timing = sorted(lyrics_timing, key=lambda x: x.get('start', 0))
    
    # Tạo một copy của song với lyrics_timing đã sắp xếp để truyền vào template
    # (không thể modify song object trực tiếp vì nó là instance từ database)
    context = {
        'song': song,
        'lyrics_timing_sorted': lyrics_timing,  # Truyền lyrics_timing đã sắp xếp
        'beats_json': json.dumps(song.beats if song.beats else []),
        'chords_json': json.dumps(song.chords if song.chords else []),
        'lyrics_timing_json': json.dumps(lyrics_timing),
    }
    return render(request, 'karaoke/play.html', context)

@csrf_exempt
def delete_song(request, song_id):
    """Xóa bài hát và file vocals liên quan"""
    if request.method == 'POST':
        song = get_object_or_404(Song, id=song_id)
        try:
            # Xóa file audio nếu tồn tại
            if song.audio_file:
                if os.path.isfile(song.audio_file.path):
                    os.remove(song.audio_file.path)
            
            # Xóa file vocals nếu tồn tại
            if song.audio_file:
                # Tìm file vocals với song_id (cách mới)
                media_root = os.path.dirname(os.path.dirname(song.audio_file.path))
                vocals_dir = os.path.join(media_root, 'vocals')
                vocals_path = os.path.join(vocals_dir, f'vocals_song_{song_id}.mp3')
                
                # Nếu không tìm thấy với song_id, thử tìm với tên file gốc (cách cũ)
                if not os.path.exists(vocals_path):
                    audio_basename = os.path.splitext(os.path.basename(song.audio_file.path))[0]
                    vocals_path = os.path.join(vocals_dir, f'vocals_{audio_basename}.mp3')
                
                if os.path.exists(vocals_path):
                    try:
                        os.remove(vocals_path)
                        print(f"✓ Đã xóa file vocals: {vocals_path}")
                    except Exception as e:
                        print(f"⚠️ Không thể xóa file vocals: {e}")
            
            song.delete()
            return JsonResponse({'success': True, 'message': 'Đã xóa bài hát thành công'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid request'})

@csrf_exempt
def update_lyrics_timing(request, song_id):
    if request.method == 'POST':
        song = get_object_or_404(Song, id=song_id)
        try:
            data = json.loads(request.body)
            lyrics_timing = data.get('lyrics_timing', [])
            song.lyrics_timing = lyrics_timing
            song.save()
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
    return JsonResponse({'success': False, 'error': 'Invalid request'})
