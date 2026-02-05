import librosa
import numpy as np
import json
import os
import subprocess
import sys
import tempfile
import yt_dlp
import shutil
from django.conf import settings

def check_ffmpeg():
    """Kiểm tra xem FFmpeg đã được cài đặt chưa"""
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True)
        return result.returncode == 0
    except FileNotFoundError:
        return False


def separate_vocals(audio_path, song_id=None):
    """
    Tách giọng hát (vocals) ra khỏi nhạc nền sử dụng Demucs
    Strategy: Mix vocals với một phần nhạc nền nhẹ để không bị "nuốt chữ"
    song_id: ID của bài hát (nếu có) để lưu file với tên vocals_song_{song_id}.mp3
    Returns: path to vocals file (saved in media/vocals/), or original path if separation fails
    """
    try:
        import demucs.separate
        import torch
        
        print("=" * 50)
        print("ĐANG TÁCH GIỌNG HÁT RA KHỎI NHẠC NỀN...")
        print("Model: htdemucs_ft với shifts=1 (nhanh nhất)")
        print("(htdemucs_ft sẽ chạy 4 models, mỗi model 1 lần = 4 lần tổng cộng)")
        print("(Ưu tiên dùng vocals thuần, chỉ mix 5% nhạc nền nếu cần)")
        print("(Quá trình này có thể mất 30-90 giây tùy độ dài audio)")
        print("=" * 50)
        
        # Tạo thư mục output tạm cho demucs processing
        temp_output_dir = tempfile.mkdtemp(prefix="demucs_")
        
        # Ưu tiên model htdemucs_ft với shifts cao để đảm bảo chữ không bị méo
        # htdemucs_ft: fine-tuned, tốt nhất cho vocals
        # shifts: 15 (giữa 10-20) để tăng độ chính xác và giảm méo chữ
        audio_basename = os.path.splitext(os.path.basename(audio_path))[0]
        vocals_wav_path = None
        others_wav_path = None  # Nhạc nền (others)
        used_model = None
        
        # Chỉ dùng htdemucs_ft với shifts=1 (nhanh nhất)
        # htdemucs_ft là "bag of 4 models" → sẽ chạy 4 models, mỗi model 1 lần = 4 lần tổng cộng
        # Đủ nhanh và chất lượng vẫn tốt vì có 4 models kết hợp
        model_configs = [
            {"name": "htdemucs_ft", "shifts": 1},   # Chỉ dùng shifts=1 (nhanh nhất)
        ]
        
        for config in model_configs:
            model_name = config["name"]
            shifts = config["shifts"]
            
            try:
                print(f"\nChạy model: {model_name} với shifts={shifts}")
                if model_name == "htdemucs_ft":
                    print(f"(htdemucs_ft là bag of 4 models → sẽ thấy 4 progress bars)")
                    print(f"(Với shifts={shifts}, mỗi model chạy {shifts} lần → tổng {4*shifts} lần)")
                    if shifts == 1:
                        print(f"(Nhanh nhất: chỉ chạy 4 lần, mất khoảng 30-90 giây)")
                else:
                    print(f"(Shifts giúp giảm méo chữ nhưng chậm hơn)")
                
                cmd = [
                    sys.executable, "-m", "demucs",
                    "-n", model_name,
                    "--two-stems", "vocals",  # Tách vocals và others
                    "--shifts", str(shifts),  # Tham số shifts để giảm méo chữ
                    "-o", temp_output_dir,
                    audio_path
                ]
                
                print(f"Running: {' '.join(cmd)}")
                print(f"⏳ Đang xử lý... (shifts={shifts})")
                print(f"   (Bạn sẽ thấy progress bar từ Demucs bên dưới)")
                
                # Timeout hợp lý:
                # - htdemucs_ft với shifts=1: ~30-90 giây (4 models × 1 shift)
                # - htdemucs_ft với shifts=5: ~1-2 phút (4 models × 5 shifts)
                if shifts == 1:
                    timeout_seconds = 120  # 2 phút cho shifts=1 (nhanh nhất)
                elif shifts >= 10:
                    timeout_seconds = 300  # 5 phút cho shifts cao
                else:
                    timeout_seconds = 180  # 3 phút cho shifts trung bình
                
                print(f"   Timeout: {timeout_seconds//60} phút")
                
                # Chạy với output real-time để thấy progress
                result = subprocess.run(
                    cmd,
                    stdout=sys.stdout,  # Hiển thị output real-time
                    stderr=sys.stderr,  # Hiển thị error real-time
                    text=True,
                    timeout=timeout_seconds
                )
                
                if result.returncode == 0:
                    # Tìm file vocals và others
                    vocals_path = os.path.join(temp_output_dir, model_name, audio_basename, "vocals.wav")
                    others_path = os.path.join(temp_output_dir, model_name, audio_basename, "no_vocals.wav")
                    
                    # Nếu không tìm thấy, tìm trong toàn bộ temp dir
                    if not os.path.exists(vocals_path):
                        for root, dirs, files in os.walk(temp_output_dir):
                            for f in files:
                                if 'vocal' in f.lower() and f.endswith('.wav'):
                                    vocals_path = os.path.join(root, f)
                                    break
                            if os.path.exists(vocals_path):
                                break
                    
                    if not os.path.exists(others_path):
                        for root, dirs, files in os.walk(temp_output_dir):
                            for f in files:
                                if ('no_vocal' in f.lower() or 'other' in f.lower()) and f.endswith('.wav'):
                                    others_path = os.path.join(root, f)
                                    break
                            if os.path.exists(others_path):
                                break
                    
                    if os.path.exists(vocals_path):
                        vocals_wav_path = vocals_path
                        others_wav_path = others_path if os.path.exists(others_path) else None
                        used_model = f"{model_name} (shifts={shifts})"
                        print(f"✓ Model {model_name} với shifts={shifts} tách thành công!")
                        break
                    else:
                        print(f"⚠️ Model {model_name} không tạo được file vocals")
                else:
                    error_msg = result.stderr[:200] if result.stderr else result.stdout[:200]
                    print(f"⚠️ Model {model_name} với shifts={shifts} lỗi: {error_msg}")
                    
            except subprocess.TimeoutExpired:
                print(f"\n⏱️ Model {model_name} với shifts={shifts} quá chậm (timeout)")
                print(f"   Đang thử config khác với shifts thấp hơn...")
                continue
            except Exception as e:
                print(f"⚠️ Lỗi với model {model_name}: {e}")
                import traceback
                traceback.print_exc()
                continue
        
        if not vocals_wav_path or not os.path.exists(vocals_wav_path):
            print(f"\n❌ Không thể tách vocals với bất kỳ model nào")
            try:
                shutil.rmtree(temp_output_dir, ignore_errors=True)
            except:
                pass
            return audio_path
        
        print(f"\n✓ Đã tách vocals thành công với model: {used_model}")
        print(f"  Vocals: {vocals_wav_path}")
        if others_wav_path:
            print(f"  Others: {others_wav_path}")
        
        # === THỬ VOCALS THUẦN TRƯỚC, CHỈ MIX NẾU CẦN ===
        # Vocals thuần thường tốt hơn cho Whisper (ít noise hơn)
        # Chỉ mix với nhạc nền nếu vocals thuần quá sạch (mất chữ)
        # Giảm % mix xuống 5% để không làm nhiễu Whisper
        final_mixed_wav = os.path.join(temp_output_dir, f"vocals_mixed_{audio_basename}.wav")
        
        # Lưu vocals thuần để có thể dùng sau
        vocals_clean_path = vocals_wav_path
        
        # Thử mix với % thấp hơn (5% thay vì 15%) để không làm nhiễu Whisper
        if others_wav_path and os.path.exists(others_wav_path):
            print(f"\nĐang mix vocals với 5% nhạc nền (giảm từ 15% để không làm nhiễu Whisper)...")
            # Mix: vocals (100%) + others (5%) - giảm xuống để Whisper nghe rõ hơn
            mix_cmd = [
                'ffmpeg',
                '-i', vocals_wav_path,
                '-i', others_wav_path,
                '-filter_complex', '[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.05[out]',
                '-map', '[out]',
                '-ar', '44100',
                '-ac', '2',
                final_mixed_wav,
                '-y'
            ]
            
            mix_result = subprocess.run(mix_cmd, capture_output=True, text=True)
            
            if mix_result.returncode == 0 and os.path.exists(final_mixed_wav):
                print(f"✓ Đã mix vocals với 5% nhạc nền thành công")
                # Giữ cả 2: vocals thuần và vocals mixed để có thể chọn
                # Ưu tiên dùng vocals thuần (ít noise hơn)
                vocals_wav_path = vocals_clean_path  # Dùng vocals thuần trước
            else:
                print(f"⚠️ Không thể mix, sử dụng vocals thuần")
        else:
            print(f"⚠️ Không tìm thấy file nhạc nền, sử dụng vocals thuần")
        
        # === LƯU VÀO MEDIA/VOCALS/ ĐỂ GIỮ LẠI ===
        media_root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(audio_path))), 'media')
        vocals_dir = os.path.join(media_root, 'vocals')
        os.makedirs(vocals_dir, exist_ok=True)
        
        # Nếu có song_id, dùng song_id để đặt tên (tránh trùng lặp)
        # Nếu không, dùng audio_basename (tên file temp)
        if song_id:
            vocals_filename = f"vocals_song_{song_id}.mp3"
            # Xóa file vocals cũ của bài hát này nếu có
            old_vocals_path = os.path.join(vocals_dir, vocals_filename)
            if os.path.exists(old_vocals_path):
                try:
                    os.remove(old_vocals_path)
                    print(f"✓ Đã xóa file vocals cũ của bài hát này")
                except:
                    pass
        else:
            vocals_filename = f"vocals_{audio_basename}.mp3"
        
        final_vocals_path = os.path.join(vocals_dir, vocals_filename)
        
        # Chuyển từ WAV sang MP3 và lưu vào media/vocals/
        print(f"\nĐang chuyển đổi và lưu vocals vào: {final_vocals_path}")
        subprocess.run([
            'ffmpeg', '-i', vocals_wav_path, '-q:a', '2', final_vocals_path, '-y'
        ], capture_output=True)
        
        if os.path.exists(final_vocals_path):
            print(f"✓ Đã lưu vocals thành công: {final_vocals_path}")
            # Cleanup temp dir
            try:
                shutil.rmtree(temp_output_dir, ignore_errors=True)
            except:
                pass
            return final_vocals_path
        else:
            print(f"⚠️ Không thể chuyển đổi sang MP3, sử dụng WAV")
            final_vocals_wav = os.path.join(vocals_dir, f"vocals_{audio_basename}.wav")
            shutil.copy2(vocals_wav_path, final_vocals_wav)
            try:
                shutil.rmtree(temp_output_dir, ignore_errors=True)
            except:
                pass
            return final_vocals_wav
            
    except ImportError:
        print("Demucs chưa được cài đặt. Sử dụng audio gốc.")
        return audio_path
    except subprocess.TimeoutExpired:
        print("Tách vocals quá lâu (timeout). Sử dụng audio gốc.")
        return audio_path
    except Exception as e:
        print(f"Lỗi tách vocals: {e}")
        import traceback
        traceback.print_exc()
        return audio_path

