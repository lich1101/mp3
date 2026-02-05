# 🎵 Ứng dụng Karaoke với Phân tích Nhạc lý

Ứng dụng web Django cho phép upload file âm thanh và hiển thị karaoke với lời bài hát chạy theo nhịp, cùng với phân tích nhạc lý (tempo, giọng, hợp âm, nhịp).

## ✨ Tính năng

- 📤 Upload file âm thanh (MP3, WAV, FLAC, M4A)
- 🤖 **Tự động trích xuất lời bài hát** từ audio bằng Whisper AI (hỗ trợ nhiều ngôn ngữ)
- 🎤 Hiển thị karaoke với lời bài hát tự động đồng bộ
- 🎹 Phân tích nhạc lý tự động và chính xác:
  - Tempo (BPM)
  - Giọng (Key) - 24 giọng (12 trưởng + 12 thứ)
  - Nhịp (Time Signature) - Tự động phát hiện 3/4 hoặc 4/4
  - **Hợp âm (Chords) - TẤT CẢ hợp âm cho cả bài** (24 hợp âm cơ bản)
  - **Vị trí các nhịp (Beats) - TẤT CẢ nhịp cho cả bài**
- 🎨 Giao diện đẹp, dễ sử dụng
- 💯 Hoàn toàn miễn phí, không sử dụng API trả phí

## 🚀 Cài đặt

### 1. Cài đặt các thư viện cần thiết

```bash
pip install -r requirements.txt
```

**Lưu ý:** Nếu gặp lỗi khi cài đặt `librosa` hoặc `whisper`, bạn có thể cần cài đặt thêm:

**Trên macOS:**
```bash
brew install ffmpeg
```

**Trên Ubuntu/Debian:**
```bash
sudo apt-get install ffmpeg
```

**Trên Windows:**
Tải và cài đặt FFmpeg từ https://ffmpeg.org/download.html

**Lưu ý về Whisper:**
- Lần đầu chạy, Whisper sẽ tự động tải model "base" (khoảng 150MB)
- Model sẽ được lưu cache và không cần tải lại lần sau
- Có thể mất vài phút để extract lyrics tùy vào độ dài file audio

### 2. Chạy migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 3. Tạo superuser (tùy chọn, để truy cập admin)

```bash
python manage.py createsuperuser
```

### 4. Chạy server

```bash
python manage.py runserver
```

### 5. Truy cập ứng dụng

Mở trình duyệt và truy cập: `http://127.0.0.1:8000/`

## 📖 Hướng dẫn sử dụng

1. **Upload bài hát:**
   - Click vào "Upload Bài Hát Mới"
   - Nhập tên bài hát
   - Chọn file âm thanh
   - ✅ **Tích vào "Tự động trích xuất lời bài hát"** để hệ thống tự động nhận diện lời
   - Chọn ngôn ngữ (hoặc để trống để tự động phát hiện)
   - (Tùy chọn) Nhập lời bài hát thủ công nếu không muốn dùng tự động
   - Click "Upload và Phân tích"

2. **Xem karaoke:**
   - Sau khi upload, bạn sẽ được chuyển đến trang phát nhạc
   - Click "Phát" để bắt đầu
   - Lời bài hát sẽ tự động highlight theo thời gian
   - Xem thông tin nhạc lý ở phía trên (Tempo, Key, Nhịp)
   - Xem **TẤT CẢ nhịp và hợp âm** ở phía dưới

## 🛠️ Công nghệ sử dụng

- **Backend:** Django 5.2
- **Phân tích audio:** librosa
- **Trích xuất lời:** OpenAI Whisper (hoàn toàn miễn phí và offline)
- **Xử lý số liệu:** numpy, scipy
- **Frontend:** HTML5, CSS3, JavaScript (Vanilla)

## 📝 Lưu ý

- Ứng dụng sử dụng thư viện `librosa` và `Whisper` để phân tích audio hoàn toàn offline
- Phân tích hợp âm và giọng có độ chính xác cao với các bài hát có nhạc cụ rõ ràng
- Để có kết quả tốt nhất, nên sử dụng file audio chất lượng tốt
- Quá trình phân tích có thể mất vài phút tùy vào độ dài file audio
- Whisper hỗ trợ nhiều ngôn ngữ: Tiếng Việt, Tiếng Anh, Tiếng Trung, Tiếng Nhật, Tiếng Hàn, v.v.

## 🐛 Xử lý lỗi

Nếu gặp lỗi khi phân tích audio:
- Kiểm tra file audio có hợp lệ không
- Đảm bảo đã cài đặt FFmpeg
- Kiểm tra log trong terminal để xem chi tiết lỗi
- Nếu Whisper không hoạt động, thử cài lại: `pip install --upgrade openai-whisper`

## 📄 License

Dự án này được phát triển cho mục đích giáo dục và sử dụng cá nhân.
