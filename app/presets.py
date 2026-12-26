"""Định nghĩa định dạng media hỗ trợ và các cấu hình chuyển đổi nhanh (presets)."""

from __future__ import annotations

from dataclasses import dataclass

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv",
    ".webm", ".m4v", ".ts", ".mts", ".m2ts", ".mpg",
    ".mpeg", ".3gp", ".ogv", ".vob",
}

AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg",
    ".opus", ".wma", ".alac", ".aiff", ".aif", ".amr",
    ".ac3", ".mka",
}

ALL_MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS

AUDIO_OUTPUT_FORMATS = ["mp3", "m4a", "aac", "wav", "flac", "ogg", "opus"]
VIDEO_OUTPUT_FORMATS = ["mp4", "mkv", "webm", "mov", "avi"]
ALL_OUTPUT_FORMATS = AUDIO_OUTPUT_FORMATS + VIDEO_OUTPUT_FORMATS

AUDIO_BITRATES = ["64k", "96k", "128k", "160k", "192k", "256k", "320k", "Giữ nguyên"]
SAMPLE_RATES = ["Giữ nguyên", "48000", "44100", "32000", "22050"]
AUDIO_CHANNELS = ["Giữ nguyên", "Stereo (2)", "Mono (1)"]

VIDEO_CODECS = [
    "H.264 (libx264)",
    "H.264 Baseline (màn ô tô)",
    "H.265 (libx265)",
    "VP9 (libvpx-vp9)",
    "Copy luồng (nhanh)",
]
VIDEO_BITRATES = ["Theo CRF", "500k", "1000k", "1500k", "2500k", "4000k", "6000k", "8000k"]
VIDEO_RESOLUTIONS = [
    "Giữ nguyên",
    "1920x1080 (1080p)",
    "1280x720 (720p)",
    "854x480 (480p)",
    "640x360 (360p)",
]
VIDEO_FPS = ["Giữ nguyên", "60", "30", "25", "24"]
CONFLICT_MODES = ["Tự đổi tên (1)", "Ghi đè", "Bỏ qua"]


@dataclass
class ConversionConfig:
    output_format: str = "mp3"
    # Audio
    audio_bitrate: str = "128k"
    sample_rate: str = "Giữ nguyên"
    channels: str = "Giữ nguyên"
    # Video
    video_codec: str = "H.264 (libx264)"
    video_crf: int = 23
    video_bitrate: str = "Theo CRF"
    resolution: str = "Giữ nguyên"
    fps: str = "Giữ nguyên"
    # Output
    output_mode: str = "subfolder"  # "subfolder" | "custom"
    output_dir: str = ""
    subfolder_name: str = "Converted"
    conflict_mode: str = "Tự đổi tên (1)"
    preserve_tree: bool = True
    workers: int = 2
    keep_metadata: bool = True

    @property
    def is_audio_output(self) -> bool:
        return self.output_format.lower() in AUDIO_OUTPUT_FORMATS


PRESETS: dict[str, dict] = {
    "MP3 Nhẹ (128 kbps)": {
        "output_format": "mp3",
        "audio_bitrate": "128k",
        "sample_rate": "44100",
        "channels": "Giữ nguyên",
    },
    "MP3 Rất nhẹ / Giọng nói (64 kbps Mono)": {
        "output_format": "mp3",
        "audio_bitrate": "64k",
        "sample_rate": "22050",
        "channels": "Mono (1)",
    },
    "MP3 Chuẩn (192 kbps)": {
        "output_format": "mp3",
        "audio_bitrate": "192k",
        "sample_rate": "44100",
        "channels": "Giữ nguyên",
    },
    "MP3 Cao (320 kbps)": {
        "output_format": "mp3",
        "audio_bitrate": "320k",
        "sample_rate": "Giữ nguyên",
        "channels": "Giữ nguyên",
    },
    "Tách âm thanh -> M4A (128 kbps)": {
        "output_format": "m4a",
        "audio_bitrate": "128k",
        "sample_rate": "44100",
        "channels": "Giữ nguyên",
    },
    "MP4 H.264 AAC 360p (Mazda 2 2015)": {
        "output_format": "mp4",
        "video_codec": "H.264 Baseline (màn ô tô)",
        "video_crf": 23,
        "video_bitrate": "1000k",
        "resolution": "640x360 (360p)",
        "fps": "30",
        "audio_bitrate": "128k",
        "sample_rate": "44100",
        "channels": "Stereo (2)",
    },
    "MP4 Nén mạnh (720p, CRF 28, nhẹ)": {
        "output_format": "mp4",
        "video_codec": "H.264 (libx264)",
        "video_crf": 28,
        "video_bitrate": "Theo CRF",
        "resolution": "1280x720 (720p)",
        "fps": "30",
        "audio_bitrate": "96k",
    },
    "MP4 Siêu nhẹ gửi Zalo (480p, CRF 30)": {
        "output_format": "mp4",
        "video_codec": "H.264 (libx264)",
        "video_crf": 30,
        "video_bitrate": "Theo CRF",
        "resolution": "854x480 (480p)",
        "fps": "25",
        "audio_bitrate": "64k",
    },
    "MP4 Cân bằng (H.264, CRF 23)": {
        "output_format": "mp4",
        "video_codec": "H.264 (libx264)",
        "video_crf": 23,
        "video_bitrate": "Theo CRF",
        "resolution": "Giữ nguyên",
        "fps": "Giữ nguyên",
        "audio_bitrate": "128k",
    },
    "MP4 Nén sâu H.265 (HEVC, CRF 24)": {
        "output_format": "mp4",
        "video_codec": "H.265 (libx265)",
        "video_crf": 24,
        "video_bitrate": "Theo CRF",
        "resolution": "Giữ nguyên",
        "fps": "Giữ nguyên",
        "audio_bitrate": "128k",
    },
    "FLAC Lossless (giữ chất lượng gốc)": {
        "output_format": "flac",
        "audio_bitrate": "Giữ nguyên",
        "sample_rate": "Giữ nguyên",
        "channels": "Giữ nguyên",
    },
}


def format_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(num_bytes)
    for u in units:
        if size < 1024 or u == units[-1]:
            return f"{size:.1f} {u}" if u != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.1f} TB"


def format_duration(seconds: float) -> str:
    if seconds <= 0:
        return "--:--"
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