def download_from_url(url, output_path=None):
    """
    Download audio từ YouTube hoặc TikTok URL
    Returns: path to downloaded audio file
    """
    if not output_path:
        output_path = tempfile.mktemp(suffix='.mp3')
    
    # Tạo thư mục temp nếu chưa có
    temp_dir = os.path.dirname(output_path)
    if not os.path.exists(temp_dir):
        os.makedirs(temp_dir)
    
    # Tên file không có extension để yt-dlp tự thêm
    base_path = output_path.replace('.mp3', '')
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': base_path + '.%(ext)s',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        'quiet': False,
        'no_warnings': False,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            
            # Tìm file đã download (yt-dlp sẽ tạo file với extension)
            # Thử các extension phổ biến
            possible_extensions = ['.mp3', '.m4a', '.webm', '.opus']
            for ext in possible_extensions:
                downloaded_file = base_path + ext
                if os.path.exists(downloaded_file):
                    return downloaded_file
            
            # Nếu không tìm thấy, tìm file mới nhất trong thư mục
            dir_path = os.path.dirname(base_path)
            base_name = os.path.basename(base_path)
            if os.path.exists(dir_path):
                files = [f for f in os.listdir(dir_path) if f.startswith(base_name)]
                if files:
                    return os.path.join(dir_path, files[0])
            
            raise Exception("Không tìm thấy file đã download")
    except Exception as e:
        raise Exception(f"Lỗi download từ URL: {str(e)}")

def extract_with_gemini(audio_path, language=None):
    """
    Sử dụng Google Gemini API để transcribe lyrics từ audio
    Gemini hỗ trợ audio trực tiếp và có thể chính xác hơn Whisper
    """
    try:
        import google.generativeai as genai
    except ImportError:
        raise Exception("Chưa cài đặt google-generativeai. Chạy: pip install google-generativeai")
    
    # Lấy API key từ settings hoặc environment variable
    # api_key = getattr(settings, 'GEMINI_API_KEY', None) or os.environ.get('GEMINI_API_KEY')
    api_key = "AIzaSyAVq5_Oe-lFhGxJH3V8sJ-945k4nXn_64o"
    if not api_key:
        raise Exception("Chưa cấu hình GEMINI_API_KEY. Thêm vào settings.py hoặc environment variable")
    
    genai.configure(api_key=api_key)
    
    print("=" * 70)
    print("ĐANG SỬ DỤNG GOOGLE GEMINI API ĐỂ TRANSCRIBE...")
    print("=" * 70)
    print(f"File: {audio_path}")
    print(f"Language: {language or 'Tự động phát hiện'}")
    print("=" * 70)
    
    try:
        # Tải file âm thanh lên trước
        print("Đang upload file audio lên Google Cloud...")
        sample_file = genai.upload_file(
            path=audio_path,
            mime_type="audio/mpeg"
        )
        print(f"✓ Đã upload file thành công: {sample_file.uri}")
        
        # Danh sách models ưu tiên (dựa trên API response của bạn)
        # Ưu tiên các model mới nhất và hỗ trợ multimodal tốt nhất
        model_names = [
            'models/gemini-2.5-flash',           # Mới nhất, hỗ trợ 1M tokens
            'models/gemini-flash-latest',        # Latest version
            'models/gemini-2.0-flash-001',       # Stable version
            'models/gemini-2.0-flash',           # Version 2.0
            'models/gemini-2.5-pro',             # Pro version (chậm hơn nhưng chính xác hơn)
            'models/gemini-pro-latest',          # Pro latest
            'models/gemini-2.5-flash-lite',      # Lite version (nhanh hơn)
        ]
        
        model = None
        model_name_used = None
        
        # Thử từng model name theo thứ tự ưu tiên
        for model_name in model_names:
            try:
                print(f"Thử model: {model_name}...")
                model = genai.GenerativeModel(model_name)
                model_name_used = model_name
                print(f"✓ Model {model_name} khả dụng")
                break
            except Exception as e:
                error_msg = str(e)
                # Nếu lỗi là 404 (model không tồn tại), tiếp tục thử model khác
                if '404' in error_msg or 'not found' in error_msg.lower():
                    print(f"  ⚠️ Model {model_name} không tồn tại")
                else:
                    # Nếu lỗi khác (như quota, permission), có thể thử tiếp hoặc dừng
                    print(f"  ⚠️ Model {model_name} lỗi: {error_msg[:100]}")
                continue
        
        if model is None:
            # Nếu tất cả đều thất bại, thử list models từ API
            print("\nĐang thử list models từ API...")
            try:
                available_models = []
                for m in genai.list_models():
                    if 'generateContent' in m.supported_generation_methods:
                        available_models.append(m.name)
                        # Thử ngay model đầu tiên có "flash" hoặc "pro"
                        if ('flash' in m.name.lower() or 'pro' in m.name.lower()) and model is None:
                            try:
                                print(f"Thử model từ API: {m.name}...")
                                model = genai.GenerativeModel(m.name)
                                model_name_used = m.name
                                print(f"✓ Model {m.name} khả dụng")
                                break
                            except:
                                continue
                
                if model is None and available_models:
                    # Thử model đầu tiên trong danh sách
                    try:
                        model_name_used = available_models[0]
                        print(f"Thử model đầu tiên: {model_name_used}...")
                        model = genai.GenerativeModel(model_name_used)
                        print(f"✓ Model {model_name_used} khả dụng")
                    except Exception as e:
                        print(f"  ⚠️ Lỗi: {e}")
            except Exception as e:
                print(f"  ⚠️ Không thể list models: {e}")
        
        if model is None:
            raise Exception(f"Không thể tìm thấy model nào khả dụng. Đã thử: {', '.join(model_names[:3])}...")
        
        # Tạo prompt dựa trên ngôn ngữ - yêu cầu format chi tiết
        if language == 'vi':
            prompt = (
                "Hãy chép lại lời bài hát này một cách chính xác nhất. "
                "QUAN TRỌNG: Mỗi câu một dòng, không thêm số thứ tự, không thêm dấu ngoặc. "
                "Chỉ trả về lời bài hát thuần túy, mỗi dòng là một câu hoàn chỉnh. "
                "Giữ nguyên cách ngắt câu và xuống dòng như trong bài hát gốc."
            )
        elif language == 'en':
            prompt = (
                "Please transcribe the lyrics of this song as accurately as possible. "
                "IMPORTANT: One line per sentence, no numbering, no brackets. "
                "Return only the pure lyrics, each line is a complete sentence. "
                "Preserve the original sentence breaks and line breaks as in the original song."
            )
        else:
            prompt = (
                "Please transcribe the lyrics of this song as accurately as possible. "
                "IMPORTANT: One line per sentence, no numbering, no brackets. "
                "Return only the pure lyrics, each line is a complete sentence. "
                "Preserve the original sentence breaks and line breaks as in the original song."
            )
        
        # Gửi yêu cầu
        print(f"Đang gửi yêu cầu đến Gemini (model: {model_name_used})...")
        response = model.generate_content([
            prompt,
            sample_file
        ])
        
        # Lấy text từ response
        # Gemini có thể trả về response.text hoặc response.candidates[0].content.parts[0].text
        try:
            lyrics_text = response.text.strip()
        except AttributeError:
            # Fallback nếu response.text không có
            if hasattr(response, 'candidates') and len(response.candidates) > 0:
                lyrics_text = response.candidates[0].content.parts[0].text.strip()
            else:
                raise Exception("Không thể lấy text từ response của Gemini")
        
        print(f"✓ Đã nhận được lyrics từ Gemini (model: {model_name_used})")
        print(f"  Độ dài: {len(lyrics_text)} ký tự")
        
        # Parse lyrics thành các dòng
        lines = [line.strip() for line in lyrics_text.split('\n') if line.strip()]
        
        # Kiểm tra hallucination
        if is_hallucination(lyrics_text):
            print("❌ Kết quả từ Gemini bị hallucination")
            raise Exception("Gemini trả về kết quả không hợp lệ (hallucination)")
        
        # Xóa file đã upload
        try:
            genai.delete_file(sample_file.name)
            print("✓ Đã xóa file khỏi Google Cloud")
        except:
            pass
        
        print(f"✓ Đã extract {len(lines)} dòng lyrics từ Gemini")
        
        # Gemini không trả về timestamps, nên trả về empty timing
        # sync_lyrics_with_audio sẽ tự động tính timestamps dựa trên text và beats
        return {
            'text': lyrics_text,  # Trả về full text với \n để sync_lyrics_with_audio parse
            'timing': [],  # Empty timing - để sync_lyrics_with_audio tự tính
            'language': language or 'unknown'
        }
        
    except Exception as e:
        print(f"❌ Lỗi khi sử dụng Gemini: {e}")
        raise


