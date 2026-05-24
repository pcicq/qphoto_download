"""相片列表接口。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from api.album_list_api import Album
from qzone_common import calculate_g_tk, get_jsonp, get_uin, parse_cookie, request_t


PHOTO_LIST_URL = "https://user.qzone.qq.com/proxy/domain/photo.qzone.qq.com/fcgi-bin/cgi_list_photo"
FLOATVIEW_PHOTO_LIST_URL = (
    "https://user.qzone.qq.com/proxy/domain/photo.qzone.qq.com/fcgi-bin/cgi_floatview_photo_list_v2"
)
PHOTO_LIST_PAGE_NUM = 9999
FLOATVIEW_ALL_NUM = 9999
FLOATVIEW_WINDOW_STEP = 200
FLOATVIEW_SINGLE_RETRY_LIMIT = 30
DATE_NAME_PATTERN = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")


@dataclass(frozen=True)
class Photo:
    photo_id: str
    name: str
    url: str
    raw: dict = field(default_factory=dict)

    @classmethod
    def from_raw(cls, item: dict, index: int) -> "Photo":
        photo_id = str(item.get("lloc") or item.get("picKey") or item.get("sloc") or item.get("id") or index)
        video_info = item.get("video_info") or {}
        if item.get("is_video"):
            url = str(video_info.get("download_url") or video_info.get("video_url") or "")
        else:
            url = str(
                item.get("origin_url")
                or item.get("origin")
                or item.get("raw")
                or item.get("url")
                or item.get("pre")
                or ""
            )
        name = str(item.get("name") or item.get("desc") or f"{photo_id}.jpg")
        return cls(photo_id=photo_id, name=name, url=url, raw=item)

    @property
    def is_video(self) -> bool:
        return bool(self.raw.get("is_video"))

    @property
    def is_downloadable(self) -> bool:
        return bool(self.url)


@dataclass(frozen=True)
class PhotoListResult:
    photos: list[Photo]
    total: int
    payloads: list[dict] = field(default_factory=list)


def fetch_album_photos(cookie: str, album: Album, page_num: int = PHOTO_LIST_PAGE_NUM) -> PhotoListResult:
    list_result = fetch_album_photo_list(cookie, album, page_num=page_num)
    if not list_result.photos:
        return list_result

    detail_result = fetch_floatview_detail_photos(cookie, album, list_result.photos)
    payloads = [*list_result.payloads, *detail_result.payloads]
    total = list_result.total or album.photo_count
    return PhotoListResult(photos=normalize_photo_names(detail_result.photos), total=total, payloads=payloads)


def fetch_album_photo_list(cookie: str, album: Album, page_num: int = PHOTO_LIST_PAGE_NUM) -> PhotoListResult:
    payloads: list[dict] = []
    photos: list[Photo] = []
    total = album.photo_count
    page_start = 0

    while True:
        result = _fetch_photo_list_result(cookie, album.album_id, page_start=page_start, page_num=page_num)
        payloads.extend(result.payloads)
        photos.extend(result.photos)
        total = result.total or total

        if not result.photos or len(photos) >= total:
            break
        page_start += len(result.photos)

    return PhotoListResult(photos=photos, total=total, payloads=payloads)


def fetch_floatview_detail_photos(cookie: str, album: Album, source_photos: list[Photo]) -> PhotoListResult:
    payloads: list[dict] = []
    detail_photos: dict[str, Photo] = {}
    source_photos_by_key = {photo_key(photo): photo for photo in source_photos if photo_key(photo)}

    first_result = fetch_floatview_safely(
        cookie,
        album,
        source_photos[-1],
        offset=0,
        page_num=FLOATVIEW_ALL_NUM,
        prev_num=0,
        post_num=FLOATVIEW_ALL_NUM,
    )
    payloads.extend(first_result.payloads)
    collect_detail_photos(detail_photos, source_photos_by_key, first_result.photos)

    if len(detail_photos) < len(source_photos):
        for offset in range(0, len(source_photos), FLOATVIEW_WINDOW_STEP):
            source_index = source_index_from_floatview_offset(source_photos, offset)
            result = fetch_floatview_safely(
                cookie,
                album,
                source_photos[source_index],
                offset=offset,
                page_num=FLOATVIEW_WINDOW_STEP,
                prev_num=0,
                post_num=FLOATVIEW_WINDOW_STEP,
            )
            payloads.extend(result.payloads)
            collect_detail_photos(detail_photos, source_photos_by_key, result.photos)
            if len(detail_photos) >= len(source_photos):
                break

    if len(detail_photos) < len(source_photos):
        missing_indexes = missing_source_indexes(source_photos, detail_photos)[:FLOATVIEW_SINGLE_RETRY_LIMIT]
        for source_index in missing_indexes:
            result = fetch_floatview_safely(
                cookie,
                album,
                source_photos[source_index],
                offset=floatview_offset_from_source_index(source_photos, source_index),
                page_num=1,
                prev_num=0,
                post_num=0,
            )
            payloads.extend(result.payloads)
            collect_detail_photos(detail_photos, source_photos_by_key, result.photos)

    photos = [detail_photos.get(photo_key(source_photo), source_photo) for source_photo in source_photos]
    return PhotoListResult(photos=photos, total=len(photos), payloads=payloads)


def fetch_floatview_safely(
    cookie: str,
    album: Album,
    source_photo: Photo,
    offset: int,
    page_num: int,
    prev_num: int,
    post_num: int,
) -> PhotoListResult:
    try:
        return _fetch_floatview_result(
            cookie,
            album,
            source_photo,
            offset=offset,
            page_num=page_num,
            prev_num=prev_num,
            post_num=post_num,
        )
    except ValueError:
        return PhotoListResult(photos=[], total=0, payloads=[])


def _fetch_photo_list_result(
    cookie: str,
    topic_id: str,
    page_start: int = 0,
    page_num: int = PHOTO_LIST_PAGE_NUM,
) -> PhotoListResult:
    cookie_values = parse_cookie(cookie)
    uin = get_uin(cookie_values)
    g_tk = calculate_g_tk(cookie_values)
    payload = get_jsonp(
        cookie,
        PHOTO_LIST_URL,
        build_photo_list_params(uin, g_tk, topic_id, page_start=page_start, page_num=page_num),
        "相片列表接口",
    )
    result = parse_photo_list_result(payload)
    return PhotoListResult(photos=result.photos, total=result.total, payloads=[payload])


def _fetch_floatview_result(
    cookie: str,
    album: Album,
    source_photo: Photo,
    offset: int,
    page_num: int,
    prev_num: int,
    post_num: int,
) -> PhotoListResult:
    cookie_values = parse_cookie(cookie)
    uin = get_uin(cookie_values)
    g_tk = calculate_g_tk(cookie_values)
    pic_key = photo_key(source_photo)
    if not pic_key:
        return PhotoListResult(photos=[source_photo], total=0, payloads=[])

    payload = get_jsonp(
        cookie,
        FLOATVIEW_PHOTO_LIST_URL,
        build_floatview_photo_list_params(
            uin,
            g_tk,
            album.album_id,
            pic_key,
            offset=offset,
            page_num=page_num,
            prev_num=prev_num,
            post_num=post_num,
            sort_order=album.sort_order,
        ),
        "相片详情接口",
    )
    result = parse_floatview_photo_list_result(payload)
    return PhotoListResult(photos=result.photos, total=result.total, payloads=[payload])


def parse_photo_list_result(payload: dict) -> PhotoListResult:
    data = payload.get("data", {})
    items = data.get("photoList") or data.get("photos") or []
    photos: list[Photo] = []

    for index, item in enumerate(items, start=1):
        photo = Photo.from_raw(item, index)
        photos.append(photo)
    total = to_int(data.get("totalInAlbum") or data.get("picTotal") or data.get("total"))
    return PhotoListResult(photos=photos, total=total)


def parse_floatview_photo_list_result(payload: dict) -> PhotoListResult:
    data = payload.get("data", {})
    items = data.get("photos") or data.get("photoList") or []
    photos = [Photo.from_raw(item, index) for index, item in enumerate(items, start=1)]
    total = to_int(data.get("picTotal") or data.get("totalInAlbum") or data.get("total"))
    return PhotoListResult(photos=photos, total=total)


def build_photo_list_params(
    uin: str,
    g_tk: str,
    topic_id: str,
    page_start: int = 0,
    page_num: int = PHOTO_LIST_PAGE_NUM,
) -> list[tuple[str, str]]:
    return [
        ("g_tk", g_tk),
        ("callback", "shine0_Callback"),
        ("t", request_t()),
        ("mode", "0"),
        ("idcNum", "4"),
        ("hostUin", uin),
        ("topicId", topic_id),
        ("noTopic", "0"),
        ("uin", uin),
        ("pageStart", str(page_start)),
        ("pageNum", str(page_num)),
        ("skipCmtCount", "0"),
        ("singleurl", "1"),
        ("batchId", ""),
        ("notice", "0"),
        ("appid", "4"),
        ("inCharset", "utf-8"),
        ("outCharset", "utf-8"),
        ("source", "qzone"),
        ("plat", "qzone"),
        ("outstyle", "json"),
        ("format", "jsonp"),
        ("json_esc", "1"),
        ("question", ""),
        ("answer", ""),
        ("callbackFun", "viewer"),
    ]


def build_floatview_photo_list_params(
    uin: str,
    g_tk: str,
    topic_id: str,
    pic_key: str,
    offset: int,
    page_num: int,
    prev_num: int,
    post_num: int,
    sort_order: str,
) -> list[tuple[str, str]]:
    return [
        ("g_tk", g_tk),
        ("t", request_t()),
        ("topicId", topic_id),
        ("picKey", pic_key),
        ("shootTime", ""),
        ("cmtOrder", "1"),
        ("fupdate", "1"),
        ("plat", "qzone"),
        ("source", "qzone"),
        ("cmtNum", "10"),
        ("likeNum", "5"),
        ("inCharset", "utf-8"),
        ("outCharset", "utf-8"),
        ("callbackFun", "viewer"),
        ("offset", str(offset)),
        ("number", str(page_num)),
        ("uin", uin),
        ("hostUin", uin),
        ("appid", "4"),
        ("isFirst", "1" if offset == 0 else ""),
        ("sortOrder", sort_order or "1"),
        ("showMode", "1"),
        ("need_private_comment", "1"),
        ("prevNum", str(prev_num)),
        ("postNum", str(post_num)),
    ]


def collect_detail_photos(
    collected_photos: dict[str, Photo],
    source_photos_by_key: dict[str, Photo],
    new_photos: list[Photo],
) -> None:
    for detail_photo in new_photos:
        key = photo_key(detail_photo)
        if not key or key in collected_photos:
            continue
        source_photo = source_photos_by_key.get(key)
        collected_photos[key] = merge_detail_photo(detail_photo, source_photo)


def merge_detail_photo(detail_photo: Photo, source_photo: Photo | None) -> Photo:
    if source_photo is None:
        return detail_photo

    raw = {**source_photo.raw, **detail_photo.raw}
    if "exif" not in detail_photo.raw and "exif" in source_photo.raw:
        raw["exif"] = source_photo.raw["exif"]
    return Photo.from_raw(raw, 0)


def missing_source_indexes(source_photos: list[Photo], detail_photos: dict[str, Photo]) -> list[int]:
    indexes: list[int] = []
    for index, source_photo in enumerate(source_photos):
        key = photo_key(source_photo)
        if key and key not in detail_photos:
            indexes.append(index)
    return indexes


def source_index_from_floatview_offset(source_photos: list[Photo], offset: int) -> int:
    return max(0, len(source_photos) - 1 - offset)


def floatview_offset_from_source_index(source_photos: list[Photo], source_index: int) -> int:
    return max(0, len(source_photos) - 1 - source_index)


def photo_key(photo: Photo) -> str:
    return str(
        photo.raw.get("picKey")
        or photo.raw.get("lloc")
        or photo.raw.get("sloc")
        or photo.photo_id
        or ""
    )


def normalize_photo_names(photos: list[Photo]) -> list[Photo]:
    used_names: set[str] = set()
    normalized_photos: list[Photo] = []

    for photo in photos:
        base_name = normalized_photo_base_name(photo)
        name = unique_photo_name(base_name, used_names)
        raw = {**photo.raw, "name": name}
        normalized_photos.append(Photo(photo_id=photo.photo_id, name=name, url=photo.url, raw=raw))

    return normalized_photos


def normalized_photo_base_name(photo: Photo) -> str:
    name = photo.name.strip()
    if DATE_NAME_PATTERN.fullmatch(name):
        return compact_date_photo_name(name, photo)
    return name or photo_key(photo) or photo.photo_id or "未命名"


def compact_date_photo_name(date_name: str, photo: Photo) -> str:
    key = photo_key(photo) or photo.photo_id
    if not key:
        return date_name
    digest = hashlib.sha1(key.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"{date_name}-{digest}"


def unique_photo_name(base_name: str, used_names: set[str]) -> str:
    if base_name not in used_names:
        used_names.add(base_name)
        return base_name

    for index in range(1, 10000):
        candidate = f"{base_name}-{index}"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate
    raise ValueError(f"无法生成唯一文件名：{base_name}")


def to_int(value: object) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
