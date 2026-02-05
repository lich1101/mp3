#!/usr/bin/env python3
"""
Script quản lý các model đã cài đặt (Whisper, Demucs)
"""

import os
import shutil
from pathlib import Path

def format_size(size_bytes):
    """Chuyển đổi bytes sang định dạng dễ đọc"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"

def get_dir_size(path):
    """Tính tổng kích thước thư mục"""
    total = 0
    try:
        for entry in os.scandir(path):
            if entry.is_file():
                total += entry.stat().st_size
            elif entry.is_dir():
                total += get_dir_size(entry.path)
    except:
        pass
    return total

def list_whisper_models():
    """Liệt kê các model Whisper đã cài"""
    print("\n" + "="*60)
    print("WHISPER MODELS")
    print("="*60)
    
    # Faster-Whisper models (HuggingFace)
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    if hf_cache.exists():
        print("\nFaster-Whisper Models (HuggingFace):")
        print(f"   Vị trí: {hf_cache}")
        faster_whisper_models = list(hf_cache.glob("models--Systran--faster-whisper-*"))
        if faster_whisper_models:
            total_size = 0
            for model_dir in sorted(faster_whisper_models):
                size = get_dir_size(model_dir)
                total_size += size
                model_name = model_dir.name.replace("models--Systran--faster-whisper-", "")
                print(f"   ✓ {model_name:20s} - {format_size(size):>10s}")
            print(f"   Tổng cộng: {format_size(total_size)}")
        else:
            print("   (Chưa có model nào)")
    
    # OpenAI Whisper models
    whisper_cache = Path.home() / ".cache" / "whisper"
    if whisper_cache.exists():
        print("\nOpenAI Whisper Models:")
        print(f"   Vị trí: {whisper_cache}")
        whisper_models = list(whisper_cache.glob("*.pt"))
        if whisper_models:
            total_size = 0
            for model_file in sorted(whisper_models):
                size = model_file.stat().st_size
                total_size += size
                print(f"   ✓ {model_file.name:20s} - {format_size(size):>10s}")
            print(f"   Tổng cộng: {format_size(total_size)}")
        else:
            print("   (Chưa có model nào)")

def list_demucs_models():
    """Liệt kê các model Demucs đã cài"""
    print("\n" + "="*60)
    print("DEMUCS MODELS")
    print("="*60)
    
    torch_cache = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
    if torch_cache.exists():
        print(f"\nDemucs Models:")
        print(f"   Vị trí: {torch_cache}")
        demucs_models = list(torch_cache.glob("*demucs*")) + list(torch_cache.glob("*htdemucs*"))
        if demucs_models:
            total_size = 0
            for model_file in sorted(demucs_models):
                if model_file.is_file():
                    size = model_file.stat().st_size
                else:
                    size = get_dir_size(model_file)
                total_size += size
                print(f"   ✓ {model_file.name:30s} - {format_size(size):>10s}")
            print(f"   Tổng cộng: {format_size(total_size)}")
        else:
            print("   (Chưa có model nào - sẽ được download khi chạy lần đầu)")
    else:
        print(f"\nDemucs Models:")
        print(f"   Vị trí: {torch_cache}")
        print("   (Chưa có model nào - sẽ được download khi chạy lần đầu)")

def delete_model(model_type, model_name):
    """Xóa một model cụ thể"""
    if model_type == "faster-whisper":
        model_path = Path.home() / ".cache" / "huggingface" / "hub" / f"models--Systran--faster-whisper-{model_name}"
        if model_path.exists():
            size = get_dir_size(model_path)
            shutil.rmtree(model_path)
            print(f"✓ Đã xóa faster-whisper-{model_name} ({format_size(size)})")
        else:
            print(f"Không tìm thấy model: faster-whisper-{model_name}")
    
    elif model_type == "openai-whisper":
        model_path = Path.home() / ".cache" / "whisper" / f"{model_name}.pt"
        if model_path.exists():
            size = model_path.stat().st_size
            model_path.unlink()
            print(f"✓ Đã xóa {model_name}.pt ({format_size(size)})")
        else:
            print(f"Không tìm thấy model: {model_name}.pt")
    
    elif model_type == "demucs":
        torch_cache = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
        model_path = torch_cache / model_name
        if model_path.exists():
            size = get_dir_size(model_path) if model_path.is_dir() else model_path.stat().st_size
            if model_path.is_dir():
                shutil.rmtree(model_path)
            else:
                model_path.unlink()
            print(f"✓ Đã xóa {model_name} ({format_size(size)})")
        else:
            print(f"Không tìm thấy model: {model_name}")

def show_summary():
    """Hiển thị tổng kết"""
    print("\n" + "="*60)
    print("TỔNG KẾT")
    print("="*60)
    
    total_size = 0
    
    # Faster-Whisper
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    if hf_cache.exists():
        faster_whisper_models = list(hf_cache.glob("models--Systran--faster-whisper-*"))
        for model_dir in faster_whisper_models:
            total_size += get_dir_size(model_dir)
    
    # OpenAI Whisper
    whisper_cache = Path.home() / ".cache" / "whisper"
    if whisper_cache.exists():
        whisper_models = list(whisper_cache.glob("*.pt"))
        for model_file in whisper_models:
            total_size += model_file.stat().st_size
    
    # Demucs
    torch_cache = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
    if torch_cache.exists():
        demucs_models = list(torch_cache.glob("*demucs*")) + list(torch_cache.glob("*htdemucs*"))
        for model_file in demucs_models:
            if model_file.is_file():
                total_size += model_file.stat().st_size
            else:
                total_size += get_dir_size(model_file)
    
    print(f"\nTổng dung lượng tất cả models: {format_size(total_size)}")
    print(f"\nCác thư mục chứa models:")
    print(f"   • Faster-Whisper:  ~/.cache/huggingface/hub/")
    print(f"   • OpenAI Whisper:  ~/.cache/whisper/")
    print(f"   • Demucs:          ~/.cache/torch/hub/checkpoints/")

def main():
    """Hàm chính"""
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "list" or command == "ls":
            list_whisper_models()
            list_demucs_models()
            show_summary()
        
        elif command == "delete" and len(sys.argv) >= 4:
            model_type = sys.argv[2]
            model_name = sys.argv[3]
            delete_model(model_type, model_name)
        
        elif command == "clean":
            print("Xóa tất cả models? (y/n): ", end="")
            confirm = input().strip().lower()
            if confirm == 'y':
                # Xóa faster-whisper
                hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
                if hf_cache.exists():
                    for model_dir in hf_cache.glob("models--Systran--faster-whisper-*"):
                        shutil.rmtree(model_dir)
                        print(f"✓ Đã xóa {model_dir.name}")
                
                # Xóa openai-whisper
                whisper_cache = Path.home() / ".cache" / "whisper"
                if whisper_cache.exists():
                    for model_file in whisper_cache.glob("*.pt"):
                        model_file.unlink()
                        print(f"✓ Đã xóa {model_file.name}")
                
                # Xóa demucs
                torch_cache = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
                if torch_cache.exists():
                    for model_file in torch_cache.glob("*demucs*"):
                        if model_file.is_file():
                            model_file.unlink()
                        else:
                            shutil.rmtree(model_file)
                        print(f"✓ Đã xóa {model_file.name}")
                
                print("\n✓ Đã xóa tất cả models!")
            else:
                print("Đã hủy.")
        
        else:
            print("Cách sử dụng:")
            print("  python3 manage_models.py list          - Liệt kê tất cả models")
            print("  python3 manage_models.py delete <type> <name>  - Xóa một model")
            print("    Ví dụ: python3 manage_models.py delete faster-whisper large-v3")
            print("    Ví dụ: python3 manage_models.py delete openai-whisper medium")
            print("  python3 manage_models.py clean         - Xóa tất cả models")
    else:
        list_whisper_models()
        list_demucs_models()
        show_summary()

if __name__ == "__main__":
    main()
