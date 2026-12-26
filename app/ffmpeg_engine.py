"""Engine FFmpeg/FFprobe: dò tìm binary, đọc metadata, dựng lệnh và chạy theo dõi tiến trình."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from app.presets import (
    ALL_MEDIA_EXTENSIONS,
    AUDIO_OUTPUT_FORMATS,
    ConversionConfig,
)

# Cờ ẩn cửa sổ console trên Windows khi gọi ffmpeg/ffprobe
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _candidate_dirs() -> list[Path]:
    dirs: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        dirs.extend([exe_dir / "bin", exe_dir])
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            mp = Path(meipass)
            dirs.extend([mp / "bin", mp])
    else:
        root = Path(__file__).resolve().parent.parent
        dirs.extend([root / "bin", root])
    return dirs


def find_binary(name: str) -> Optional[str]:
    """Tìm ffmpeg/ffprobe theo thứ tự: thư mục app/bin -> PATH hệ thống."""
    exe_name = f"{name}.exe" if os.name == "nt" else name
    for d in _candidate_dirs():
        candidate = d / exe_name
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name) or shutil.which(exe_name)
    if found:
        return found
    return None


@dataclass
class MediaInfo:
    duration: float = 0.0
    size_bytes: int = 0
    format_name: str = ""
    has_video: bool = False
    has_audio: bool = False
    video_codec: str = ""
    audio_codec: str = ""
    width: int = 0
    height: int = 0
    bitrate: int = 0


def probe_media(path: str, ffprobe_path: Optional[str] = None) -> MediaInfo:
    info = MediaInfo()
    try:
        info.size_bytes = os.path.getsize(path)
    except OSError:
        info.size_bytes = 0

    ffprobe = ffprobe_path or find_binary("ffprobe")
    if not ffprobe:
        return info

    cmd = [
        ffprobe,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        path,
    ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return info
        data = json.loads(res.stdout)
        fmt = data.get("format") or {}
        info.format_name = fmt.get("format_name", "")
        if fmt.get("duration"):
            try:
                info.duration = float(fmt["duration"])
            except ValueError:
                pass
        if fmt.get("bit_rate"):
            try:
                info.bitrate = int(fmt["bit_rate"])
            except ValueError:
                pass
        for st in data.get("streams") or []:
            codec_type = st.get("codec_type")
            if codec_type == "video" and not info.has_video:
                # Bỏ qua ảnh bìa album đính kèm trong file nhạc
                disp = st.get("disposition") or {}
                if disp.get("attached_pic") == 1:
                    continue
                info.has_video = True
                info.video_codec = st.get("codec_name", "")
                info.width = int(st.get("width") or 0)
                info.height = int(st.get("height") or 0)
            elif codec_type == "audio" and not info.has_audio:
                info.has_audio = True
                info.audio_codec = st.get("codec_name", "")
    except Exception:
        pass
    return info


def scan_media_paths(paths: list[str]) -> list[tuple[str, str]]:
    """Quét danh sách file/thư mục, trả về danh sách (file_path, base_root)."""
    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    for raw in paths:
        p = Path(raw)
        if not p.exists():
            continue
        if p.is_file():
            if p.suffix.lower() in ALL_MEDIA_EXTENSIONS:
                norm = os.path.normcase(os.path.abspath(str(p)))
                if norm not in seen:
                    seen.add(norm)
                    results.append((str(p.resolve()), str(p.resolve().parent)))
        elif p.is_dir():
            root = p.resolve()
            for dirpath, _, filenames in os.walk(root):
                for fn in sorted(filenames):
                    fp = Path(dirpath) / fn
                    if fp.suffix.lower() in ALL_MEDIA_EXTENSIONS:
                        norm = os.path.normcase(os.path.abspath(str(fp)))
                        if norm not in seen:
                            seen.add(norm)
                            results.append((str(fp.resolve()), str(root)))
    return results


def resolve_output_path(
    src_path: str,
    base_root: str,
    cfg: ConversionConfig,
) -> tuple[str, bool]:
    """Tính đường dẫn file đích. Trả về (output_path, should_skip)."""
    src = Path(src_path)
    ext = f".{cfg.output_format.lower().lstrip('.')}"

    if cfg.output_mode == "custom" and cfg.output_dir.strip():
        out_root = Path(cfg.output_dir.strip())
        if cfg.preserve_tree and base_root:
            try:
                rel = src.parent.relative_to(Path(base_root))
                target_dir = out_root / rel
            except ValueError:
                target_dir = out_root
        else:
            target_dir = out_root
    else:
        sub = cfg.subfolder_name.strip() or "Converted"
        target_dir = src.parent / sub

    target = target_dir / (src.stem + ext)

    # Tránh ghi đè chính file nguồn
    if os.path.normcase(os.path.abspath(str(target))) == os.path.normcase(os.path.abspath(src_path)):
        target = target_dir / f"{src.stem}_converted{ext}"

    if target.exists():
        if cfg.conflict_mode == "Bỏ qua":
            return str(target), True
        if cfg.conflict_mode == "Tự đổi tên (1)":
            counter = 1
            while True:
                candidate = target_dir / f"{src.stem} ({counter}){ext}"
                if not candidate.exists():
                    target = candidate
                    break
                counter += 1
    return str(target), False


def build_ffmpeg_command(
    src_path: str,
    dst_path: str,
    cfg: ConversionConfig,
    ffmpeg_path: str = "ffmpeg",
) -> list[str]:
    """Xây dựng câu lệnh FFmpeg dựa trên cấu hình người dùng."""
    cmd: list[str] = [
        ffmpeg_path,
        "-hide_banner",
        "-y",
        "-i", src_path,
    ]

    if cfg.keep_metadata:
        cmd.extend(["-map_metadata", "0"])

    fmt = cfg.output_format.lower().lstrip(".")

    if fmt in AUDIO_OUTPUT_FORMATS:
        cmd.append("-vn")
        # Chọn audio codec phù hợp định dạng
        if fmt == "mp3":
            cmd.extend(["-c:a", "libmp3lame"])
        elif fmt in ("m4a", "aac"):
            cmd.extend(["-c:a", "aac"])
        elif fmt == "wav":
            cmd.extend(["-c:a", "pcm_s16le"])
        elif fmt == "flac":
            cmd.extend(["-c:a", "flac"])
        elif fmt == "ogg":
            cmd.extend(["-c:a", "libvorbis"])
        elif fmt == "opus":
            cmd.extend(["-c:a", "libopus"])

        if fmt not in ("wav", "flac") and cfg.audio_bitrate != "Giữ nguyên":
            cmd.extend(["-b:a", cfg.audio_bitrate])
        if cfg.sample_rate != "Giữ nguyên":
            cmd.extend(["-ar", cfg.sample_rate])
        if cfg.channels == "Stereo (2)":
            cmd.extend(["-ac", "2"])
        elif cfg.channels == "Mono (1)":
            cmd.extend(["-ac", "1"])
    else:
        # Video output
        codec_choice = cfg.video_codec
        is_copy = codec_choice.startswith("Copy")

        if is_copy:
            cmd.extend(["-c:v", "copy"])
        else:
            if fmt == "webm":
                cmd.extend(["-c:v", "libvpx-vp9", "-b:v", "0" if cfg.video_bitrate == "Theo CRF" else cfg.video_bitrate])
                cmd.extend(["-crf", str(cfg.video_crf)])
            elif codec_choice.startswith("H.265"):
                cmd.extend(["-c:v", "libx265", "-preset", "medium"])
                if fmt in ("mp4", "mov"):
                    cmd.extend(["-tag:v", "hvc1"])
                if cfg.video_bitrate == "Theo CRF":
                    cmd.extend(["-crf", str(cfg.video_crf)])
                else:
                    cmd.extend(["-b:v", cfg.video_bitrate])
            elif codec_choice.startswith("VP9"):
                cmd.extend(["-c:v", "libvpx-vp9", "-b:v", "0" if cfg.video_bitrate == "Theo CRF" else cfg.video_bitrate])
                cmd.extend(["-crf", str(cfg.video_crf)])
            elif codec_choice.startswith("H.264 Baseline"):
                cmd.extend([
                    "-c:v", "libx264",
                    "-profile:v", "baseline",
                    "-level", "3.0",
                    "-preset", "medium",
                    "-pix_fmt", "yuv420p",
                ])
                if cfg.video_bitrate == "Theo CRF":
                    cmd.extend(["-crf", str(cfg.video_crf)])
                else:
                    cmd.extend(["-b:v", cfg.video_bitrate, "-maxrate", cfg.video_bitrate, "-bufsize", "2000k"])
            else:
                cmd.extend(["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p"])
                if cfg.video_bitrate == "Theo CRF":
                    cmd.extend(["-crf", str(cfg.video_crf)])
                else:
                    cmd.extend(["-b:v", cfg.video_bitrate])

            # Video filters (resolution)
            vf_filters: list[str] = []
            if cfg.resolution != "Giữ nguyên":
                res_token = cfg.resolution.split()[0]  # e.g. 1280x720
                w_str, h_str = res_token.split("x")
                # Giữ tỷ lệ khung hình, đảm bảo kích thước chẵn cho H.264/H.265
                vf_filters.append(
                    f"scale='min({w_str},iw)':'min({h_str},ih)':force_original_aspect_ratio=decrease,"
                    f"pad=ceil(iw/2)*2:ceil(ih/2)*2"
                )
            if vf_filters:
                cmd.extend(["-vf", ",".join(vf_filters)])

            if cfg.fps != "Giữ nguyên":
                cmd.extend(["-r", cfg.fps])

        # Audio stream trong video
        if fmt == "webm":
            cmd.extend(["-c:a", "libopus"])
            br = cfg.audio_bitrate if cfg.audio_bitrate != "Giữ nguyên" else "128k"
            cmd.extend(["-b:a", br])
        elif is_copy and cfg.audio_bitrate == "Giữ nguyên":
            cmd.extend(["-c:a", "copy"])
        else:
            cmd.extend(["-c:a", "aac"])
            if cfg.audio_bitrate != "Giữ nguyên":
                cmd.extend(["-b:a", cfg.audio_bitrate])

        if cfg.sample_rate != "Giữ nguyên":
            cmd.extend(["-ar", cfg.sample_rate])
        if cfg.channels == "Stereo (2)":
            cmd.extend(["-ac", "2"])
        elif cfg.channels == "Mono (1)":
            cmd.extend(["-ac", "1"])

        if fmt in ("mp4", "mov"):
            cmd.extend(["-movflags", "+faststart"])

    cmd.extend(["-progress", "pipe:1", "-nostats", dst_path])
    return cmd


def run_ffmpeg_job(
    src_path: str,
    dst_path: str,
    cfg: ConversionConfig,
    duration: float,
    ffmpeg_path: str,
    stop_event: threading.Event,
    on_progress: Callable[[float, str], None],
    on_log: Callable[[str], None],
    register_proc: Callable[[subprocess.Popen], None],
    unregister_proc: Callable[[subprocess.Popen], None],
) -> tuple[bool, str]:
    """Chạy một tiến trình FFmpeg, cập nhật % theo thời gian thực."""
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    cmd = build_ffmpeg_command(src_path, dst_path, cfg, ffmpeg_path)
    on_log(f"> {' '.join(cmd)}")

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return False, f"Không khởi chạy được FFmpeg: {exc}"

    register_proc(proc)
    stderr_lines: list[str] = []

    def _drain_stderr() -> None:
        if proc.stderr is None:
            return
        for line in proc.stderr:
            stderr_lines.append(line.rstrip())
            if len(stderr_lines) > 120:
                stderr_lines.pop(0)

    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_err.start()

    speed_str = ""
    try:
        if proc.stdout is not None:
            for raw_line in proc.stdout:
                if stop_event.is_set():
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                    break
                line = raw_line.strip()
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k == "speed":
                    speed_str = v.strip()
                elif k in ("out_time_us", "out_time_ms") and duration > 0:
                    try:
                        val = float(v)
                        # out_time_us / out_time_ms của ffmpeg -progress đều tính bằng microsecond
                        cur_sec = val / 1_000_000.0
                        pct = max(0.0, min(99.9, (cur_sec / duration) * 100.0))
                        on_progress(pct, speed_str)
                    except ValueError:
                        pass
                elif k == "progress" and v == "end":
                    on_progress(100.0, speed_str)

        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    finally:
        t_err.join(timeout=2)
        unregister_proc(proc)

    if stop_event.is_set():
        # Xóa file đang ghi dở
        try:
            if os.path.exists(dst_path):
                os.remove(dst_path)
        except OSError:
            pass
        return False, "Đã hủy"

    if proc.returncode != 0:
        tail = " | ".join(stderr_lines[-3:]) if stderr_lines else f"Exit code {proc.returncode}"
        on_log(f"[LỖI] {os.path.basename(src_path)}: {tail}")
        return False, tail

    return True, "OK"
