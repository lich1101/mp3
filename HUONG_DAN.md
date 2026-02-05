# Hướng dẫn Cài đặt và Sử dụng

## Bước 1: Cài đặt Dependencies

```bash
pip install -r requirements.txt
```

**Quan trọng:** Nếu gặp lỗi khi cài `librosa`, bạn cần cài FFmpeg:

### macOS:
```bash
brew install ffmpeg
```

### Ubuntu/Debian:
```bash
sudo apt-get update
sudo apt-get install ffmpeg
```

### Windows:
Tải và cài đặt từ: https://ffmpeg.org/download.html

## Bước 2: Chạy Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

## Bước 3: Chạy Server

```bash
python manage.py runserver
```

## Bước 4: Truy cập Ứng dụng

Mở trình duyệt và vào: `http://127.0.0.1:8000/`

## Cách sử dụng:

1. **Upload bài hát:**
   - Click "Upload Bài Hát Mới"
   - Nhập tên bài hát
   - Chọn file audio (MP3, WAV, FLAC, M4A)
   - (Tùy chọn) Nhập lời bài hát - mỗi dòng một câu
   - Click "Upload và Phân tích"

2. **Xem karaoke:**
   - Sau khi upload thành công, bạn sẽ được chuyển đến trang phát nhạc
   - Click nút "Phát" để bắt đầu
   - Lời bài hát sẽ tự động highlight theo thời gian
   - Xem thông tin nhạc lý ở trên (Tempo, Key, Nhịp)
   - Xem nhịp và hợp âm ở dưới

## Lưu ý:

- Phân tích nhạc lý có thể mất vài giây tùy vào độ dài file
- File audio lớn có thể mất nhiều thời gian hơn
- Để có kết quả tốt nhất, sử dụng file audio chất lượng tốt
- Lời bài hát có thể để trống nếu chỉ muốn xem phân tích nhạc lý

## Xử lý lỗi:

**Lỗi "No module named 'librosa'":**
- Chạy lại: `pip install librosa`

**Lỗi "ffmpeg not found":**
- Cài đặt FFmpeg theo hướng dẫn ở trên

**Lỗi phân tích audio:**
- Kiểm tra file audio có hợp lệ không
- Thử với file audio khác
- Xem log trong terminal để biết chi tiết lỗi
