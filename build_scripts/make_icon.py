"""Tạo icon .ico đa kích thước cho MediaBatch Studio bằng Pillow."""

from pathlib import Path
from PIL import Image, ImageDraw


def generate_icon(output_path: str) -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Nền bo góc xanh navy hiện đại
    pad = 24
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=104,
        fill=(22, 33, 62, 255),
        outline=(59, 130, 246, 255),
        width=10,
    )

    # Vòng tròn chuyển đổi (gradient giả lập bằng 2 cung đối nhau)
    cx, cy = size // 2, size // 2
    r = 148
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.arc(bbox, start=205, end=350, fill=(56, 189, 248, 255), width=28)
    draw.arc(bbox, start=25, end=170, fill=(16, 185, 129, 255), width=28)

    # Mũi tên trên (cyan)
    draw.polygon([(cx + 148, cy - 18), (cx + 116, cy - 68), (cx + 178, cy - 58)], fill=(56, 189, 248, 255))
    # Mũi tên dưới (emerald)
    draw.polygon([(cx - 148, cy + 18), (cx - 116, cy + 68), (cx - 178, cy + 58)], fill=(16, 185, 129, 255))

    # Nút Play ở tâm
    play_pts = [(cx - 42, cy - 66), (cx - 42, cy + 66), (cx + 68, cy)]
    draw.polygon(play_pts, fill=(248, 250, 252, 255))

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        str(out),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Icon saved: {out}")


if __name__ == "__main__":
    generate_icon(r"C:\Users\Admin\MediaBatchStudio\assets\app.ico")
