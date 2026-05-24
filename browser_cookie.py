"""从浏览器获取 QQ 空间 Cookie。"""

from __future__ import annotations

import time
from pathlib import Path


QZONE_URL = "https://user.qzone.qq.com/"
QZONE_COOKIE_URLS = [
    "https://user.qzone.qq.com/",
    "https://qzone.qq.com/",
    "https://photo.qzone.qq.com/",
]
PROFILE_DIR = Path.home() / ".qphoto" / "qzone_browser_profile"


def fetch_qzone_cookie(timeout_seconds: int = 180) -> str:
    """打开 QQ 空间浏览器窗口，等待并读取登录 Cookie。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ValueError(
            "当前环境未安装 playwright。请先执行：\n"
            "conda run -n default python -m pip install playwright"
        ) from exc

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        context = launch_browser_context(playwright)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(QZONE_URL, wait_until="domcontentloaded", timeout=30000)
            cookie = wait_for_login_cookie(context, timeout_seconds)
            if cookie:
                return cookie
            raise ValueError("未获取到登录 Cookie。请在打开的浏览器中登录 QQ 空间后，再点击“获取 Cookie”。")
        finally:
            context.close()


def launch_browser_context(playwright: object) -> object:
    for channel in ("chrome", "msedge", ""):
        try:
            return playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                viewport={"width": 1280, "height": 860},
                **browser_channel_option(channel),
            )
        except Exception:
            continue
    raise ValueError("无法启动浏览器。请安装 Chrome 或 Edge 后重试。")


def browser_channel_option(channel: str) -> dict:
    if not channel:
        return {}
    return {"channel": channel}


def wait_for_login_cookie(context: object, timeout_seconds: int) -> str:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        cookie = format_cookie_header(context.cookies(QZONE_COOKIE_URLS))
        if has_login_cookie(cookie):
            return cookie
        time.sleep(1)
    return ""


def format_cookie_header(cookies: list[dict]) -> str:
    values: dict[str, str] = {}
    for cookie in cookies:
        name = str(cookie.get("name") or "").strip()
        if not name:
            continue
        values[name] = str(cookie.get("value") or "")
    return "; ".join(f"{name}={value}" for name, value in values.items())


def has_login_cookie(cookie: str) -> bool:
    values: dict[str, str] = {}
    for item in cookie.split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        values[key.strip()] = value.strip()

    has_uin = bool(values.get("uin") or values.get("p_uin") or values.get("ptui_loginuin"))
    has_key = bool(values.get("p_skey") or values.get("skey"))
    return has_uin and has_key
