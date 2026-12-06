"""Validate that bytes/files are a real, plausible JPEG (no Qt needed)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

MIN_BYTES = 6 * 1024        # XMage treats smaller files as broken (MIN_FILE_SIZE_OF_GOOD_IMAGE)
MIN_DIM = 200
SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def jpeg_size(data: bytes) -> Optional[tuple]:
    """(width, height) from the first SOF marker, or None if the structure is invalid."""
    if data[:3] != b"\xff\xd8\xff":
        return None
    i, n = 2, len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0x01, 0xD8) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        if m == 0xD9:
            return None
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        if m in SOF:
            if i + 9 > n:
                return None
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return (w, h)
        i += 2 + seg
    return None


def validate_jpeg_bytes(data: bytes) -> Optional[str]:
    """Return an error message, or None when the data looks like a valid JPEG."""
    if not data:
        return "empty file"
    if data[:1] == b"<" or data[:5].lower() in (b"<!doc", b"<html"):
        return "file is an HTML page, not an image"
    if data[:3] != b"\xff\xd8\xff":
        return "not a JPEG (bad signature)"
    if len(data) < MIN_BYTES:
        return f"too small ({len(data)} bytes; XMage treats < {MIN_BYTES} as broken)"
    if b"\xff\xd9" not in data[-64:]:
        return "JPEG is truncated (no end marker)"
    size = jpeg_size(data)
    if not size:
        return "JPEG structure is invalid"
    if size[0] < MIN_DIM or size[1] < MIN_DIM:
        return f"image dimensions too small ({size[0]}x{size[1]})"
    return None


def validate_jpeg_file(path: Path) -> Optional[str]:
    try:
        return validate_jpeg_bytes(Path(path).read_bytes())
    except OSError as e:
        return f"cannot read file: {e.strerror or e}"
