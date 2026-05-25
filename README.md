# qphoto_download

QQ 空间相册照片/视频下载工具，提供 Tkinter 图形界面，可读取 QQ 空间相册列表、加载相册内媒体文件，并将选中的照片或视频批量保存到本地。

> 本项目仅用于备份本人有权访问的 QQ 空间相册内容。Cookie 属于敏感凭据，请勿提交、截图或分享给他人。

## 功能特性

- 图形界面操作，无需手动调用接口。
- 支持自动打开浏览器登录 QQ 空间并读取 Cookie。
- 支持手动粘贴 QQ 空间 Cookie。
- 自动加载 QQ 空间相册列表与相册内照片/视频。
- 支持全选、取消全选、下载选中文件、下载全部文件。
- 下载前会缓存相册媒体列表到 `tmp/`，便于稳定下载。
- 下载目录按 `下载根目录/QQ号/相册名/` 自动归类。
- 照片下载后会尽量写入描述、相机型号、拍摄时间等 EXIF 信息。
- 自动处理非法文件名和重名文件。

## 环境要求

- Windows、macOS 或 Linux
- Python 3.10+
- 可用的 Chrome 或 Edge 浏览器
- QQ 空间账号可正常登录，并有权限访问目标相册

## 安装

克隆项目后进入项目目录：

```bash
git clone <your-repo-url>
cd qphoto_download
```

安装 Python 依赖：

```bash
python -m pip install -r requirements.txt
```

如果需要使用“获取 Cookie”按钮自动打开浏览器，请确保 Playwright 可用：

```bash
python -m playwright install chromium
```

项目会优先尝试调用本机 Chrome 或 Edge；如果本机浏览器可用，通常不需要额外安装 Chromium。

## 使用方法

启动程序：

```bash
python main.py
```

基本流程：

1. 点击“获取 Cookie”，在打开的浏览器窗口中登录 QQ 空间；或手动将 QQ 空间 Cookie 粘贴到 Cookie 输入框。
2. 点击“加载相册”，等待左侧相册列表加载完成。
3. 选择一个相册，程序会拉取该相册下的照片/视频列表并写入临时缓存。
4. 设置下载根目录。
5. 在右侧列表勾选需要下载的文件，点击“下载选中文件”；或直接点击“下载全部”。

下载后的文件会保存到：

```text
<下载根目录>/<QQ号>/<相册名>/
```

## Cookie 说明

程序需要 QQ 空间登录 Cookie 来请求相册接口。Cookie 至少应包含：

- `uin`、`p_uin` 或 `ptui_loginuin`
- `p_skey` 或 `skey`

点击“获取 Cookie”时，程序会使用 Playwright 打开一个独立浏览器配置目录：

```text
~/.qphoto/qzone_browser_profile
```

登录成功后，程序会读取 QQ 空间相关 Cookie 并填入界面。Cookie 只在本地运行时使用，不会被项目主动上传。

## 项目结构

```text
qphoto_download/
├── api/
│   ├── album_list_api.py    # 相册列表接口封装
│   └── photo_list_api.py    # 照片/视频列表接口封装
├── browser_cookie.py        # 通过浏览器登录获取 QQ 空间 Cookie
├── main.py                  # Tkinter 图形界面入口
├── photo_cache.py           # 相册媒体列表临时缓存
├── photo_download.py        # 照片/视频下载与 EXIF 写入
├── qzone_common.py          # Cookie、g_tk、JSONP 等公共工具
├── requirements.txt         # Python 依赖
└── README.md
```

运行时可能生成：

```text
tmp/*.json                  # 相册媒体列表缓存
```

## 常见问题

### 无法获取 Cookie

- 确认已安装 `playwright`。
- 确认本机安装了 Chrome 或 Edge。
- 如果没有 Chrome/Edge，请执行 `python -m playwright install chromium`。
- 在浏览器窗口完成 QQ 空间登录后，再等待程序读取 Cookie。

### 加载相册失败

- Cookie 可能已过期，请重新登录获取。
- 目标账号可能无权访问相册。
- QQ 空间接口可能临时调整或限制访问。

### 部分文件无法下载

- 相册列表中部分媒体可能缺少真实下载地址。
- 视频或原图地址可能受权限、有效期或接口返回影响。
- 可重新加载相册后再尝试下载。

### 中文显示异常

请确保源码文件以 UTF-8 编码保存，并在支持 UTF-8 的终端或编辑器中查看。Windows 终端显示乱码时，可尝试使用 Windows Terminal、PowerShell 7 或在终端中启用 UTF-8。

## 注意事项

- 请只下载你本人拥有或已获得授权访问的内容。
- Cookie 等同于登录凭据，泄露后可能导致账号风险。
- QQ 空间接口并非公开稳定 API，接口字段或权限策略变化可能导致工具失效。
- 本工具不绕过访问权限，不保证可以下载无权限访问的相册内容。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
