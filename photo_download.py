"""照片下载。"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

import requests

from api.album_list_api import Album
from api.photo_list_api import Photo
from qzone_common import DEFAULT_TIMEOUT_SECONDS, USER_AGENT, clean_cookie, get_uin, parse_cookie


ProgressCallback = Callable[[int, int, str], None]


def album_download_dir(base_dir: Path, uin: str, album: Album) -> Path:
    return base_dir / safe_name(uin) / safe_name(album.name)


def download_photos(
    cookie: str,
    album: Album,
    photos: list[Photo],
    base_dir: Path = Path("."),
    progress_callback: ProgressCallback | None = None,
) -> list[Path]:
    uin = get_uin(parse_cookie(cookie))
    target_dir = album_download_dir(base_dir, uin, album)
    target_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []
    downloadable_photos = [photo for photo in photos if photo.is_downloadable]
    progress = tqdm_progress(downloadable_photos)
    for index, photo in enumerate(downloadable_photos, start=1):
        notify_progress(progress_callback, index, len(downloadable_photos), photo.name)
        saved_paths.append(download_photo(cookie, photo, target_dir))
        if progress is not None:
            progress.update(1)
    if progress is not None:
        progress.close()

    return saved_paths


def download_photo(cookie: str, photo: Photo, target_dir: Path) -> Path:
    if not photo.url:
        raise ValueError(f"媒体“{photo.name}”缺少真实下载地址。")

    suffix = media_suffix(photo)
    filename = safe_name(photo.name) + suffix
    path = unique_path(target_dir / filename)
    headers = {
        "Cookie": clean_cookie(cookie),
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
    }
    try:
        with requests.get(photo.url, headers=headers, timeout=DEFAULT_TIMEOUT_SECONDS, stream=True) as response:
            response.raise_for_status()
            write_response_content(response, path)
    except requests.RequestException as exc:
        raise ValueError(f"媒体下载失败：{exc}") from exc

    if not photo.is_video:
        write_photo_exif(path, photo)
    return path


def write_response_content(response: requests.Response, path: Path) -> int:
    bytes_count = 0
    with path.open("wb") as file:
        for chunk in response.iter_content(chunk_size=1024 * 256):
            if not chunk:
                continue
            file.write(chunk)
            bytes_count += len(chunk)
    return bytes_count


def notify_progress(callback: ProgressCallback | None, current: int, total: int, name: str) -> None:
    if callback is not None:
        callback(current, total, name)


def tqdm_progress(photos: list[Photo]) -> object | None:
    if importlib.util.find_spec("tqdm") is None:
        return None

    from tqdm import tqdm

    return tqdm(total=len(photos), desc="下载进度", unit="个")


def media_suffix(photo: Photo) -> str:
    suffix = Path(urlsplit(photo.url).path).suffix
    if suffix:
        return suffix
    if photo.is_video:
        return ".mp4"
    return ".jpg"


def write_photo_exif(path: Path, photo: Photo) -> None:
    if importlib.util.find_spec("piexif") is None:
        return

    import piexif

    exif_dict = build_exif_dict(photo.raw)
    if not any(exif_dict.values()):
        return

    try:
        exif_bytes = piexif.dump(exif_dict)
        piexif.insert(exif_bytes, str(path))
    except Exception:
        return


def build_exif_dict(raw: dict) -> dict:
    if importlib.util.find_spec("piexif") is None:
        return {}

    import piexif

    zeroth: dict[int, object] = {}
    exif: dict[int, object] = {}

    description = raw.get("desc") or raw.get("name") or ""
    if description:
        zeroth[piexif.ImageIFD.ImageDescription] = encode_exif_text(str(description))

    camera = raw.get("cameratype") or ""
    exif_info = raw.get("exif") or {}
    make = exif_info.get("make") or ""
    model = exif_info.get("model") or camera
    if make:
        zeroth[piexif.ImageIFD.Make] = encode_exif_text(str(make))
    if model:
        zeroth[piexif.ImageIFD.Model] = encode_exif_text(str(model))

    shot_time = normalize_exif_datetime(
        exif_info.get("originalTime") or raw.get("rawshoottime") or raw.get("uploadtime") or raw.get("shoottime")
    )
    if shot_time:
        zeroth[piexif.ImageIFD.DateTime] = encode_exif_text(shot_time)
        exif[piexif.ExifIFD.DateTimeOriginal] = encode_exif_text(shot_time)
        exif[piexif.ExifIFD.DateTimeDigitized] = encode_exif_text(shot_time)

    return {"0th": zeroth, "Exif": exif, "GPS": {}, "1st": {}, "thumbnail": None}


def encode_exif_text(value: str) -> bytes:
    return value.encode("utf-8", errors="ignore")


def normalize_exif_datetime(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.search(r"(\d{4})[-:/](\d{1,2})[-:/](\d{1,2})(?:\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?", text)
    if not match:
        return ""

    year, month, day, hour, minute, second = match.groups()
    return f"{int(year):04d}:{int(month):02d}:{int(day):02d} {int(hour or 0):02d}:{int(minute or 0):02d}:{int(second or 0):02d}"


def safe_name(value: str) -> str:
    value = value.strip() or "未命名"
    value = re.sub(r'[<>:"/\\|?*]+', "_", value)
    return "".join("_" if ord(char) < 32 else char for char in value)


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    for index in range(1, 10000):
        candidate = path.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise ValueError(f"无法生成唯一文件名：{path}")