def extract_lyrics_with_whisper(audio_path, language=None, song_id=None):
    """
    Tự động extract lyrics từ audio sử dụng Whisper (hoàn toàn miễn phí và offline)
    Bước 1: Tách vocals ra khỏi nhạc nền (sử dụng Demucs)
    Bước 2: Transcribe vocals đã tách (sử dụng Whisper)
    language: 'vi' cho tiếng Việt, 'en' cho tiếng Anh, None để tự động phát hiện
    song_id: ID của bài hát (nếu có) để lưu file vocals với tên vocals_song_{song_id}.mp3
    """
    # Kiểm tra FFmpeg
    if not check_ffmpeg():
        raise Exception(
            "FFmpeg chưa được cài đặt. Vui lòng cài đặt FFmpeg:\n"
            "- macOS: brew install ffmpeg\n"
            "- Ubuntu: sudo apt-get install ffmpeg\n"
            "- Windows: Tải từ https://ffmpeg.org/download.html"
        )
    
    # === BƯỚC 1: TÁCH VOCALS RA KHỎI NHẠC NỀN ===
    # Điều này cực kỳ quan trọng cho độ chính xác của Whisper
    vocals_path = separate_vocals(audio_path, song_id=song_id)
    
    # Nếu tách được vocals, sử dụng file vocals
    # Nếu không, sử dụng audio gốc
    transcribe_path = vocals_path if vocals_path != audio_path else audio_path
    is_vocals = (vocals_path != audio_path)  # Đánh dấu đây có phải là file vocals đã tách không
    
    if is_vocals:
        print(f"✓ Đang transcribe từ file VOCALS đã tách (không còn nhạc nền)")
        print(f"  File: {transcribe_path}")
    else:
        print(f"⚠️ Sử dụng audio gốc (có nhạc nền - có thể kém chính xác)")
        print(f"  File: {transcribe_path}")
    
    # === BƯỚC 2: TRANSCRIBE ===
    # Ưu tiên Google Gemini API trước (nếu có API key)
    # Sau đó thử OpenAI Whisper (chính thức) để dùng whisper-large-v3
    # Cuối cùng fallback về faster-whisper nếu các phương pháp trên thất bại
    
    # Thử Gemini trước (nếu có API key)
    gemini_api_key = getattr(settings, 'GEMINI_API_KEY', None) or os.environ.get('GEMINI_API_KEY')
    if gemini_api_key:
        try:
            print("\n" + "=" * 70)
            print("THỬ GOOGLE GEMINI API TRƯỚC...")
            print("=" * 70)
            result = extract_with_gemini(transcribe_path, language=language)
            print("=" * 70)
            print("✓ Hoàn thành với Google Gemini!")
            print("=" * 70)
            return result
        except Exception as e:
            print(f"\n⚠️ Gemini thất bại: {e}")
            print("Chuyển sang thử Whisper...\n")
    else:
        print("\n⚠️ Không có GEMINI_API_KEY, bỏ qua Gemini")
        print("(Để sử dụng Gemini, thêm GEMINI_API_KEY vào settings.py hoặc environment variable)\n")
    
    # Thử OpenAI Whisper (chính thức)
    try:
        import whisper
        print("Using OpenAI Whisper (chính thức)...")
        
        print("Loading Whisper model...")
        # Ưu tiên model lớn hơn để chính xác hơn
        # tiny < base < small < medium < large-v3 < large-v2 < large
        # Nếu đã là vocals (không còn nhạc nền), dùng model lớn nhất
        # Nếu là audio gốc, dùng medium để cân bằng tốc độ và độ chính xác
        model = None
        if is_vocals:
            # Vocals: thử large-v3, large-v2, large, medium
            model_names = ["large-v3", "large-v2", "large", "medium", "small"]
        else:
            # Audio gốc: medium là đủ, không cần large (chậm hơn)
            model_names = ["medium", "small", "base"]
        
        for model_name in model_names:
            try:
                print(f"Thử load model '{model_name}'...")
                model = whisper.load_model(model_name)
                print(f"Đã load model '{model_name}' thành công")
                break
            except Exception as e:
                print(f"Không thể load model '{model_name}': {e}")
                continue
        
        if model is None:
            raise Exception("Không thể load bất kỳ Whisper model nào")
        
        print(f"Transcribing audio: {transcribe_path}")
        
        # Thử nhiều temperature khác nhau để tránh hallucination
        # Temperature 0.0 có thể quá cứng nhắc và dễ hallucinate
        # Temperature cao hơn (0.2-0.4) có thể giúp đa dạng hóa và giảm hallucination
        temperatures_to_try = [0.0, 0.2, 0.4] if is_vocals else [0.0, 0.2]
        best_result = None
        best_score = 0
        
        for temp_idx, temperature in enumerate(temperatures_to_try):
            print(f"\n--- Thử với temperature={temperature} ({temp_idx+1}/{len(temperatures_to_try)}) ---")
            
            # Transcribe với các tham số tối ưu theo tài liệu chính thức để tránh hallucination
            # Tham khảo: https://cookbook.openai.com/examples/whisper_prompting_guide
            transcribe_options = {
                "fp16": False,  # Tắt FP16 để chính xác hơn
                "verbose": False,
                "task": "transcribe",
                "beam_size": 5,  # Beam search với beam size cao hơn để chính xác hơn
                "best_of": 5,  # Thử nhiều lần và chọn kết quả tốt nhất
                "temperature": temperature,  # Thử nhiều temperature
                "compression_ratio_threshold": 2.4,  # Ngưỡng để phát hiện repetition (hallucination)
                "logprob_threshold": -1.0,  # Ngưỡng log probability (reject low-confidence)
                "no_speech_threshold": 0.6,  # Ngưỡng để phát hiện không có speech
                # QUAN TRỌNG: Tắt condition_on_previous_text để tránh hallucination lan truyền
                "condition_on_previous_text": False,  # Tắt để tránh hallucination lan truyền
                "word_timestamps": True,  # Lấy word-level timestamps
            }
            
            if language:
                transcribe_options["language"] = language
                # Initial prompt theo best practices: dùng STYLE/EXAMPLE, không phải INSTRUCTION
                # Prompt phải là ví dụ về cách transcribe, không phải hướng dẫn
                # Giới hạn 224 tokens - chỉ lấy 224 tokens cuối cùng nếu dài hơn
                if language == 'vi':
                    # Ví dụ về style của lyrics tiếng Việt (không phải instruction)
                    transcribe_options["initial_prompt"] = (
                        "Đã thương nhau nhiều đến thế. Đã trao nhau nhiều ước thề. "
                        "Sao giờ bên cạnh anh. Một mình cô bước qua bao ngày lê thê. "
                        "Đã coi nhau là tất cả. Yêu em yêu như thế mà."
                    )
                elif language == 'en':
                    transcribe_options["initial_prompt"] = (
                        "I was lost in the darkness. You found me and brought me home. "
                        "Now I'm standing here with you. And I know I'm not alone."
                    )
                else:
                    # Prompt chung cho các ngôn ngữ khác
                    transcribe_options["initial_prompt"] = "Song lyrics. Music vocals."
            
            try:
                result = model.transcribe(transcribe_path, **transcribe_options)
            except Exception as e:
                print(f"⚠️ Lỗi với temperature={temperature}: {e}")
                continue
            
            # Lấy text và word timings
            text = result["text"].strip()
            segments = result.get("segments", [])
            
            # Tạo lyrics timing từ segments
            lyrics_timing = []
            for segment in segments:
                if segment.get("text") and segment["text"].strip():
                    # Làm sạch text
                    clean_text = segment["text"].strip()
                    # Loại bỏ các ký tự không cần thiết
                    clean_text = clean_text.replace("  ", " ").strip()
                    
                    if clean_text:
                        lyrics_timing.append({
                            'line': clean_text,
                            'start': round(segment["start"], 2),
                            'end': round(segment["end"], 2)
                        })
            
            detected_language = result.get("language", "unknown")
            print(f"  Language: {detected_language}, Segments: {len(lyrics_timing)}, Length: {len(text)}")
            
            # Kiểm tra hallucination
            if is_hallucination(text):
                print(f"  ❌ Bị hallucination, bỏ qua temperature={temperature}")
                continue
            
            # Reject nếu quá ít segments và text quá ngắn
            if len(lyrics_timing) < 2 and len(text) < 100:
                print(f"  ❌ Quá ít segments ({len(lyrics_timing)}) và text quá ngắn ({len(text)} ký tự)")
                continue
            
            # Reject nếu chỉ có 1 segment với text ngắn
            if len(lyrics_timing) == 1 and len(text) < 50:
                print(f"  ❌ Chỉ có 1 segment với text quá ngắn ({len(text)} ký tự)")
                continue
            
            # Tính điểm: nhiều segments + text dài hơn = tốt hơn
            score = len(lyrics_timing) * 10 + len(text)
            print(f"  Score: {score}")
            
            if score > best_score:
                best_score = score
                best_result = {
                    'text': text,
                    'timing': lyrics_timing,
                    'language': detected_language
                }
                print(f"  ✓ Đây là kết quả tốt nhất hiện tại (temperature={temperature})")
                
                # Nếu có nhiều segments và không hallucinate, dừng luôn
                if len(lyrics_timing) >= 3 and len(text) >= 100:
                    print(f"  ✓ Kết quả đủ tốt, dừng thử các temperature khác.")
                    break
        
        # Nếu có kết quả tốt
        if best_result and best_score > 0:
            print(f"\n✓ Kết quả cuối cùng: {len(best_result['timing'])} segments, {len(best_result['text'])} chars")
            # KHÔNG xóa file vocals - đã được lưu trong media/vocals/ để user có thể xem/nghe
            if vocals_path != audio_path:
                print(f"✓ File vocals đã được lưu tại: {vocals_path}")
            return best_result
        
        # Nếu tất cả đều thất bại
        print("\n❌ Tất cả các temperature đều thất bại hoặc hallucinate")
        raise Exception("Không thể transcribe lyrics - tất cả kết quả đều bị hallucination hoặc quá ngắn")
    except ImportError:
        print("OpenAI Whisper chưa được cài đặt, thử faster-whisper...")
        pass
    except Exception as e:
        print(f"Lỗi với OpenAI Whisper: {e}, thử faster-whisper...")
        import traceback
        traceback.print_exc()
        pass
    
    # Fallback về faster-whisper nếu OpenAI Whisper không có hoặc lỗi
    try:
        from faster_whisper import WhisperModel
        print("Using faster-whisper (fallback)...")
        result = extract_with_faster_whisper(transcribe_path, language, is_vocals=is_vocals)
        
        # KHÔNG xóa file vocals - đã được lưu trong media/vocals/ để user có thể xem/nghe
        if is_vocals:
            print(f"✓ File vocals đã được lưu tại: {vocals_path}")
            print(f"  (Bạn có thể nghe lại file vocals này để kiểm tra chất lượng)")
        
        return result
    except ImportError:
        raise Exception("Cả OpenAI Whisper và faster-whisper đều chưa được cài đặt. Chạy: pip install openai-whisper hoặc pip install faster-whisper")
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise Exception(f"Lỗi extract lyrics: {str(e)}")

