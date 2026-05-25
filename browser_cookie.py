"""从浏览器获取 QQ 空间 Cookie。"""

from __future__ import annotations

import subprocess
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
            "python -m pip install playwright"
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
    errors: list[str] = []
    for channel in ("chrome", "msedge", ""):
        try:
            return playwright.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=False,
                viewport={"width": 1280, "height": 860},
                **browser_channel_option(channel),
            )
        except Exception as exc:
            errors.append(f"{channel or 'chromium'}: {exc}")

    try:
        install_playwright_chromium()
        return playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            viewport={"width": 1280, "height": 860},
        )
    except Exception as exc:
        errors.append(f"install chromium: {exc}")
        detail = "\n".join(errors[-3:])
        raise ValueError(
            "无法启动本机浏览器，也无法自动安装 Chromium。请检查网络后重试，或安装 Chrome/Edge。\n"
            f"{detail}"
        ) from exc


def install_playwright_chromium() -> None:
    try:
        from playwright._impl._driver import compute_driver_executable, get_driver_env
    except ImportError as exc:
        raise ValueError("当前环境无法调用 Playwright 安装程序。") from exc

    driver_executable, driver_cli = compute_driver_executable()
    try:
        completed = subprocess.run(
            [driver_executable, driver_cli, "install", "chromium"],
            env=get_driver_env(),
            capture_output=True,
            text=True,
            timeout=600,
        )
    except OSError as exc:
        raise ValueError(f"启动 Playwright 安装程序失败：{exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("自动安装 Chromium 超时。") from exc

    if completed.returncode != 0:
        output = (completed.stderr or completed.stdout or "").strip()
        if len(output) > 1000:
            output = output[-1000:]
        raise ValueError(f"自动安装 Chromium 失败：{output or completed.returncode}")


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
