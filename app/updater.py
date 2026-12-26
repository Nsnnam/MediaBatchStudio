"""Kiểm tra, tải xuống và cài đặt bản cập nhật mới từ GitHub Releases."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


@dataclass
class UpdateInfo:
    version: str
    tag_name: str
    title: str
    notes: str
    html_url: str
    asset_name: str = ""
    download_url: str = ""
    asset_size: int = 0


def parse_version(version: str) -> tuple[int, ...]:
    """Chuyển chuỗi phiên bản (vd 'v1.2.3') thành tuple số để so sánh."""
    nums = re.findall(r"\d+", version or "")
    if not nums:
        return (0,)
    return tuple(int(n) for n in nums[:4])


def is_newer_version(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def check_for_updates(
    repo: str,
    current_version: str,
    timeout: int = 8,
) -> Optional[UpdateInfo]:
    """Gọi GitHub Releases API; trả về UpdateInfo nếu có bản mới hơn, ngược lại None."""
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"MediaBatchStudio/{current_version}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))

    tag = (data.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("vV")
    if not latest_ver or not is_newer_version(latest_ver, current_version):
        return None

    assets = data.get("assets") or []
    chosen_asset = None
    for a in assets:
        name = (a.get("name") or "").lower()
        if name.endswith(".exe") and "setup" in name:
            chosen_asset = a
            break
    if chosen_asset is None:
        for a in assets:
            name = (a.get("name") or "").lower()
            if name.endswith(".exe"):
                chosen_asset = a
                break

    return UpdateInfo(
        version=latest_ver,
        tag_name=tag,
        title=(data.get("name") or tag).strip(),
        notes=(data.get("body") or "").strip(),
        html_url=(data.get("html_url") or f"https://github.com/{repo}/releases/latest").strip(),
        asset_name=(chosen_asset.get("name") or "") if chosen_asset else "",
        download_url=(chosen_asset.get("browser_download_url") or "") if chosen_asset else "",
        asset_size=int(chosen_asset.get("size") or 0) if chosen_asset else 0,
    )


def download_update(
    download_url: str,
    filename: str,
    on_progress: Callable[[int, int], None],
    cancel_event: threading.Event,
    expected_size: int = 0,
    timeout: int = 30,
) -> str:
    """Tải bộ cài đặt về thư mục tạm và trả về đường dẫn file đã tải."""
    safe_name = os.path.basename(filename) or "MediaBatchStudio_Setup.exe"
    target_dir = Path(tempfile.gettempdir()) / "MediaBatchStudio_Update"
    target_dir.mkdir(parents=True, exist_ok=True)
    dst_path = target_dir / safe_name

    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": "MediaBatchStudio-Updater"},
    )
    downloaded = 0
    chunk_size = 256 * 1024

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or expected_size or 0)
            with open(dst_path, "wb") as f:
                while True:
                    if cancel_event.is_set():
                        raise RuntimeError("Đã hủy tải xuống")
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    on_progress(downloaded, total)
    except Exception:
        try:
            if dst_path.exists():
                dst_path.unlink()
        except OSError:
            pass
        raise

    return str(dst_path)


def launch_installer(installer_path: str) -> None:
    """Khởi chạy trình cài đặt Inno Setup để nâng cấp và tự mở lại app."""
    args = [
        installer_path,
        "/SP-",
        "/CLOSEAPPLICATIONS",
        "/RESTARTAPPLICATIONS",
    ]
    creationflags = 0x00000008 if os.name == "nt" else 0  # DETACHED_PROCESS
    subprocess.Popen(args, creationflags=creationflags)