def is_hallucination(text):
    """
    Phát hiện hallucination - text giả mà Whisper tự bịa ra
    """
    if not text:
        return True
    
    text_lower = text.lower()
    
    # Các pattern hallucination phổ biến từ TikTok/YouTube
    # Whisper thường hallucinate các watermark này khi không nghe rõ audio
    hallucination_patterns = [
        # Subscribe patterns
        'subscribe', 'subcribe', 'đăng ký', 'theo dõi kênh', 'theo dõi',
        'like và share', 'like and share', 'nhấn like', 'nhấn nút like',
        # La La School và các watermark tương tự
        'lalaschool', 'la la school', 'la la', 'lala school',
        'bỏ lỡ', 'để không bỏ lỡ', 'không bỏ lỡ',
        'những video hấp dẫn', 'video hấp dẫn',
        # Thank you patterns
        'thank you for watching', 'cảm ơn đã xem', 'thanks for watching',
        'please subscribe', 'hãy đăng ký', 'hãy subscribe',
        # Social media patterns
        'comment bên dưới', 'bình luận', 'comment below',
        'link in bio', 'link trong bio', 'link ở bio',
        'follow me', 'follow tôi', 'theo dõi tôi',
        'share video', 'chia sẻ video', 'share this video',
        'nhớ like', 'nhớ subscribe', 'nhớ đăng ký', 'remember to',
        'kênh youtube', 'kênh tiktok', 'youtube channel', 'tiktok channel',
        # Greeting patterns (thường không có trong lyrics)
        'xin chào các bạn', 'hello everyone', 'hi everyone',
        'chào mừng', 'welcome to',
        # Music metadata (không phải lyrics)
        'music', 'nhạc không lời', 'instrumental',
        '...', '♪', '♫', '🎵', '🎶',
    ]
    
    for pattern in hallucination_patterns:
        if pattern in text_lower:
            print(f"⚠️ Phát hiện hallucination pattern: '{pattern}'")
            return True
    
    # Kiểm tra độ dài text - nếu quá ngắn có thể là hallucination
    # Một bài hát thường có ít nhất 2-3 ký tự/giây
    # Nếu text < 30 ký tự → có thể là hallucination hoặc không có lyrics
    if len(text.strip()) < 30:
        print(f"⚠️ Text quá ngắn ({len(text)} ký tự) - có thể là hallucination")
        return True
    
    # Kiểm tra nếu text chỉ có 1 câu và quá ngắn
    sentences = text.split('.')
    if len(sentences) == 1 and len(text.strip()) < 50:
        # Có thể là hallucination nếu chỉ có 1 câu ngắn
        # Nhưng không chắc chắn, chỉ cảnh báo
        pass
    
    return False


