"""QQ 空间接口共用工具。"""

from __future__ import annotations

import json
import random
import re

import requests


DEFAULT_TIMEOUT_SECONDS = 15
USER_AGENT = "PostmanRuntime-ApipostRuntime/1.1.0"


def request_t() -> str:
    return str(random.randint(100000000, 999999999))


def clean_cookie(cookie: str) -> str:
    return " ".join(cookie.replace("\r", " ").replace("\n", " ").split())


def parse_cookie(cookie: str) -> dict[str, str]:
    cookie = clean_cookie(cookie)
    if not cookie:
        raise ValueError("请先填写 QQ 空间 Cookie。")

    values: dict[str, str] = {}
    for item in cookie.split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def get_uin(cookie_values: dict[str, str]) -> str:
    uin = cookie_values.get("uin") or cookie_values.get("p_uin") or cookie_values.get("ptui_loginuin") or ""
    if uin.startswith("o") and uin[1:].isdigit():
        uin = str(int(uin[1:]))
    if not uin:
        raise ValueError("Cookie 中缺少 uin/p_uin/ptui_loginuin。")
    return uin


def calculate_g_tk(cookie_values: dict[str, str]) -> str:
    skey = cookie_values.get("p_skey") or cookie_values.get("skey") or ""
    if not skey:
        raise ValueError("Cookie 中缺少 p_skey/skey，无法计算 g_tk。")

    value = 5381
    for char in skey:
        value += (value << 5) + ord(char)
    return str(value & 0x7FFFFFFF)


def get_jsonp(cookie: str, url: str, params: list[tuple[str, str]], api_name: str) -> dict:
    cookie = clean_cookie(cookie)
    headers = {
        "Cookie": cookie,
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate, br",
        "User-Agent": USER_AGENT,
        "Connection": "keep-alive",
    }

    try:
        response = requests.request(
            "GET",
            url,
            data="",
            headers=headers,
            params=params,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise ValueError(f"{api_name}请求失败：{exc}") from exc

    if response.status_code >= 400:
        raise ValueError(f"{api_name} HTTP {response.status_code}，请求地址：{response.url}")

    try:
        payload = parse_jsonp(response.text)
        check_api_code(payload, api_name)
    except ValueError:
        raise

    return payload


def check_api_code(payload: dict, api_name: str) -> None:
    code = payload.get("code")
    if code in (None, 0, "0"):
        return

    subcode = payload.get("subcode", "")
    message = payload.get("message") or payload.get("tips") or "未知错误"
    raise ValueError(f"{api_name}业务错误：code={code}，subcode={subcode}，message={message}")


def parse_jsonp(text: str) -> dict:
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)

    match = re.search(r"^[\w$.]+\((.*)\)\s*;?\s*$", text, re.DOTALL)
    if not match:
        raise ValueError("接口返回不是有效 JSON/JSONP。")
    return json.loads(match.group(1))
