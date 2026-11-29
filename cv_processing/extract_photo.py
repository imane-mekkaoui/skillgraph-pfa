"""Photo intégrée à un CV. Aucune image n'est inventée si le fichier n'en contient pas."""

from __future__ import annotations

import base64
from pathlib import Path
from zipfile import ZipFile

MAX_BYTES = 1_500_000
MIN_SIDE = 80


def _data_url(raw: bytes, ext: str) -> str:
    kind = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext.lower().lstrip("."), "")
    if not kind or not raw or len(raw) > MAX_BYTES:
        return ""
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:image/{kind};base64,{encoded}"


def _from_docx(path: Path) -> str:
    try:
        with ZipFile(path) as archive:
            names = [
                name
                for name in archive.namelist()
                if name.startswith("word/media/") and name.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
            ]
            names.sort(key=lambda name: archive.getinfo(name).file_size, reverse=True)
            for name in names:
                info = archive.getinfo(name)
                if info.file_size < 4000 or info.file_size > MAX_BYTES:
                    continue
                ext = name.rsplit(".", 1)[-1]
                return _data_url(archive.read(name), ext)
    except Exception:
        return ""
    return ""


def _from_pdf(path: Path) -> str:
    try:
        import pymupdf
    except ImportError:
        return ""
    best = b""
    best_area = 0
    best_ext = ""
    try:
        document = pymupdf.open(path)
    except Exception:
        return ""
    for page in document:
        for image in page.get_images(full=True):
            try:
                info = document.extract_image(image[0])
            except Exception:
                continue
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            raw = info.get("image") or b""
            if min(width, height) < MIN_SIDE or len(raw) > MAX_BYTES:
                continue
            area = width * height
            if area > best_area:
                best = raw
                best_area = area
                best_ext = info.get("ext") or ""
    document.close()
    return _data_url(best, best_ext)


def extract_photo(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _from_docx(path)
    if suffix == ".pdf":
        return _from_pdf(path)
    return ""