def extract_with_faster_whisper(audio_path, language=None, is_vocals=False):
    """
    Sử dụng faster-whisper để transcribe audio
    is_vocals: True nếu đây là file vocals đã tách (không còn nhạc nền), False nếu là audio gốc
    """
    from faster_whisper import WhisperModel
    
    print("Loading faster-whisper model...")
    
    # Nếu đã là vocals rồi (không còn nhạc nền), dùng config đơn giản và chính xác
    # Nếu là audio gốc (có nhạc nền), thử nhiều config khác nhau
    if is_vocals:
        print("✓ File đã là vocals (không còn nhạc nền) - dùng model lớn nhất để chính xác nhất")
        configs = [
            # Config 1: Model large-v3 - CHÍNH XÁC NHẤT (ưu tiên cho vocals)
            # QUAN TRỌNG: Tắt condition_on_previous_text để tránh hallucination lan truyền
            {
                "model": "large-v3",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,  # Detect repetition/hallucination
                    "log_prob_threshold": -1.0,  # Reject low-confidence predictions
                    "no_speech_threshold": 0.6,  # Bình thường vì không có nhạc nền
                    "condition_on_previous_text": False,  # Tắt để tránh hallucination lan truyền
                    "word_timestamps": True,
                    "vad_filter": False,  # Không cần VAD vì đã là vocals rồi
                }
            },
            # Config 2: Fallback large-v2 nếu large-v3 không load được
            {
                "model": "large-v2",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.6,
                    "condition_on_previous_text": False,  # Tắt để tránh hallucination
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
            # Config 3: Fallback medium nếu large không load được
            {
                "model": "medium",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.6,
                    "condition_on_previous_text": False,  # Tắt để tránh hallucination
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
            # Config 4: Fallback small nếu medium không load được
            {
                "model": "small",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.6,
                    "condition_on_previous_text": False,  # Tắt để tránh hallucination
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
        ]
    else:
        print("⚠️ File là audio gốc (có nhạc nền) - sẽ thử nhiều config")
        # Thử nhiều cấu hình khác nhau cho audio có nhạc nền
        configs = [
            # Config 1: Model medium với settings aggressive
            {
                "model": "medium",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.5,
                    "condition_on_previous_text": False,  # Tắt để tránh hallucination lan truyền
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
            # Config 2: Model medium với temperature cao hơn
            {
                "model": "medium",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": [0.0, 0.2, 0.4, 0.6],  # Thử nhiều temperature
                    "compression_ratio_threshold": 2.8,
                    "log_prob_threshold": -0.5,  # Strict hơn để giảm hallucination
                    "no_speech_threshold": 0.4,
                    "condition_on_previous_text": False,
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
            # Config 3: Model small (đôi khi ít hallucinate hơn large)
            {
                "model": "small",
                "options": {
                    "beam_size": 5,
                    "best_of": 5,
                    "temperature": 0.0,
                    "compression_ratio_threshold": 2.4,
                    "log_prob_threshold": -1.0,
                    "no_speech_threshold": 0.6,
                    "condition_on_previous_text": False,
                    "word_timestamps": True,
                    "vad_filter": False,
                }
            },
        ]
    
    best_result = None
    best_score = 0
    
    for i, config in enumerate(configs):
        print(f"\n{'='*50}")
        print(f"Thử config {i+1}/{len(configs)}: model={config['model']}")
        print(f"{'='*50}")
        
        try:
            model = WhisperModel(config["model"], device="cpu", compute_type="float32")
            print(f"Đã load model '{config['model']}' thành công")
        except Exception as e:
            print(f"Không thể load model '{config['model']}': {e}")
            continue
        
        options = config["options"].copy()
        
        # Thêm prompt dựa trên ngôn ngữ (theo best practices: dùng STYLE/EXAMPLE, không phải INSTRUCTION)
        # Tham khảo: https://cookbook.openai.com/examples/whisper_prompting_guide
        if language == 'vi':
            options["language"] = "vi"
            # Ví dụ về style của lyrics tiếng Việt (không phải instruction)
            options["initial_prompt"] = (
                "Đã thương nhau nhiều đến thế. Đã trao nhau nhiều ước thề. "
                "Sao giờ bên cạnh anh. Một mình cô bước qua bao ngày lê thê. "
                "Đã coi nhau là tất cả. Yêu em yêu như thế mà."
            )
        elif language == 'en':
            options["language"] = language
            options["initial_prompt"] = (
                "I was lost in the darkness. You found me and brought me home. "
                "Now I'm standing here with you. And I know I'm not alone."
            )
        elif language:
            options["language"] = language
            options["initial_prompt"] = "Song lyrics. Music vocals."
        
        print(f"Transcribing with options: {options}")
        
        try:
            segments, info = model.transcribe(audio_path, **options)
            segments_list = list(segments)
            
            print(f"Raw segments: {len(segments_list)}")
            
            # Tạo lyrics
            lyrics_timing = []
            full_text_parts = []
            
            for segment in segments_list:
                if segment.text and segment.text.strip():
                    clean_text = segment.text.strip().replace("  ", " ")
                    clean_text = clean_text.replace("♪", "").replace("♫", "").strip()
                    
                    if clean_text and len(clean_text) > 1:
                        lyrics_timing.append({
                            'line': clean_text,
                            'start': round(segment.start, 2),
                            'end': round(segment.end, 2)
                        })
                        full_text_parts.append(clean_text)
                        print(f"  [{segment.start:.1f}s - {segment.end:.1f}s]: {clean_text[:60]}")
            
            full_text = " ".join(full_text_parts)
            detected_language = info.language if hasattr(info, 'language') else "unknown"
            
            print(f"Language: {detected_language}, Segments: {len(lyrics_timing)}, Length: {len(full_text)}")
            
            # Kiểm tra hallucination và reject ngay nếu:
            # 1. Có pattern hallucination
            # 2. Quá ít segments (< 2) và text quá ngắn (< 100 ký tự)
            # 3. Chỉ có 1 segment với text ngắn (< 50 ký tự) = rất có thể là hallucination
            if is_hallucination(full_text):
                print("❌ Kết quả bị hallucination, thử config khác...")
                continue
            
            # Reject nếu quá ít segments và text quá ngắn
            if len(lyrics_timing) < 2 and len(full_text) < 100:
                print(f"❌ Quá ít segments ({len(lyrics_timing)}) và text quá ngắn ({len(full_text)} ký tự)")
                print("   Có thể là hallucination hoặc audio không có lyrics rõ ràng")
                print("   Thử config khác...")
                continue
            
            # Reject nếu chỉ có 1 segment với text ngắn
            if len(lyrics_timing) == 1 and len(full_text) < 50:
                print(f"❌ Chỉ có 1 segment với text quá ngắn ({len(full_text)} ký tự)")
                print("   Rất có thể là hallucination")
                print("   Thử config khác...")
                continue
            
            # Tính điểm: nhiều segments + text dài hơn = tốt hơn
            score = len(lyrics_timing) * 10 + len(full_text)
            print(f"Score: {score}")
            
            if score > best_score:
                best_score = score
                best_result = {
                    'text': full_text,
                    'timing': lyrics_timing,
                    'language': detected_language
                }
                print(f"✓ Đây là kết quả tốt nhất hiện tại!")
                
                # Nếu có nhiều segments và không hallucinate, dừng luôn
                if len(lyrics_timing) >= 3 and len(full_text) >= 50:
                    print("✓ Kết quả đủ tốt, dừng thử các config khác.")
                    break
                    
        except Exception as e:
            print(f"Lỗi với config {i+1}: {e}")
            continue
    
    # Nếu có kết quả tốt
    if best_result and best_score > 0:
        print(f"\n✓ Kết quả cuối cùng: {len(best_result['timing'])} segments, {len(best_result['text'])} chars")
        return best_result
    
    # Nếu tất cả đều thất bại hoặc hallucinate
    print("\n" + "="*50)
    print("⚠️ KHÔNG THỂ TRÍCH XUẤT LYRICS TỰ ĐỘNG")
    if is_vocals:
        print("Đã tách vocals thành công nhưng Whisper không thể transcribe.")
        print("Có thể do:")
        print("  - Giọng hát bị effects/auto-tune quá nặng")
        print("  - Chất lượng audio quá thấp")
        print("  - Là nhạc instrumental (không có lời)")
        print("  - Whisper đang hallucinate (tạo ra text sai)")
        print("\n💡 Gợi ý:")
        print("  - Kiểm tra file vocals tại: " + audio_path)
        print("  - Nghe thử xem có giọng hát rõ không")
        print("  - Nếu có giọng hát rõ nhưng vẫn không transcribe được, vui lòng nhập lyrics thủ công")
    else:
        print("Audio gốc có nhạc nền quá lớn che lấp giọng hát.")
        print("Có thể do:")
        print("  - Nhạc nền quá lớn so với giọng hát")
        print("  - Giọng hát bị effects/auto-tune")
        print("  - Là nhạc instrumental (không có lời)")
        print("\n💡 Gợi ý:")
        print("  - Thử upload file audio chất lượng tốt hơn")
        print("  - Hoặc nhập lyrics thủ công trong phần chỉnh sửa")
    print("="*50)
    
    return {
        'text': '',
        'timing': [],
        'language': 'unknown',
        'error': 'Không thể trích xuất lyrics tự động. Vui lòng nhập thủ công.'
    }


def analyze_audio(audio_path):
    """
    Phân tích file audio để lấy thông tin nhạc lý
    """
    try:
        print(f"Analyzing audio: {audio_path}")
        
        # Load audio file với sample rate chuẩn
        y, sr = librosa.load(audio_path, sr=22050, mono=True)
        duration = librosa.get_duration(y=y, sr=sr)
        print(f"Duration: {duration:.2f} seconds")
        
        # Tách harmonic và percussive
        y_harmonic, y_percussive = librosa.effects.hpss(y)
        
        # === PHÂN TÍCH TEMPO ===
        tempo = detect_tempo(y, y_percussive, sr)
        print(f"Detected tempo: {tempo} BPM")
        
        # === PHÁT HIỆN BEATS ===
        beats_list = detect_beats(y_percussive, sr, tempo)
        print(f"Detected {len(beats_list)} beats")
        
        # === PHÂN TÍCH KEY ===
        key = detect_key(y_harmonic, sr)
        print(f"Detected key: {key}")
        
        # === PHÁT HIỆN TIME SIGNATURE ===
        time_signature = detect_time_signature_improved(y, sr, beats_list)
        print(f"Detected time signature: {time_signature}")
        
        # === PHÂN TÍCH HỢP ÂM ===
        chords = detect_chords_improved(y_harmonic, sr, duration)
        print(f"Detected {len(chords)} chord changes")
        
        return {
            'tempo': float(tempo),
            'key': key,
            'time_signature': time_signature,
            'duration': duration,
            'chords': chords,
            'beats': beats_list
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise Exception(f"Lỗi phân tích audio: {str(e)}")

def detect_tempo(y, y_percussive, sr):
    """Phát hiện tempo với nhiều phương pháp"""
    tempos = []
    
    try:
        tempo1, _ = librosa.beat.beat_track(y=y_percussive, sr=sr)
        if isinstance(tempo1, np.ndarray):
            tempo1 = tempo1[0] if len(tempo1) > 0 else tempo1
        tempos.append(float(tempo1))
    except:
        pass
    
    try:
        tempo2, _ = librosa.beat.beat_track(y=y, sr=sr)
        if isinstance(tempo2, np.ndarray):
            tempo2 = tempo2[0] if len(tempo2) > 0 else tempo2
        tempos.append(float(tempo2))
    except:
        pass
    
    try:
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        tempo3 = librosa.feature.tempo(onset_envelope=onset_env, sr=sr)
        if isinstance(tempo3, np.ndarray):
            tempo3 = tempo3[0] if len(tempo3) > 0 else tempo3
        tempos.append(float(tempo3))
    except:
        pass
    
    if tempos:
        valid_tempos = [t for t in tempos if 40 <= t <= 220]
        if valid_tempos:
            tempo = np.median(valid_tempos)
        else:
            tempo = np.median(tempos)
        return int(round(tempo))
    
    return 120

def detect_beats(y_percussive, sr, tempo):
    """Phát hiện vị trí các beats"""
    try:
        _, beat_frames = librosa.beat.beat_track(
            y=y_percussive, 
            sr=sr, 
            bpm=tempo,
            trim=False
        )
        beat_times = librosa.frames_to_time(beat_frames, sr=sr)
        return [float(bt) for bt in beat_times]
    except:
        _, beat_frames = librosa.beat.beat_track(y=y_percussive, sr=sr)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr)
        return [float(bt) for bt in beat_times]

def detect_key(y_harmonic, sr):
    """Phát hiện key (giọng) từ harmonic component"""
    major_keys = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    minor_keys = ['Am', 'A#m', 'Bm', 'Cm', 'C#m', 'Dm', 'D#m', 'Em', 'Fm', 'F#m', 'Gm', 'G#m']
    
    major_profile = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    minor_profile = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    
    major_profile = major_profile / np.linalg.norm(major_profile)
    minor_profile = minor_profile / np.linalg.norm(minor_profile)
    
    chroma = librosa.feature.chroma_cqt(y=y_harmonic, sr=sr)
    chroma_mean = np.mean(chroma, axis=1)
    chroma_norm = chroma_mean / (np.linalg.norm(chroma_mean) + 1e-6)
    
    major_corrs = []
    minor_corrs = []
    
    for i in range(12):
        rotated = np.roll(chroma_norm, -i)
        major_corr = np.dot(rotated, major_profile)
        minor_corr = np.dot(rotated, minor_profile)
        major_corrs.append(major_corr)
        minor_corrs.append(minor_corr)
    
    max_major_idx = np.argmax(major_corrs)
    max_minor_idx = np.argmax(minor_corrs)
    
    if major_corrs[max_major_idx] > minor_corrs[max_minor_idx]:
        return major_keys[max_major_idx]
    else:
        return minor_keys[max_minor_idx]

def detect_time_signature_improved(y, sr, beats):
    """Phát hiện time signature"""
    if len(beats) < 8:
        return "4/4"
    
    try:
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        beat_intervals = np.diff(beats)
        if len(beat_intervals) == 0:
            return "4/4"
        
        beat_frames = librosa.time_to_frames(beats, sr=sr)
        beat_strengths = []
        for bf in beat_frames:
            if bf < len(onset_env):
                beat_strengths.append(onset_env[bf])
            else:
                beat_strengths.append(0)
        
        if len(beat_strengths) < 12:
            return "4/4"
        
        pattern_3 = [1, 0.5, 0.5] * (len(beat_strengths) // 3 + 1)
        pattern_4 = [1, 0.5, 0.5, 0.5] * (len(beat_strengths) // 4 + 1)
        
        pattern_3 = pattern_3[:len(beat_strengths)]
        pattern_4 = pattern_4[:len(beat_strengths)]
        
        corr_3 = np.corrcoef(beat_strengths, pattern_3)[0, 1]
        corr_4 = np.corrcoef(beat_strengths, pattern_4)[0, 1]
        
        if np.isnan(corr_3):
            corr_3 = 0
        if np.isnan(corr_4):
            corr_4 = 0
        
        if corr_3 > corr_4 + 0.1:
            return "3/4"
        else:
            return "4/4"
            
    except Exception as e:
        print(f"Error detecting time signature: {e}")
        return "4/4"

def detect_chords_improved(y_harmonic, sr, duration):
    """Phát hiện hợp âm với độ chính xác cao hơn"""
    chords = []
    
    try:
        chroma = librosa.feature.chroma_cqt(y=y_harmonic, sr=sr, hop_length=2048)
        
        chord_templates = {
            'C': [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0],
            'C#': [0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0],
            'D': [0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0],
            'D#': [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0],
            'E': [0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1],
            'F': [1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0],
            'F#': [0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0],
            'G': [0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1],
            'G#': [1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0],
            'A': [0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0],
            'A#': [0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0],
            'B': [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1],
            'Am': [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0],
            'A#m': [0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0],
            'Bm': [0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0],
            'Cm': [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0],
            'C#m': [0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1],
            'Dm': [1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0],
            'D#m': [0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0],
            'Em': [0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1],
            'Fm': [0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0],
            'F#m': [1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0],
            'Gm': [0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0],
            'G#m': [0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1],
        }
        
        for name in chord_templates:
            t = np.array(chord_templates[name], dtype=float)
            chord_templates[name] = t / (np.linalg.norm(t) + 1e-6)
        
        segment_duration = 0.5
        hop_length = 2048
        frame_duration = hop_length / sr
        frames_per_segment = int(segment_duration / frame_duration)
        
        prev_chord = None
        prev_chord_time = -1
        
        for i in range(0, chroma.shape[1], frames_per_segment):
            end_frame = min(i + frames_per_segment, chroma.shape[1])
            segment_chroma = np.mean(chroma[:, i:end_frame], axis=1)
            segment_chroma_norm = segment_chroma / (np.linalg.norm(segment_chroma) + 1e-6)
            
            best_chord = None
            best_score = 0
            
            for chord_name, template in chord_templates.items():
                score = np.dot(segment_chroma_norm, template)
                if score > best_score:
                    best_score = score
                    best_chord = chord_name
            
            segment_time = i * frame_duration
            
            if best_chord and best_score > 0.6:
                if best_chord != prev_chord or (segment_time - prev_chord_time) > 2.0:
                    chords.append({
                        'time': round(segment_time, 2),
                        'chord': best_chord
                    })
                    prev_chord = best_chord
                    prev_chord_time = segment_time
        
    except Exception as e:
        print(f"Error detecting chords: {e}")
        import traceback
        traceback.print_exc()
    
    return chords

def sync_lyrics_with_audio_advanced(lyrics_text, audio_path, duration, beats=None):
    """
    Đồng bộ lyrics với audio bằng cách phân tích voice activity và energy
    Cách này chính xác hơn vì dựa trên audio thực tế
    """
    try:
        # Load audio để phân tích
        y, sr = librosa.load(audio_path, sr=22050, mono=True)
        
        # Tính onset strength (độ mạnh của điểm bắt đầu âm thanh)
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        
        # Tìm các onset frames (điểm bắt đầu của các đoạn vocals)
        onset_frames = librosa.onset.onset_detect(
            onset_envelope=onset_env,
            sr=sr,
            backtrack=True,  # Tìm điểm bắt đầu thực sự
            units='time'
        )
        
        # Tính RMS energy để xác định phần có vocals
        frame_length = 2048
        hop_length = 512
        rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
        rms_times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop_length)
        
        # Tìm threshold cho vocals (phần có energy cao)
        rms_threshold = np.percentile(rms, 20)  # Bottom 20% là silence
        
        # Parse lyrics thành các dòng
        lines = [line.strip() for line in lyrics_text.split('\n') if line.strip()]
        
        if not lines:
            return []
        
        # Phân bổ onset times cho các dòng lyrics
        # Mỗi dòng sẽ được gán với một onset time
        timing = []
        
        # Nếu có beats, ưu tiên dùng beats để sync
        if beats and len(beats) > 0:
            # Tính số beats trung bình cho mỗi dòng
            beats_per_line = len(beats) / len(lines) if len(lines) > 0 else 1
            
            for i, line in enumerate(lines):
                # Tìm beat tương ứng với dòng này
                beat_index = int(i * beats_per_line)
                if beat_index >= len(beats):
                    beat_index = len(beats) - 1
                
                start_time = beats[beat_index]
                
                # Tìm beat tiếp theo cho end time
                if i < len(lines) - 1:
                    next_beat_index = int((i + 1) * beats_per_line)
                    if next_beat_index >= len(beats):
                        next_beat_index = len(beats) - 1
                    end_time = beats[next_beat_index]
                else:
                    end_time = duration
                
                timing.append({
                    'line': line,
                    'start': round(start_time, 2),
                    'end': round(end_time, 2)
                })
        else:
            # Không có beats, dùng onset detection
            if len(onset_frames) >= len(lines):
                # Có đủ onsets cho mỗi dòng
                onset_per_line = len(onset_frames) / len(lines)
                
                for i, line in enumerate(lines):
                    onset_index = int(i * onset_per_line)
                    if onset_index >= len(onset_frames):
                        onset_index = len(onset_frames) - 1
                    
                    start_time = onset_frames[onset_index]
                    
                    if i < len(lines) - 1:
                        next_onset_index = int((i + 1) * onset_per_line)
                        if next_onset_index >= len(onset_frames):
                            next_onset_index = len(onset_frames) - 1
                        end_time = onset_frames[next_onset_index]
                    else:
                        end_time = duration
                    
                    timing.append({
                        'line': line,
                        'start': round(start_time, 2),
                        'end': round(end_time, 2)
                    })
            else:
                # Không đủ onsets, phân bổ đều dựa trên duration
                time_per_line = duration / len(lines)
                for i, line in enumerate(lines):
                    start_time = i * time_per_line
                    end_time = (i + 1) * time_per_line if i < len(lines) - 1 else duration
                    timing.append({
                        'line': line,
                        'start': round(start_time, 2),
                        'end': round(end_time, 2)
                    })
        
        # Điều chỉnh timing dựa trên RMS energy để sync chính xác hơn
        for i, item in enumerate(timing):
            start = item['start']
            end = item['end']
            
            # Tìm phần có energy cao nhất trong khoảng thời gian này
            mask = (rms_times >= start) & (rms_times <= end)
            if np.any(mask):
                segment_rms = rms[mask]
                segment_times = rms_times[mask]
                
                # Tìm điểm có energy cao nhất làm start time chính xác hơn
                max_rms_idx = np.argmax(segment_rms)
                if segment_rms[max_rms_idx] > rms_threshold:
                    # Điều chỉnh start time về điểm có energy cao
                    adjusted_start = segment_times[max_rms_idx]
                    if adjusted_start > start and adjusted_start < end:
                        item['start'] = round(adjusted_start, 2)
        
        print(f"✓ Đã sync {len(timing)} dòng lyrics với audio analysis")
        return timing
        
    except Exception as e:
        print(f"⚠️ Lỗi trong sync_lyrics_with_audio_advanced: {e}")
        # Fallback về phương pháp cũ
        return None


def sync_lyrics_with_audio(lyrics_text, beats, duration, whisper_timing=None, audio_path=None):
    """
    Đồng bộ lời bài hát với thời gian audio
    Nếu có whisper_timing, sẽ gộp các segments nhỏ thành câu hợp lý
    Nếu không có whisper_timing, sẽ đồng bộ với beats và tính thời gian theo độ dài text
    """
    if whisper_timing and len(whisper_timing) > 0:
        # Kiểm tra xem có timestamps hợp lệ không (không phải tất cả đều 0.0)
        has_valid_timestamps = any(
            item.get('start', 0) > 0 or item.get('end', 0) > 0 
            for item in whisper_timing
        )
        
        if has_valid_timestamps:
            # Whisper timing có thể có nhiều segments nhỏ, cần gộp thành câu
            return merge_whisper_segments_to_lines(whisper_timing, duration)
        else:
            # Không có timestamps hợp lệ, bỏ qua whisper_timing và tính từ text
            print(f"⚠️ Whisper timing không có timestamps hợp lệ, tính từ text thay vì")
    
    # Thử dùng advanced sync nếu có audio_path
    if audio_path and os.path.exists(audio_path):
        try:
            advanced_timing = sync_lyrics_with_audio_advanced(lyrics_text, audio_path, duration, beats)
            if advanced_timing and len(advanced_timing) > 0:
                print("✓ Đã dùng advanced audio analysis để sync lyrics")
                return advanced_timing
        except Exception as e:
            print(f"⚠️ Advanced sync thất bại, dùng phương pháp cơ bản: {e}")
    
    # Nếu không có whisper timing, đồng bộ với beats và tính thời gian theo độ dài text
    lines = [line.strip() for line in lyrics_text.split('\n') if line.strip()]
    
    print(f"DEBUG sync_lyrics_with_audio: Có {len(lines)} dòng lyrics từ text")
    if lines:
        print(f"  Dòng đầu: {lines[0][:50]}...")
        print(f"  Dòng cuối: {lines[-1][:50]}...")
    
    if not lines:
        return []
    
    # Tính tổng độ dài text (số ký tự) để phân bổ thời gian
    total_chars = sum(len(line) for line in lines)
    
    if total_chars == 0:
        # Fallback: chia đều nếu không có text
        time_per_line = duration / len(lines) if len(lines) > 0 else duration
        timing = []
        for i, line in enumerate(lines):
            start_time = i * time_per_line
            end_time = (i + 1) * time_per_line if i < len(lines) - 1 else duration
            timing.append({
                'line': line,
                'start': round(start_time, 2),
                'end': round(end_time, 2)
            })
        return timing
    
    # Phân bổ thời gian dựa trên độ dài text của mỗi dòng
    timing = []
    current_time = 0.0
    
    # Nếu có beats, cố gắng đồng bộ với beats
    # Tính số beats trung bình cho mỗi dòng
    if beats and len(beats) > 0:
        beats_per_line = len(beats) / len(lines) if len(lines) > 0 else 1
        beat_index = 0
        
        for i, line in enumerate(lines):
            # Tính thời gian dựa trên độ dài text (tỷ lệ)
            line_chars = len(line)
            line_duration = (line_chars / total_chars) * duration
            
            # Cố gắng căn chỉnh với beat gần nhất
            if beat_index < len(beats):
                # Tìm beat gần nhất với thời gian hiện tại
                while beat_index < len(beats) - 1 and beats[beat_index] < current_time:
                    beat_index += 1
                
                # Căn chỉnh start time với beat gần nhất (nhưng không quá xa)
                if abs(beats[beat_index] - current_time) < 1.0:
                    start_time = beats[beat_index]
                else:
                    start_time = current_time
            else:
                start_time = current_time
            
            end_time = start_time + line_duration
            
            # Đảm bảo không vượt quá duration
            if end_time > duration:
                end_time = duration
            
            timing.append({
                'line': line,
                'start': round(start_time, 2),
                'end': round(end_time, 2)
            })
            
            current_time = end_time
            
            # Di chuyển beat_index để chuẩn bị cho dòng tiếp theo
            if beats and beat_index < len(beats):
                # Tìm beat tiếp theo sau end_time
                while beat_index < len(beats) - 1 and beats[beat_index] <= end_time:
                    beat_index += 1
    else:
        # Không có beats, phân bổ theo độ dài text
        for i, line in enumerate(lines):
            line_chars = len(line)
            line_duration = (line_chars / total_chars) * duration
            
            start_time = current_time
            end_time = start_time + line_duration
            
            # Đảm bảo không vượt quá duration
            if i == len(lines) - 1:
                end_time = duration
            
            timing.append({
                'line': line,
                'start': round(start_time, 2),
                'end': round(end_time, 2)
            })
            
            current_time = end_time
    
    # Đảm bảo câu cuối cùng kết thúc đúng duration
    if timing:
        timing[-1]['end'] = round(duration, 2)
    
    print(f"Đã đồng bộ {len(lines)} dòng lyrics với audio (duration: {duration}s)")
    
    return timing


def merge_whisper_segments_to_lines(whisper_timing, duration):
    """
    Gộp các segments nhỏ từ Whisper thành các câu hợp lý
    Một câu thường kết thúc bằng: dấu chấm, dấu phẩy, dấu chấm hỏi, dấu chấm than, hoặc xuống dòng
    """
    if not whisper_timing or len(whisper_timing) == 0:
        return []
    
    print(f"DEBUG merge_whisper_segments_to_lines: Nhận {len(whisper_timing)} segments")
    
    # Sắp xếp theo thời gian để đảm bảo thứ tự
    sorted_segments = sorted(whisper_timing, key=lambda x: x.get('start', 0))
    
    # Debug: In ra vài segments đầu
    for i, seg in enumerate(sorted_segments[:3]):
        print(f"  Segment {i}: start={seg.get('start')}, end={seg.get('end')}, text={seg.get('line', '')[:50]}")
    
    merged_lines = []
    current_line_parts = []
    current_start = None
    current_end = None
    
    # Các ký tự kết thúc câu
    sentence_endings = ['.', '!', '?', '。', '！', '？']
    # Các ký tự có thể kết thúc câu (nhưng không chắc chắn)
    possible_endings = [',', '，', ';', '；', '\n']
    
    for segment in sorted_segments:
        text = segment.get('line', '').strip()
        start = segment.get('start', 0)
        end = segment.get('end', start + 1)
        
        if not text:
            continue
        
        # Khởi tạo dòng đầu tiên
        if current_start is None:
            current_start = start
            current_end = end
            current_line_parts = [text]
            continue
        
        # Kiểm tra xem segment trước có kết thúc câu không
        prev_text = current_line_parts[-1] if current_line_parts else ""
        should_start_new_line = False
        
        # Nếu segment trước kết thúc bằng dấu câu kết thúc câu → tạo câu mới
        if any(prev_text.rstrip().endswith(ending) for ending in sentence_endings):
            should_start_new_line = True
        # Nếu khoảng cách thời gian quá lớn (>2 giây) → có thể là câu mới
        elif start - current_end > 2.0:
            should_start_new_line = True
        # Nếu text hiện tại bắt đầu bằng chữ hoa và segment trước kết thúc bằng dấu câu → câu mới
        elif (text and text[0].isupper() and 
              any(prev_text.rstrip().endswith(ending) for ending in possible_endings)):
            should_start_new_line = True
        
        if should_start_new_line:
            # Lưu câu hiện tại
            merged_text = ' '.join(current_line_parts).strip()
            if merged_text:
                merged_lines.append({
                    'line': merged_text,
                    'start': round(current_start, 2),
                    'end': round(current_end, 2)
                })
            
            # Bắt đầu câu mới
            current_start = start
            current_end = end
            current_line_parts = [text]
        else:
            # Gộp vào câu hiện tại
            current_line_parts.append(text)
            current_end = end  # Cập nhật thời gian kết thúc
    
    # Lưu câu cuối cùng
    if current_line_parts:
        merged_text = ' '.join(current_line_parts).strip()
        if merged_text:
            merged_lines.append({
                'line': merged_text,
                'start': round(current_start, 2),
                'end': round(current_end, 2)
            })
    
    # Đảm bảo không có khoảng trống thời gian
    # Nếu có khoảng trống, điều chỉnh thời gian kết thúc của câu trước
    for i in range(len(merged_lines) - 1):
        current_end = merged_lines[i]['end']
        next_start = merged_lines[i + 1]['start']
        
        # Nếu có khoảng trống > 0.5s, điều chỉnh
        if next_start - current_end > 0.5:
            # Kéo dài câu hiện tại đến giữa khoảng trống
            merged_lines[i]['end'] = round((current_end + next_start) / 2, 2)
    
    # Đảm bảo câu cuối cùng kết thúc đúng duration
    if merged_lines:
        merged_lines[-1]['end'] = round(duration, 2)
    
    # Sắp xếp lại theo thời gian để đảm bảo thứ tự đúng
    merged_lines.sort(key=lambda x: x.get('start', 0))
    
    # Loại bỏ các câu trùng lặp hoặc có thời gian không hợp lệ
    cleaned_lines = []
    prev_end = -1
    for line in merged_lines:
        start = line.get('start', 0)
        end = line.get('end', start + 1)
        
        # Bỏ qua nếu thời gian không hợp lệ
        if start < 0 or end <= start:
            continue
        
        # Bỏ qua nếu câu này bắt đầu trước khi câu trước kết thúc (trùng lặp)
        if start < prev_end:
            # Merge với câu trước
            if cleaned_lines:
                prev_line = cleaned_lines[-1]
                prev_line['line'] = prev_line['line'] + ' ' + line['line']
                prev_line['end'] = max(prev_line['end'], end)
                prev_end = prev_line['end']
            continue
        
        cleaned_lines.append(line)
        prev_end = end
    
    print(f"Đã gộp {len(sorted_segments)} segments thành {len(cleaned_lines)} câu (đã sắp xếp và làm sạch)")
    
    return cleaned_lines
