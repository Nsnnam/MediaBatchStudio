# MediaBatch Studio

Ứng dụng desktop Windows giúp chuyển đổi định dạng và nén hàng loạt file/thư mục media (MP3, M4A, FLAC, MP4, MKV, WebM...) sử dụng **FFmpeg**, giao diện tiếng Việt hiện đại.

## Tính năng chính
- **Thêm hàng loạt:** Chọn nhiều tệp, chọn thư mục (quét đệ quy), hoặc **kéo thả** trực tiếp vào danh sách.
- **11 preset nhanh:** MP3 Nhẹ (128k), MP3 Giọng nói (64k Mono), MP3 Chuẩn (192k), MP3 Cao (320k), Tách âm thanh -> M4A, FLAC Lossless, **MP4 H.264 AAC 360p (Mazda 2 2015)**, MP4 Nén mạnh (720p CRF 28), MP4 Siêu nhẹ gửi Zalo (480p CRF 30), MP4 Cân bằng (H.264 CRF 23), MP4 Nén sâu H.265.
- **Tùy chỉnh chi tiết:** Định dạng xuất (`mp3`, `m4a`, `aac`, `wav`, `flac`, `ogg`, `opus`, `mp4`, `mkv`, `webm`, `mov`, `avi`), bitrate, sample rate, kênh Stereo/Mono, codec video, thanh trượt CRF (`18–35`), độ phân giải, FPS.
- **Xử lý song song:** Chạy đồng thời `1–4` luồng, theo dõi tiến trình `%` từng file và tổng thể, thống kê dung lượng trước/sau (`%` tiết kiệm).
- **An toàn & tiện lợi:** Giữ cấu trúc thư mục con, xử lý trùng tên (tự đổi tên / ghi đè / bỏ qua), xem trước lệnh FFmpeg, dừng/hủy an toàn.
- **Tự động cập nhật:** Kiểm tra phiên bản mới từ GitHub Releases khi khởi động hoặc bấm nút **Cập nhật**, tự động tải và mở trình nâng cấp.

## Chạy từ mã nguồn
```bash
pip install -r requirements.txt
python main.py
```
Yêu cầu có sẵn `ffmpeg` và `ffprobe` trong `PATH` hoặc đặt trong thư mục `bin/`.

## Đóng gói thành file cài đặt Windows (.exe)
Cài **PyInstaller** và **Inno Setup 6**, sau đó chạy:
```powershell
powershell -ExecutionPolicy Bypass -File .\build_scripts\build.ps1
```
Bộ cài sẽ được xuất ra thư mục `installer/MediaBatchStudio_Setup_v1.1.0.exe`.
