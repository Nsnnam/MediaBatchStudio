"""Giao diện chính MediaBatch Studio (CustomTkinter + TkinterDnD2)."""

from __future__ import annotations

import concurrent.futures
import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

import customtkinter as ctk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    HAS_DND = True
except Exception:
    HAS_DND = False
    DND_FILES = None
    TkinterDnD = None

from app import __app_name__, __github_repo__, __version__
from app.updater import UpdateInfo, check_for_updates, download_update, launch_installer
from app.ffmpeg_engine import (
    build_ffmpeg_command,
    find_binary,
    probe_media,
    resolve_output_path,
    run_ffmpeg_job,
    scan_media_paths,
)
from app.presets import (
    ALL_MEDIA_EXTENSIONS,
    ALL_OUTPUT_FORMATS,
    AUDIO_BITRATES,
    AUDIO_CHANNELS,
    CONFLICT_MODES,
    PRESETS,
    SAMPLE_RATES,
    VIDEO_BITRATES,
    VIDEO_CODECS,
    VIDEO_FPS,
    VIDEO_RESOLUTIONS,
    ConversionConfig,
    format_duration,
    format_size,
)


@dataclass
class QueueItem:
    item_id: str
    src_path: str
    base_root: str
    size_bytes: int = 0
    duration: float = 0.0
    out_size_bytes: int = 0
    dst_path: str = ""
    status: str = "Chờ xử lý"


if HAS_DND:
    class _BaseApp(ctk.CTk, TkinterDnD.DnDWrapper):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:
                pass
else:
    class _BaseApp(ctk.CTk):
        pass


