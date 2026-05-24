"""相册清单接口。"""

from __future__ import annotations

from dataclasses import dataclass

from qzone_common import calculate_g_tk, get_jsonp, get_uin, parse_cookie, request_t


ALBUM_LIST_URL = "https://user.qzone.qq.com/proxy/domain/photo.qzone.qq.com/fcgi-bin/fcg_list_album_v3"


@dataclass(frozen=True)
class Album:
    album_id: str
    name: str
    photo_count: int
    pic_key: str = ""
    shoot_time: str = ""
    sort_order: str = "1"


def fetch_album_list(cookie: str) -> list[Album]:
    cookie_values = parse_cookie(cookie)
    uin = get_uin(cookie_values)
    g_tk = calculate_g_tk(cookie_values)
    payload = get_jsonp(cookie, ALBUM_LIST_URL, build_album_list_params(uin, g_tk), "相册清单接口")
    albums = parse_album_list_payload(payload)
    if not albums:
        raise ValueError("接口返回成功，但没有解析到相册列表。")
    return albums


def parse_album_list_payload(payload: dict) -> list[Album]:
    items = payload.get("data", {}).get("albumListModeSort", [])
    albums: list[Album] = []

    for index, item in enumerate(items, start=1):
        album_id = str(item.get("id") or item.get("albumId") or "")
        if not album_id:
            continue
        albums.append(
            Album(
                album_id=album_id,
                name=str(item.get("name") or item.get("albumName") or f"未命名相册 {index}"),
                photo_count=to_int(item.get("total") or item.get("num") or item.get("photoCount")),
                pic_key=str(item.get("picKey") or item.get("lloc") or item.get("sloc") or ""),
                shoot_time=str(item.get("shootTime") or item.get("uploadTime") or ""),
                sort_order=album_sort_order(item),
            )
        )
    return albums


def album_sort_order(item: dict) -> str:
    sort_order = item.get("sortOrder") or item.get("sort_order")
    if sort_order not in (None, ""):
        return str(sort_order)

    viewtype = to_int(item.get("viewtype"))
    if viewtype > 0:
        return str(viewtype)
    return "1"


def build_album_list_params(uin: str, g_tk: str) -> list[tuple[str, str]]:
    return [
        ("g_tk", g_tk),
        ("t", request_t()),
        ("hostUin", uin),
        ("uin", uin),
        ("appid", "4"),
        ("inCharset", "utf-8"),
        ("outCharset", "utf-8"),
        ("source", "qzone"),
        ("plat", "qzone"),
        ("format", "jsonp"),
        ("notice", "0"),
        ("filter", "1"),
        ("handset", "4"),
        ("pageNumModeSort", "40"),
        ("pageNumModeClass", "15"),
        ("needUserInfo", "1"),
        ("idcNum", "4"),
        ("callbackFun", "shine0"),
    ]


def to_int(value: object) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0
