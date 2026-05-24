"""照片列表临时缓存。"""

from __future__ import annotations

import json
from pathlib import Path

from api.album_list_api import Album
from api.photo_list_api import Photo, normalize_photo_names


TMP_DIR = Path(__file__).resolve().parent / "tmp"


def album_cache_path(album: Album) -> Path:
    return TMP_DIR / f"{safe_cache_name(album.album_id)}.json"


def save_album_cache(album: Album, payloads: list[dict], photos: list[Photo], total: int) -> Path:
    TMP_DIR.mkdir(exist_ok=True)
    path = album_cache_path(album)
    content = {
        "album": {
            "id": album.album_id,
            "name": album.name,
            "total": album.photo_count,
        },
        "loaded": len(photos),
        "total": total,
        "payloads": payloads,
        "photos": [photo.raw for photo in photos],
    }
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_album_cache(album: Album) -> dict:
    path = album_cache_path(album)
    if not path.exists():
        raise ValueError(f"未找到相册缓存，请先点击相册完成加载：{path}")
    return json.loads(path.read_text(encoding="utf-8"))


def photos_from_cache(album: Album, start: int = 0, limit: int | None = None) -> list[Photo]:
    content = load_album_cache(album)
    items = content.get("photos", [])
    end = None if limit is None else start + limit
    sliced_items = items[start:end]
    photos = [Photo.from_raw(item, index) for index, item in enumerate(sliced_items, start=start + 1)]
    return normalize_photo_names(photos)


def photo_count_from_cache(album: Album) -> int:
    content = load_album_cache(album)
    return int(content.get("loaded") or len(content.get("photos", [])))


def safe_cache_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in "-_" else "_" for char in value)