class MediaBatchApp(_BaseApp):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(f"{__app_name__} v{__version__}")
        self.geometry("1220x780")
        self.minsize(1040, 660)
        self._set_window_icon()

        self.ffmpeg_path = find_binary("ffmpeg")
        self.ffprobe_path = find_binary("ffprobe")

        self.items: dict[str, QueueItem] = {}
        self.item_order: list[str] = []
        self._path_set: set[str] = set()
        self._counter = 0

        self._is_running = False
        self._stop_event = threading.Event()
        self._active_procs: set[subprocess.Popen] = set()
        self._proc_lock = threading.Lock()
        self._last_output_dir = ""

        # State variables
        self.var_preset = ctk.StringVar(value="MP3 Nhẹ (128 kbps)")
        self.var_format = ctk.StringVar(value="mp3")
        self.var_audio_br = ctk.StringVar(value="128k")
        self.var_sample_rate = ctk.StringVar(value="44100")
        self.var_channels = ctk.StringVar(value="Giữ nguyên")

        self.var_video_codec = ctk.StringVar(value="H.264 (libx264)")
        self.var_crf = ctk.IntVar(value=23)
        self.var_video_br = ctk.StringVar(value="Theo CRF")
        self.var_resolution = ctk.StringVar(value="Giữ nguyên")
        self.var_fps = ctk.StringVar(value="Giữ nguyên")

        self.var_output_mode = ctk.StringVar(value="subfolder")
        self.var_output_dir = ctk.StringVar(value="")
        self.var_subfolder = ctk.StringVar(value="Converted")
        self.var_conflict = ctk.StringVar(value="Tự đổi tên (1)")
        self.var_preserve_tree = ctk.BooleanVar(value=True)
        self.var_workers = ctk.StringVar(value="2")
        self.var_keep_meta = ctk.BooleanVar(value=True)

        self._build_styles()
        self._build_ui()
        self._apply_preset("MP3 Nhẹ (128 kbps)")
        self._update_controls_state()
        self._update_dialog: Optional[ctk.CTkToplevel] = None
        # Tự động kiểm tra bản cập nhật mới sau khi mở app 2 giây
        self.after(2000, lambda: self._check_for_updates(manual=False))

    def _set_window_icon(self) -> None:
        try:
            if getattr(sys, "frozen", False):
                base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
            else:
                base = Path(__file__).resolve().parent.parent
            ico = base / "assets" / "app.ico"
            if ico.is_file():
                self.iconbitmap(str(ico))
        except Exception:
            pass

    def _build_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Dark.Treeview",
            background="#1e2433",
            foreground="#e2e8f0",
            fieldbackground="#1e2433",
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background="#111827",
            foreground="#cbd5e1",
            borderwidth=0,
            relief="flat",
            font=("Segoe UI Semibold", 10),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", "#2563eb")],
            foreground=[("selected", "#ffffff")],
        )
        style.map(
            "Dark.Treeview.Heading",
            background=[("active", "#1f2937")],
        )

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ---- Header ----
        header = ctk.CTkFrame(self, corner_radius=0, fg_color="#0f172a", height=58)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        title_lbl = ctk.CTkLabel(
            header,
            text=f"  {__app_name__}",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color="#f8fafc",
        )
        title_lbl.grid(row=0, column=0, padx=(16, 8), pady=12, sticky="w")

        sub_lbl = ctk.CTkLabel(
            header,
            text=f"v{__version__}  •  Chuyển đổi & nén media hàng loạt",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#94a3b8",
        )
        sub_lbl.grid(row=0, column=1, padx=4, pady=12, sticky="w")

        self.btn_check_update = ctk.CTkButton(
            header,
            text="Cập nhật",
            width=86,
            height=28,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color="#1e293b",
            hover_color="#334155",
            command=lambda: self._check_for_updates(manual=True),
        )
        self.btn_check_update.grid(row=0, column=2, padx=(8, 4), pady=12, sticky="e")

        ff_ok = self.ffmpeg_path is not None
        ff_badge = ctk.CTkLabel(
            header,
            text="  ● FFmpeg sẵn sàng  " if ff_ok else "  ● Thiếu FFmpeg  ",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#34d399" if ff_ok else "#f87171",
            fg_color="#064e3b" if ff_ok else "#7f1d1d",
            corner_radius=12,
        )
        ff_badge.grid(row=0, column=3, padx=(6, 16), pady=12, sticky="e")

        # ---- Main Content ----
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=12, pady=(10, 6))
        body.grid_columnconfigure(0, weight=7)
        body.grid_columnconfigure(1, weight=3, minsize=340)
        body.grid_rowconfigure(0, weight=1)

        # ---- Left Column: Queue + Log ----
        left_frame = ctk.CTkFrame(body, fg_color="#111827", corner_radius=10)
        left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_frame.grid_columnconfigure(0, weight=1)
        left_frame.grid_rowconfigure(1, weight=1)

        # Toolbar
        toolbar = ctk.CTkFrame(left_frame, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))

        ctk.CTkButton(
            toolbar, text="+ Thêm tệp", width=110, height=32, command=self._add_files
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            toolbar, text="+ Thêm thư mục", width=130, height=32, command=self._add_folder
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            toolbar,
            text="Xóa mục chọn",
            width=110,
            height=32,
            fg_color="#334155",
            hover_color="#475569",
            command=self._remove_selected,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            toolbar,
            text="Xóa tất cả",
            width=90,
            height=32,
            fg_color="#334155",
            hover_color="#475569",
            command=self._clear_all,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            toolbar,
            text="Mở thư mục xuất",
            width=125,
            height=32,
            fg_color="#1e3a8a",
            hover_color="#1d4ed8",
            command=self._open_output_dir,
        ).pack(side="right")

        # Treeview Queue
        tree_wrap = tk.Frame(left_frame, bg="#1e2433", bd=0, highlightthickness=1, highlightbackground="#334155")
        tree_wrap.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 4))
        tree_wrap.grid_columnconfigure(0, weight=1)
        tree_wrap.grid_rowconfigure(0, weight=1)

        cols = ("idx", "name", "ext", "size", "dur", "out_size", "status")
        self.tree = ttk.Treeview(
            tree_wrap,
            columns=cols,
            show="headings",
            style="Dark.Treeview",
            selectmode="extended",
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("name", text="Tên file")
        self.tree.heading("ext", text="Loại")
        self.tree.heading("size", text="Gốc")
        self.tree.heading("dur", text="Thời lượng")
        self.tree.heading("out_size", text="Sau nén")
        self.tree.heading("status", text="Trạng thái")

        self.tree.column("idx", width=40, anchor="center", stretch=False)
        self.tree.column("name", width=260, anchor="w", stretch=True)
        self.tree.column("ext", width=60, anchor="center", stretch=False)
        self.tree.column("size", width=85, anchor="e", stretch=False)
        self.tree.column("dur", width=80, anchor="center", stretch=False)
        self.tree.column("out_size", width=110, anchor="e", stretch=False)
        self.tree.column("status", width=155, anchor="w", stretch=False)

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        # Drag and drop
        if HAS_DND and DND_FILES is not None:
            try:
                self.tree.drop_target_register(DND_FILES)
                self.tree.dnd_bind("<<Drop>>", self._on_drop)
                tree_wrap.drop_target_register(DND_FILES)
                tree_wrap.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

        self.tree.bind("<Double-1>", lambda _e: self._open_selected_file_location())

        hint_lbl = ctk.CTkLabel(
            left_frame,
            text="Mẹo: Kéo thả file/thư mục vào danh sách • Nhấp đúp dòng để mở vị trí file",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#94a3b8",
        )
        hint_lbl.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 4))

        # Log area
        log_header = ctk.CTkFrame(left_frame, fg_color="transparent")
        log_header.grid(row=3, column=0, sticky="ew", padx=10, pady=(2, 0))
        ctk.CTkLabel(
            log_header,
            text="Nhật ký xử lý",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#cbd5e1",
        ).pack(side="left")
        ctk.CTkButton(
            log_header,
            text="Xem lệnh mẫu",
            width=105,
            height=24,
            font=ctk.CTkFont(size=11),
            fg_color="#334155",
            hover_color="#475569",
            command=self._preview_command,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            log_header,
            text="Xóa log",
            width=70,
            height=24,
            font=ctk.CTkFont(size=11),
            fg_color="#334155",
            hover_color="#475569",
            command=self._clear_log,
        ).pack(side="right")

        self.txt_log = ctk.CTkTextbox(
            left_frame,
            height=110,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color="#0b1120",
            text_color="#cbd5e1",
            corner_radius=6,
        )
        self.txt_log.grid(row=4, column=0, sticky="ew", padx=10, pady=(4, 10))
        self.txt_log.configure(state="disabled")

        # ---- Right Column: Settings ----
        right_panel = ctk.CTkScrollableFrame(
            body,
            fg_color="#111827",
            corner_radius=10,
            label_text="Cấu hình chuyển đổi",
            label_font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        )
        right_panel.grid(row=0, column=1, sticky="nsew")
        right_panel.grid_columnconfigure(1, weight=1)

        row = 0
        # Preset
        ctk.CTkLabel(right_panel, text="Cấu hình nhanh:", anchor="w").grid(
            row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 2)
        )
        row += 1
        self.cb_preset = ctk.CTkOptionMenu(
            right_panel,
            variable=self.var_preset,
            values=list(PRESETS.keys()),
            command=self._apply_preset,
        )
        self.cb_preset.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 10))
        row += 1

        # Output format
        ctk.CTkLabel(right_panel, text="Định dạng xuất:").grid(
            row=row, column=0, sticky="w", padx=8, pady=4
        )
        self.cb_format = ctk.CTkOptionMenu(
            right_panel,
            variable=self.var_format,
            values=ALL_OUTPUT_FORMATS,
            command=lambda _v: self._update_controls_state(),
        )
        self.cb_format.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        row += 1

        # ---- Audio Section ----
        self._section_label(right_panel, "ÂM THANH", row)
        row += 1

        ctk.CTkLabel(right_panel, text="Bitrate audio:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_audio_br = ctk.CTkOptionMenu(
            right_panel, variable=self.var_audio_br, values=AUDIO_BITRATES
        )
        self.cb_audio_br.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkLabel(right_panel, text="Tần số mẫu (Hz):").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_sr = ctk.CTkOptionMenu(
            right_panel, variable=self.var_sample_rate, values=SAMPLE_RATES
        )
        self.cb_sr.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkLabel(right_panel, text="Kênh âm thanh:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_ch = ctk.CTkOptionMenu(
            right_panel, variable=self.var_channels, values=AUDIO_CHANNELS
        )
        self.cb_ch.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        # ---- Video Section ----
        self._section_label(right_panel, "VIDEO (hạ chất lượng / nén)", row)
        row += 1

        ctk.CTkLabel(right_panel, text="Codec video:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_vcodec = ctk.CTkOptionMenu(
            right_panel, variable=self.var_video_codec, values=VIDEO_CODECS
        )
        self.cb_vcodec.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        self.lbl_crf = ctk.CTkLabel(
            right_panel, text="Chất lượng (CRF 23 - Cân bằng):", anchor="w"
        )
        self.lbl_crf.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 0))
        row += 1

        self.slider_crf = ctk.CTkSlider(
            right_panel,
            from_=18,
            to=35,
            number_of_steps=17,
            variable=self.var_crf,
            command=self._on_crf_change,
        )
        self.slider_crf.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, pady=(2, 4))
        row += 1

        ctk.CTkLabel(right_panel, text="Bitrate video:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_vbr = ctk.CTkOptionMenu(
            right_panel,
            variable=self.var_video_br,
            values=VIDEO_BITRATES,
            command=lambda _v: self._update_controls_state(),
        )
        self.cb_vbr.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkLabel(right_panel, text="Độ phân giải:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_res = ctk.CTkOptionMenu(
            right_panel, variable=self.var_resolution, values=VIDEO_RESOLUTIONS
        )
        self.cb_res.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkLabel(right_panel, text="Khung hình (FPS):").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        self.cb_fps = ctk.CTkOptionMenu(
            right_panel, variable=self.var_fps, values=VIDEO_FPS
        )
        self.cb_fps.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        # ---- Output Section ----
        self._section_label(right_panel, "THƯ MỤC & XỬ LÝ", row)
        row += 1

        rb1 = ctk.CTkRadioButton(
            right_panel,
            text="Lưu vào thư mục con cạnh file gốc",
            variable=self.var_output_mode,
            value="subfolder",
            command=self._update_controls_state,
        )
        rb1.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 2))
        row += 1

        self.ent_sub = ctk.CTkEntry(
            right_panel, textvariable=self.var_subfolder, placeholder_text="Converted"
        )
        self.ent_sub.grid(row=row, column=0, columnspan=2, sticky="ew", padx=(28, 8), pady=(0, 6))
        row += 1

        rb2 = ctk.CTkRadioButton(
            right_panel,
            text="Lưu vào thư mục đích tùy chọn",
            variable=self.var_output_mode,
            value="custom",
            command=self._update_controls_state,
        )
        rb2.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(2, 2))
        row += 1

        dir_row = ctk.CTkFrame(right_panel, fg_color="transparent")
        dir_row.grid(row=row, column=0, columnspan=2, sticky="ew", padx=(28, 8), pady=(0, 4))
        dir_row.grid_columnconfigure(0, weight=1)
        self.ent_outdir = ctk.CTkEntry(
            dir_row, textvariable=self.var_output_dir, placeholder_text="Chọn thư mục..."
        )
        self.ent_outdir.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.btn_outdir = ctk.CTkButton(
            dir_row, text="Chọn", width=60, command=self._choose_output_dir
        )
        self.btn_outdir.grid(row=0, column=1)
        row += 1

        self.chk_tree = ctk.CTkCheckBox(
            right_panel,
            text="Giữ cấu trúc thư mục con",
            variable=self.var_preserve_tree,
        )
        self.chk_tree.grid(row=row, column=0, columnspan=2, sticky="w", padx=(28, 8), pady=(2, 6))
        row += 1

        ctk.CTkLabel(right_panel, text="Khi trùng tên:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        ctk.CTkOptionMenu(
            right_panel, variable=self.var_conflict, values=CONFLICT_MODES
        ).grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkLabel(right_panel, text="Số luồng song song:").grid(
            row=row, column=0, sticky="w", padx=8, pady=3
        )
        ctk.CTkOptionMenu(
            right_panel, variable=self.var_workers, values=["1", "2", "3", "4"]
        ).grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        row += 1

        ctk.CTkCheckBox(
            right_panel,
            text="Giữ metadata (tên bài, nghệ sĩ...)",
            variable=self.var_keep_meta,
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 12))

        # ---- Footer Bar ----
        footer = ctk.CTkFrame(self, fg_color="#0f172a", corner_radius=0, height=74)
        footer.grid(row=2, column=0, sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        prog_box = ctk.CTkFrame(footer, fg_color="transparent")
        prog_box.grid(row=0, column=0, sticky="ew", padx=16, pady=12)
        prog_box.grid_columnconfigure(0, weight=1)

        self.lbl_summary = ctk.CTkLabel(
            prog_box,
            text="Sẵn sàng  |  0 tệp trong hàng đợi",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#cbd5e1",
            anchor="w",
        )
        self.lbl_summary.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        self.progress_bar = ctk.CTkProgressBar(prog_box, height=12)
        self.progress_bar.grid(row=1, column=0, sticky="ew")
        self.progress_bar.set(0)

        btn_box = ctk.CTkFrame(footer, fg_color="transparent")
        btn_box.grid(row=0, column=1, padx=(8, 16), pady=12, sticky="e")

        self.btn_stop = ctk.CTkButton(
            btn_box,
            text="Dừng lại",
            width=105,
            height=40,
            fg_color="#dc2626",
            hover_color="#b91c1c",
            state="disabled",
            command=self._stop_conversion,
        )
        self.btn_stop.pack(side="left", padx=(0, 8))

        self.btn_start = ctk.CTkButton(
            btn_box,
            text="Bắt đầu chuyển đổi",
            width=185,
            height=40,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            fg_color="#10b981",
            hover_color="#059669",
            command=self._start_conversion,
        )
        self.btn_start.pack(side="left")

    def _section_label(self, parent, text: str, row: int) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#38bdf8",
            anchor="w",
        ).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(12, 2))

    # ---- Config helpers ----
    def _build_config(self) -> ConversionConfig:
        return ConversionConfig(
            output_format=self.var_format.get().strip().lower(),
            audio_bitrate=self.var_audio_br.get(),
            sample_rate=self.var_sample_rate.get(),
            channels=self.var_channels.get(),
            video_codec=self.var_video_codec.get(),
            video_crf=int(round(self.var_crf.get())),
            video_bitrate=self.var_video_br.get(),
            resolution=self.var_resolution.get(),
            fps=self.var_fps.get(),
            output_mode=self.var_output_mode.get(),
            output_dir=self.var_output_dir.get().strip(),
            subfolder_name=self.var_subfolder.get().strip() or "Converted",
            conflict_mode=self.var_conflict.get(),
            preserve_tree=bool(self.var_preserve_tree.get()),
            workers=int(self.var_workers.get() or "2"),
            keep_metadata=bool(self.var_keep_meta.get()),
        )

    def _apply_preset(self, name: str) -> None:
        p = PRESETS.get(name)
        if not p:
            return
        if "output_format" in p:
            self.var_format.set(p["output_format"])
        if "audio_bitrate" in p:
            self.var_audio_br.set(p["audio_bitrate"])
        if "sample_rate" in p:
            self.var_sample_rate.set(p["sample_rate"])
        if "channels" in p:
            self.var_channels.set(p["channels"])
        if "video_codec" in p:
            self.var_video_codec.set(p["video_codec"])
        if "video_crf" in p:
            self.var_crf.set(int(p["video_crf"]))
            self._on_crf_change(p["video_crf"])
        if "video_bitrate" in p:
            self.var_video_br.set(p["video_bitrate"])
        if "resolution" in p:
            self.var_resolution.set(p["resolution"])
        if "fps" in p:
            self.var_fps.set(p["fps"])
        self._update_controls_state()

    def _on_crf_change(self, val: float) -> None:
        crf = int(round(val))
        if crf <= 20:
            desc = "Rất nét (nặng)"
        elif crf <= 24:
            desc = "Cân bằng"
        elif crf <= 28:
            desc = "Nhẹ"
        else:
            desc = "Siêu nhẹ"
        self.lbl_crf.configure(text=f"Chất lượng (CRF {crf} - {desc}):")

    def _update_controls_state(self) -> None:
        cfg = self._build_config()
        is_audio = cfg.is_audio_output
        vid_state = "disabled" if is_audio else "normal"
        for w in (self.cb_vcodec, self.cb_vbr, self.cb_res, self.cb_fps):
            w.configure(state=vid_state)
        self.slider_crf.configure(
            state="normal" if (not is_audio and cfg.video_bitrate == "Theo CRF") else "disabled"
        )
        # Audio bitrate disable for lossless wav/flac
        ab_state = "disabled" if cfg.output_format in ("wav", "flac") else "normal"
        self.cb_audio_br.configure(state=ab_state)

        custom_out = cfg.output_mode == "custom"
        self.ent_sub.configure(state="disabled" if custom_out else "normal")
        self.ent_outdir.configure(state="normal" if custom_out else "disabled")
        self.btn_outdir.configure(state="normal" if custom_out else "disabled")
        self.chk_tree.configure(state="normal" if custom_out else "disabled")

    # ---- Logging ----
    def _log(self, text: str) -> None:
        def _append():
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", text + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")

        self.after(0, _append)

    def _clear_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")

    def _preview_command(self) -> None:
        cfg = self._build_config()
        sample_src = r"C:\Media\video_mau.mp4"
        if self.item_order:
            sample_src = self.items[self.item_order[0]].src_path
        sample_dst, _ = resolve_output_path(
            sample_src,
            os.path.dirname(sample_src),
            cfg,
        )
        cmd = build_ffmpeg_command(sample_src, sample_dst, cfg, self.ffmpeg_path or "ffmpeg")
        self._log("[LỆNH MẪU] " + " ".join(cmd))

    # ---- Queue management ----
    def _add_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(ALL_MEDIA_EXTENSIONS))
        files = filedialog.askopenfilenames(
            title="Chọn file media để chuyển đổi",
            filetypes=[("Tất cả file media", exts), ("Tất cả tệp", "*.*")],
        )
        if files:
            self._enqueue_paths(list(files))

    def _add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Chọn thư mục chứa file media")
        if folder:
            self._enqueue_paths([folder])

    def _on_drop(self, event) -> None:
        try:
            dropped = list(self.tk.splitlist(event.data))
        except Exception:
            dropped = [event.data]
        if dropped:
            self._enqueue_paths(dropped)

    def _enqueue_paths(self, raw_paths: list[str]) -> None:
        pairs = scan_media_paths(raw_paths)
        if not pairs:
            self._log("Không tìm thấy file media hợp lệ trong đường dẫn đã chọn.")
            return

        added_items: list[QueueItem] = []
        for src, base_root in pairs:
            norm = os.path.normcase(os.path.abspath(src))
            if norm in self._path_set:
                continue
            self._path_set.add(norm)
            self._counter += 1
            iid = f"item_{self._counter}"
            try:
                sz = os.path.getsize(src)
            except OSError:
                sz = 0
            item = QueueItem(
                item_id=iid,
                src_path=src,
                base_root=base_root,
                size_bytes=sz,
                status="Chờ xử lý",
            )
            self.items[iid] = item
            self.item_order.append(iid)
            added_items.append(item)
            idx = len(self.item_order)
            ext = Path(src).suffix.lstrip(".").upper()
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(idx, os.path.basename(src), ext, format_size(sz), "--:--", "--", item.status),
            )

        self._update_summary()
        if added_items:
            self._log(f"Đã thêm {len(added_items)} file vào hàng đợi.")
            # Đọc thời lượng ở luồng nền
            threading.Thread(
                target=self._probe_batch_worker,
                args=(added_items,),
                daemon=True,
            ).start()

    def _probe_batch_worker(self, items: list[QueueItem]) -> None:
        for it in items:
            if it.item_id not in self.items:
                continue
            info = probe_media(it.src_path, self.ffprobe_path)
            it.duration = info.duration
            if info.size_bytes > 0:
                it.size_bytes = info.size_bytes
            self.after(0, lambda i=it: self._refresh_row(i))
        self.after(0, self._update_summary)

    def _refresh_row(self, it: QueueItem) -> None:
        if not self.tree.exists(it.item_id):
            return
        idx = self.item_order.index(it.item_id) + 1 if it.item_id in self.item_order else 0
        ext = Path(it.src_path).suffix.lstrip(".").upper()
        if it.out_size_bytes > 0 and it.size_bytes > 0:
            diff_pct = (1.0 - it.out_size_bytes / it.size_bytes) * 100.0
            sign = "-" if diff_pct >= 0 else "+"
            out_txt = f"{format_size(it.out_size_bytes)} ({sign}{abs(diff_pct):.0f}%)"
        elif it.out_size_bytes > 0:
            out_txt = format_size(it.out_size_bytes)
        else:
            out_txt = "--"
        self.tree.item(
            it.item_id,
            values=(
                idx,
                os.path.basename(it.src_path),
                ext,
                format_size(it.size_bytes),
                format_duration(it.duration),
                out_txt,
                it.status,
            ),
        )

    def _reindex_rows(self) -> None:
        for idx, iid in enumerate(self.item_order, start=1):
            it = self.items.get(iid)
            if it and self.tree.exists(iid):
                vals = list(self.tree.item(iid, "values"))
                vals[0] = idx
                self.tree.item(iid, values=vals)

    def _remove_selected(self) -> None:
        if self._is_running:
            return
        sel = self.tree.selection()
        for iid in sel:
            it = self.items.pop(iid, None)
            if it:
                self._path_set.discard(os.path.normcase(os.path.abspath(it.src_path)))
            if iid in self.item_order:
                self.item_order.remove(iid)
            if self.tree.exists(iid):
                self.tree.delete(iid)
        self._reindex_rows()
        self._update_summary()

    def _clear_all(self) -> None:
        if self._is_running:
            return
        for iid in list(self.item_order):
            if self.tree.exists(iid):
                self.tree.delete(iid)
        self.items.clear()
        self.item_order.clear()
        self._path_set.clear()
        self.progress_bar.set(0)
        self._update_summary()

    def _choose_output_dir(self) -> None:
        folder = filedialog.askdirectory(title="Chọn thư mục xuất file")
        if folder:
            self.var_output_dir.set(folder)

    def _open_output_dir(self) -> None:
        cfg = self._build_config()
        target = ""
        if cfg.output_mode == "custom" and cfg.output_dir:
            target = cfg.output_dir
        elif self._last_output_dir and os.path.isdir(self._last_output_dir):
            target = self._last_output_dir
        elif self.item_order:
            first_src = self.items[self.item_order[0]].src_path
            target = os.path.join(os.path.dirname(first_src), cfg.subfolder_name)
        if target and os.path.isdir(target):
            os.startfile(target)
        else:
            messagebox.showinfo(__app_name__, "Chưa có thư mục kết quả nào để mở.")

    def _open_selected_file_location(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        it = self.items.get(sel[0])
        if not it:
            return
        target = it.dst_path if (it.dst_path and os.path.exists(it.dst_path)) else it.src_path
        if os.path.exists(target):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])

    def _update_summary(self, status_prefix: Optional[str] = None) -> None:
        total = len(self.item_order)
        done = sum(1 for i in self.items.values() if i.status.startswith("Hoàn thành"))
        orig_done = sum(
            i.size_bytes for i in self.items.values() if i.status.startswith("Hoàn thành") and i.out_size_bytes > 0
        )
        new_done = sum(
            i.out_size_bytes for i in self.items.values() if i.status.startswith("Hoàn thành") and i.out_size_bytes > 0
        )
        total_orig = sum(i.size_bytes for i in self.items.values())

        prefix = status_prefix or ("Đang xử lý" if self._is_running else "Sẵn sàng")
        msg = f"{prefix}  |  {done}/{total} tệp hoàn thành  |  Tổng gốc: {format_size(total_orig)}"
        if orig_done > 0 and new_done > 0:
            saved = orig_done - new_done
            pct = (saved / orig_done) * 100.0
            if saved >= 0:
                msg += f"  |  Đã giảm: {format_size(saved)} (-{pct:.1f}%)"
            else:
                msg += f"  |  Tăng: {format_size(-saved)} (+{-pct:.1f}%)"
        self.lbl_summary.configure(text=msg)

    # ---- Conversion ----
    def _register_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self._active_procs.add(proc)

    def _unregister_proc(self, proc: subprocess.Popen) -> None:
        with self._proc_lock:
            self._active_procs.discard(proc)

    def _start_conversion(self) -> None:
        if self._is_running:
            return
        if not self.ffmpeg_path:
            messagebox.showerror(
                __app_name__,
                "Không tìm thấy FFmpeg. Vui lòng cài đặt lại ứng dụng hoặc thêm ffmpeg.exe vào PATH.",
            )
            return
        if not self.item_order:
            messagebox.showwarning(__app_name__, "Vui lòng thêm ít nhất 1 file hoặc thư mục media.")
            return

        cfg = self._build_config()
        if cfg.output_mode == "custom" and not cfg.output_dir:
            messagebox.showwarning(__app_name__, "Vui lòng chọn thư mục đích hoặc chuyển sang chế độ thư mục con.")
            return

        # Reset status
        for iid in self.item_order:
            it = self.items[iid]
            it.status = "Chờ xử lý"
            it.out_size_bytes = 0
            it.dst_path = ""
            self._refresh_row(it)

        self._is_running = True
        self._stop_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.progress_bar.set(0)
        self._log(f"--- Bắt đầu chuyển đổi {len(self.item_order)} tệp sang .{cfg.output_format.upper()} ---")

        snapshot = [self.items[iid] for iid in self.item_order]
        threading.Thread(
            target=self._run_batch,
            args=(snapshot, cfg),
            daemon=True,
        ).start()

    def _stop_conversion(self) -> None:
        if not self._is_running:
            return
        self._stop_event.set()
        self._log("Đang dừng các tiến trình FFmpeg...")
        with self._proc_lock:
            for p in list(self._active_procs):
                try:
                    p.terminate()
                except OSError:
                    pass

    def _run_batch(self, items: list[QueueItem], cfg: ConversionConfig) -> None:
        total = len(items)
        progress_map: dict[str, float] = {it.item_id: 0.0 for it in items}
        prog_lock = threading.Lock()
        ok_count = 0
        skip_count = 0
        err_count = 0

        def _update_overall():
            with prog_lock:
                avg = sum(progress_map.values()) / (total * 100.0) if total else 0.0
            self.after(0, lambda v=avg: self.progress_bar.set(max(0.0, min(1.0, v))))

        def _worker(it: QueueItem) -> str:
            if self._stop_event.is_set():
                it.status = "Đã hủy"
                self.after(0, lambda i=it: self._refresh_row(i))
                return "cancel"

            dst_path, should_skip = resolve_output_path(it.src_path, it.base_root, cfg)
            it.dst_path = dst_path
            if should_skip:
                it.status = "Bỏ qua (đã tồn tại)"
                with prog_lock:
                    progress_map[it.item_id] = 100.0
                self.after(0, lambda i=it: self._refresh_row(i))
                _update_overall()
                return "skip"

            self._last_output_dir = os.path.dirname(dst_path)
            it.status = "Đang xử lý 0%"
            self.after(0, lambda i=it: self._refresh_row(i))

            def _on_prog(pct: float, speed: str) -> None:
                with prog_lock:
                    progress_map[it.item_id] = pct
                sp = f" ({speed})" if speed and speed != "N/A" else ""
                it.status = f"Đang xử lý {pct:.0f}%{sp}"
                self.after(0, lambda i=it: self._refresh_row(i))
                _update_overall()

            ok, msg = run_ffmpeg_job(
                src_path=it.src_path,
                dst_path=dst_path,
                cfg=cfg,
                duration=it.duration,
                ffmpeg_path=self.ffmpeg_path or "ffmpeg",
                stop_event=self._stop_event,
                on_progress=_on_prog,
                on_log=self._log,
                register_proc=self._register_proc,
                unregister_proc=self._unregister_proc,
            )

            if ok:
                try:
                    it.out_size_bytes = os.path.getsize(dst_path)
                except OSError:
                    it.out_size_bytes = 0
                it.status = "Hoàn thành"
                with prog_lock:
                    progress_map[it.item_id] = 100.0
                self.after(0, lambda i=it: self._refresh_row(i))
                self.after(0, self._update_summary)
                _update_overall()
                return "ok"
            elif self._stop_event.is_set():
                it.status = "Đã hủy"
                self.after(0, lambda i=it: self._refresh_row(i))
                return "cancel"
            else:
                it.status = f"Lỗi: {msg[:35]}"
                with prog_lock:
                    progress_map[it.item_id] = 100.0
                self.after(0, lambda i=it: self._refresh_row(i))
                _update_overall()
                return "err"

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, cfg.workers)) as pool:
            futs = [pool.submit(_worker, it) for it in items]
            for fut in concurrent.futures.as_completed(futs):
                res = fut.result()
                if res == "ok":
                    ok_count += 1
                elif res == "skip":
                    skip_count += 1
                elif res == "err":
                    err_count += 1

        def _finish():
            self._is_running = False
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="disabled")
            if self._stop_event.is_set():
                self._update_summary("Đã dừng")
                self._log(f"--- Đã dừng. Hoàn thành: {ok_count}/{total} ---")
            else:
                self.progress_bar.set(1.0)
                self._update_summary("Hoàn tất")
                self._log(
                    f"--- Hoàn tất! Thành công: {ok_count} | Bỏ qua: {skip_count} | Lỗi: {err_count} ---"
                )

        self.after(0, _finish)

    # ---- Auto Updater ----
    def _check_for_updates(self, manual: bool = False) -> None:
        if manual:
            self.btn_check_update.configure(state="disabled", text="Đang kiểm...")

        def _worker() -> None:
            info: Optional[UpdateInfo] = None
            err: Optional[Exception] = None
            try:
                info = check_for_updates(__github_repo__, __version__)
            except Exception as exc:
                err = exc

            def _done() -> None:
                if manual:
                    self.btn_check_update.configure(state="normal", text="Cập nhật")
                if err is not None:
                    if manual:
                        messagebox.showerror(
                            __app_name__,
                            f"Không kiểm tra được bản cập nhật:\n{err}",
                        )
                    return
                if info is not None:
                    self._log(f"[CẬP NHẬT] Đã phát hiện phiên bản mới v{info.version}.")
                    self._show_update_dialog(info)
                elif manual:
                    messagebox.showinfo(
                        __app_name__,
                        f"Bạn đang dùng phiên bản mới nhất (v{__version__}).",
                    )

            self.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _show_update_dialog(self, info: UpdateInfo) -> None:
        if self._update_dialog is not None and self._update_dialog.winfo_exists():
            self._update_dialog.lift()
            return

        win = ctk.CTkToplevel(self)
        self._update_dialog = win
        win.title(f"Cập nhật {__app_name__}")
        win.geometry("500x360")
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        cancel_event = threading.Event()

        ctk.CTkLabel(
            win,
            text=f"Có phiên bản mới: v{info.version}",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color="#38bdf8",
        ).pack(anchor="w", padx=20, pady=(18, 4))

        ctk.CTkLabel(
            win,
            text=f"Phiên bản hiện tại: v{__version__}  →  Mới nhất: v{info.version}",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#cbd5e1",
        ).pack(anchor="w", padx=20, pady=(0, 10))

        notes_box = ctk.CTkTextbox(
            win,
            height=150,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color="#0b1120",
            text_color="#e2e8f0",
        )
        notes_box.pack(fill="x", padx=20, pady=(0, 12))
        notes_box.insert("1.0", info.notes or "Bản cập nhật mới đã sẵn sàng trên GitHub Releases.")
        notes_box.configure(state="disabled")

        lbl_status = ctk.CTkLabel(
            win,
            text=f"Dung lượng tải về: {format_size(info.asset_size)}" if info.asset_size > 0 else "",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#94a3b8",
        )
        lbl_status.pack(anchor="w", padx=20, pady=(0, 4))

        prog = ctk.CTkProgressBar(win, height=10)
        prog.pack(fill="x", padx=20, pady=(0, 14))
        prog.set(0)

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 16))

        def _on_close() -> None:
            cancel_event.set()
            win.destroy()

        btn_later = ctk.CTkButton(
            btn_row,
            text="Để sau",
            width=110,
            fg_color="#334155",
            hover_color="#475569",
            command=_on_close,
        )
        btn_later.pack(side="right", padx=(8, 0))

        def _start_download() -> None:
            if not info.download_url:
                webbrowser.open(info.html_url)
                win.destroy()
                return
            btn_update.configure(state="disabled", text="Đang tải...")
            btn_later.configure(text="Hủy")

            def _dl_worker() -> None:
                try:
                    installer_path = download_update(
                        download_url=info.download_url,
                        filename=info.asset_name or f"MediaBatchStudio_Setup_v{info.version}.exe",
                        expected_size=info.asset_size,
                        cancel_event=cancel_event,
                        on_progress=lambda cur, tot: self.after(
                            0,
                            lambda c=cur, t=tot: (
                                prog.set((c / t) if t > 0 else 0),
                                lbl_status.configure(
                                    text=(
                                        f"Đang tải: {format_size(c)} / {format_size(t)} ({(c / t) * 100:.0f}%)"
                                        if t > 0
                                        else f"Đang tải: {format_size(c)}"
                                    )
                                ),
                            ),
                        ),
                    )
                    self.after(0, lambda p=installer_path: _launch(p))
                except Exception as exc:
                    if not cancel_event.is_set():
                        self.after(
                            0,
                            lambda e=exc: (
                                lbl_status.configure(text=f"Lỗi tải: {e}", text_color="#f87171"),
                                btn_update.configure(state="normal", text="Thử lại"),
                                btn_later.configure(text="Đóng"),
                            ),
                        )

            def _launch(path: str) -> None:
                try:
                    lbl_status.configure(text="Đang mở trình cài đặt...")
                    launch_installer(path)
                    win.destroy()
                    self.destroy()
                except Exception as exc:
                    messagebox.showerror(__app_name__, f"Không mở được bộ cài đặt:\n{exc}")

            threading.Thread(target=_dl_worker, daemon=True).start()

        btn_update = ctk.CTkButton(
            btn_row,
            text="Cập nhật ngay" if info.download_url else "Mở trang tải",
            width=140,
            fg_color="#10b981",
            hover_color="#059669",
            command=_start_download,
        )
        btn_update.pack(side="right")

        win.protocol("WM_DELETE_WINDOW", _on_close)
