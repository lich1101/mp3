#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script test transcribe lyrics từ file vocals (đã tách sẵn)
Usage: python3 test_vocals.py <path_to_vocals_file> [language]

Script này sẽ test trực tiếp với file vocals đã có, không tách lại.
"""

import sys
import os

# Thêm thư mục dự án vào path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import Django settings
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mp3_chay_nhac.settings')
import django
django.setup()

from karaoke.utils import extract_with_faster_whisper, extract_with_gemini
import whisper
import os

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 test_vocals.py <path_to_vocals_file> [language]")
        print("\nVí dụ:")
        print("  python3 test_vocals.py media/vocals/vocals_song_20.mp3")
        print("  python3 test_vocals.py media/vocals/vocals_song_20.mp3 vi")
        sys.exit(1)
    
    vocals_path = sys.argv[1]
    language = sys.argv[2] if len(sys.argv) > 2 else None
    
    if not os.path.exists(vocals_path):
        print(f"❌ File không tồn tại: {vocals_path}")
        sys.exit(1)
    
    print("=" * 70)
    print("TEST TRANSCRIBE TỪ FILE VOCALS (ĐÃ TÁCH SẴN)")
    print("=" * 70)
    print(f"File: {vocals_path}")
    print(f"Language: {language or 'Tự động phát hiện'}")
    print("=" * 70)
    print()
    
    try:
        result = None
        
        # Thử Google Gemini trước (nếu có API key)
        gemini_api_key = os.environ.get('GEMINI_API_KEY')
        if gemini_api_key:
            print("🔹 Thử Google Gemini API trước...")
            print("-" * 70)
            try:
                result = extract_with_gemini(vocals_path, language=language)
                print("\n" + "=" * 70)
                print("KẾT QUẢ (Google Gemini):")
                print("=" * 70)
            except Exception as e:
                print(f"\n⚠️ Gemini thất bại: {e}")
                print("\n🔹 Chuyển sang thử OpenAI Whisper...")
                print("-" * 70)
        else:
            print("⚠️ Không có GEMINI_API_KEY, bỏ qua Gemini")
            print("(Để sử dụng Gemini, set GEMINI_API_KEY environment variable)")
            print("\n🔹 Thử OpenAI Whisper (chính thức)...")
            print("-" * 70)
        
        # Nếu Gemini chưa thành công, thử OpenAI Whisper
        if not result:
            try:
                # Load model
                model_names = ["large-v3", "large-v2", "large", "medium", "small"]
                model = None

                for model_name in model_names:
                    try:
                        print(f"Thử load model '{model_name}'...")
                        model = whisper.load_model(model_name)
                        print(f"✓ Đã load model '{model_name}' thành công")
                        break
                    except Exception as e:
                        print(f"  ⚠️ Không thể load '{model_name}': {e}")
                        continue

                if model is None:
                    raise Exception("Không thể load bất kỳ Whisper model nào")

                # Transcribe với nhiều temperature
                temperatures_to_try = [0.0, 0.2, 0.4]
                best_result = None
                best_score = 0

                for temp_idx, temperature in enumerate(temperatures_to_try):
                    print(f"\n--- Thử với temperature={temperature} ({temp_idx+1}/{len(temperatures_to_try)}) ---")

                    transcribe_options = {
                        "fp16": False,
                        "verbose": False,
                        "task": "transcribe",
                        "beam_size": 5,
                        "best_of": 5,
                        "temperature": temperature,
                        "compression_ratio_threshold": 2.4,
                        "logprob_threshold": -1.0,
                        "no_speech_threshold": 0.6,
                        "condition_on_previous_text": False,
                        "word_timestamps": True,
                    }

                    if language:
                        transcribe_options["language"] = language
                        if language == 'vi':
                            transcribe_options["initial_prompt"] = (
                                "Đã thương nhau nhiều đến thế. Đã trao nhau nhiều ước thề. "
                                "Sao giờ bên cạnh anh. Một mình cô bước qua bao ngày lê thê."
                            )
                        elif language == 'en':
                            transcribe_options["initial_prompt"] = (
                                "I was lost in the darkness. You found me and brought me home. "
                                "Now I'm standing here with you. And I know I'm not alone."
                            )

                    try:
                        whisper_result = model.transcribe(vocals_path, **transcribe_options)

                        text = whisper_result["text"].strip()
                        segments = whisper_result.get("segments", [])

                        lyrics_timing = []
                        for seg in segments:
                            if seg.get("text") and seg["text"].strip():
                                clean_text = seg["text"].strip().replace("  ", " ").strip()
                                if clean_text:
                                    lyrics_timing.append({
                                        'line': clean_text,
                                        'start': round(seg["start"], 2),
                                        'end': round(seg["end"], 2)
                                    })

                        detected_language = whisper_result.get("language", "unknown")

                        # Tính điểm
                        score = len(lyrics_timing) * 10 + len(text)
                        print(f"  Segments: {len(lyrics_timing)}, Text length: {len(text)}, Score: {score}")

                        if score > best_score:
                            best_score = score
                            best_result = {
                                'text': text,
                                'timing': lyrics_timing,
                                'language': detected_language
                            }
                            print(f"  ✓ Đây là kết quả tốt nhất hiện tại!")

                            if len(lyrics_timing) >= 3 and len(text) >= 100:
                                print(f"  ✓ Kết quả đủ tốt, dừng thử các temperature khác.")
                                break

                    except Exception as e:
                        print(f"  ⚠️ Lỗi với temperature={temperature}: {e}")
                        continue

                if best_result and best_score > 0:
                    result = best_result
                    print("\n" + "=" * 70)
                    print("KẾT QUẢ (OpenAI Whisper):")
                    print("=" * 70)
                else:
                    raise Exception("Tất cả temperature đều thất bại")

            except Exception as e:
                print(f"\n⚠️ OpenAI Whisper thất bại: {e}")
                print("\n🔹 Thử Faster-Whisper...")
                print("-" * 70)

                result = extract_with_faster_whisper(
                    audio_path=vocals_path,
                    language=language,
                    is_vocals=True  # Đây là file vocals đã tách
                )

                print("\n" + "=" * 70)
                print("KẾT QUẢ (Faster-Whisper):")
                print("=" * 70)
        
        # Hiển thị kết quả
        if result:
            print(f"Language: {result.get('language', 'unknown')}")
            print(f"Số segments: {len(result.get('timing', []))}")
            print(f"Độ dài text: {len(result.get('text', ''))} ký tự")
            print("\n" + "-" * 70)
            print("LYRICS:")
            print("-" * 70)
            print(result.get('text', ''))
            print("\n" + "-" * 70)
            print("TIMING (chi tiết):")
            print("-" * 70)
            
            for i, item in enumerate(result.get('timing', []), 1):
                start = item.get('start', 0)
                end = item.get('end', 0)
                line = item.get('line', '')
                duration = end - start
                print(f"{i:3d}. [{start:6.2f}s - {end:6.2f}s] ({duration:5.2f}s) | {line}")
            
            print("\n" + "=" * 70)
            print("✓ Hoàn thành!")
            print("=" * 70)
        else:
            raise Exception("Không có kết quả nào")
        
    except Exception as e:
        import traceback
        print("\n" + "=" * 70)
        print("❌ LỖI:")
        print("=" * 70)
        print(str(e))
        print("\n" + "-" * 70)
        print("Chi tiết lỗi:")
        print("-" * 70)
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()
