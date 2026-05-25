"""QQ 空间照片下载工具 GUI。"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from api.album_list_api import Album, fetch_album_list
from api.photo_list_api import Photo, fetch_album_photos
from browser_cookie import fetch_qzone_cookie
from photo_cache import photos_from_cache, save_album_cache
from photo_download import download_photos


CHECKED_TEXT = "☑"
UNCHECKED_TEXT = "☐"


class PhotoDownloaderApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("QQ 空间照片下载工具")
        self.geometry("980x680")
        self.minsize(860, 560)

        self.cookie = ""
        self.albums: list[Album] = []
        self.current_album: Album | None = None
        self.photos: list[Photo] = []
        self.loaded_photos: list[Photo] = []
        self.loaded_photo_count = 0
        self.cached_photo_count = 0
        self.photo_total = 0
        self.photo_selection: dict[str, bool] = {}
        self.photo_rows: dict[str, Photo] = {}
        self.photo_row_indexes: dict[str, int] = {}
        self.is_rendering_photos = False
        self.is_busy = False
        self.photo_load_token = 0
        self.download_token = 0
        self.download_dir = tk.StringVar(value=".")

        self._build_ui()
        self._set_status("请填写 Cookie 后加载相册。")

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top_frame = ttk.Frame(self, padding=12)
        top_frame.grid(row=0, column=0, sticky="ew")
        top_frame.columnconfigure(1, weight=1)

        ttk.Label(top_frame, text="Cookie").grid(row=0, column=0, sticky="nw", padx=(0, 8))
        self.cookie_text = tk.Text(top_frame, height=4, wrap="word")
        self.cookie_text.grid(row=0, column=1, sticky="ew")

        action_frame = ttk.Frame(top_frame)
        action_frame.grid(row=0, column=2, sticky="n", padx=(8, 0))
        self.load_albums_button = ttk.Button(action_frame, text="加载相册", command=self.load_albums)
        self.load_albums_button.grid(row=0, column=0, sticky="ew")
        self.fetch_cookie_button = ttk.Button(action_frame, text="获取 Cookie", command=self.fetch_cookie)
        self.fetch_cookie_button.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.clear_cookie_button = ttk.Button(action_frame, text="清空 Cookie", command=self.clear_cookie)
        self.clear_cookie_button.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(8, 0),
        )

        bottom_frame = ttk.Frame(self, padding=(12, 0, 12, 12))
        bottom_frame.grid(row=2, column=0, sticky="ew")
        bottom_frame.columnconfigure(1, weight=1)

        ttk.Label(bottom_frame, text="下载根目录").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.download_dir_entry = ttk.Entry(bottom_frame, textvariable=self.download_dir)
        self.download_dir_entry.grid(row=0, column=1, sticky="ew")
        self.choose_dir_button = ttk.Button(bottom_frame, text="选择目录", command=self.choose_download_dir)
        self.choose_dir_button.grid(row=0, column=2, padx=(8, 0))
        self.download_button = ttk.Button(bottom_frame, text="下载选中文件", command=self.download_selected_photos)
        self.download_button.grid(
            row=0,
            column=3,
            sticky="ew",
            padx=(8, 0),
        )
        self.download_all_button = ttk.Button(bottom_frame, text="下载全部", command=self.download_all_photos)
        self.download_all_button.grid(
            row=0,
            column=4,
            sticky="ew",
            padx=(8, 0),
        )
        self.download_progress = ttk.Progressbar(bottom_frame, mode="determinate")
        self.download_progress.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(8, 0))
        self.download_progress.grid_remove()

        main_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main_pane.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

        album_frame = ttk.LabelFrame(main_pane, text="相册")
        album_frame.rowconfigure(0, weight=1)
        album_frame.columnconfigure(0, weight=1)
        self.album_list = tk.Listbox(album_frame, exportselection=False)
        self.album_list.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.album_list.bind("<Button-1>", self.on_album_click)
        self.album_list.bind("<<ListboxSelect>>", self.on_album_selected)
        album_scroll = ttk.Scrollbar(album_frame, orient=tk.VERTICAL, command=self.album_list.yview)
        album_scroll.grid(row=0, column=1, sticky="ns", pady=8)
        self.album_list.configure(yscrollcommand=album_scroll.set)
        main_pane.add(album_frame, weight=1)

        self.photo_frame = ttk.LabelFrame(main_pane, text="照片/视频")
        photo_frame = self.photo_frame
        photo_frame.rowconfigure(1, weight=1)
        photo_frame.columnconfigure(0, weight=1)

        photo_toolbar = ttk.Frame(photo_frame)
        photo_toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 0))
        self.select_all_button = ttk.Button(photo_toolbar, text="全选", command=self.select_all_photos)
        self.select_all_button.grid(row=0, column=0)
        self.clear_selection_button = ttk.Button(photo_toolbar, text="全不选", command=self.clear_photo_selection)
        self.clear_selection_button.grid(
            row=0,
            column=1,
            padx=(8, 0),
        )
        self.photo_table = ttk.Treeview(
            photo_frame,
            columns=("selected", "name", "is_video", "download_url"),
            show="headings",
            selectmode="none",
        )
        self.photo_table.heading("selected", text="选择")
        self.photo_table.heading("name", text="name")
        self.photo_table.heading("is_video", text="is_video")
        self.photo_table.heading("download_url", text="download_url")
        self.photo_table.column("selected", width=54, minwidth=54, stretch=False, anchor="center")
        self.photo_table.column("name", width=180, minwidth=120, stretch=False)
        self.photo_table.column("is_video", width=72, minwidth=72, stretch=False, anchor="center")
        self.photo_table.column("download_url", width=520, minwidth=220, stretch=True)
        self.photo_table.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        self.photo_table.bind("<Button-1>", self.on_photo_table_click)
        photo_scroll = ttk.Scrollbar(photo_frame, orient=tk.VERTICAL, command=self._photo_yview)
        photo_scroll.grid(row=1, column=1, sticky="ns", pady=8)
        self.photo_table.configure(yscrollcommand=photo_scroll.set)
        main_pane.add(photo_frame, weight=2)

        log_frame = ttk.LabelFrame(self, text="日志")
        log_frame.grid(row=3, column=0, sticky="nsew", padx=12, pady=(0, 12))
        log_frame.columnconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=6, state="disabled", wrap="word")
        self.log_text.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

    def _photo_yview(self, *args: str) -> None:
        self.photo_table.yview(*args)

    def _cookie(self) -> str:
        return self.cookie_text.get("1.0", tk.END)

    def _set_status(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def clear_cookie(self) -> None:
        if self.is_busy:
            return
        self.cookie_text.delete("1.0", tk.END)
        self.cookie = ""
        self.current_album = None
        self._set_status("已清空 Cookie。")

    def fetch_cookie(self) -> None:
        if self.is_busy:
            return
        self._set_busy(True)
        self._set_status("正在打开浏览器获取 QQ 空间 Cookie...")
        thread = threading.Thread(target=self._fetch_cookie_worker, daemon=True)
        thread.start()

    def _fetch_cookie_worker(self) -> None:
        try:
            cookie = fetch_qzone_cookie()
        except ValueError as exc:
            self.after(0, self._on_fetch_cookie_failed, str(exc))
        else:
            self.after(0, self._on_fetch_cookie_succeeded, cookie)

    def _on_fetch_cookie_failed(self, message: str) -> None:
        self._set_busy(False)
        messagebox.showwarning("无法获取 Cookie", message)
        self._set_status(f"获取 Cookie 失败：{message}")

    def _on_fetch_cookie_succeeded(self, cookie: str) -> None:
        self._set_busy(False)
        self.cookie_text.delete("1.0", tk.END)
        self.cookie_text.insert("1.0", cookie)
        self.cookie = cookie
        self._set_status("已获取并填入 QQ 空间 Cookie。")

    def load_albums(self) -> None:
        if self.is_busy:
            return
        cookie = self._cookie()
        self._set_busy(True)
        self._set_status("正在请求相册列表...")
        thread = threading.Thread(target=self._load_albums_worker, args=(cookie,), daemon=True)
        thread.start()

    def _load_albums_worker(self, cookie: str) -> None:
        try:
            albums = fetch_album_list(cookie)
        except ValueError as exc:
            self.after(0, self._on_load_albums_failed, str(exc))
        else:
            self.after(0, self._on_load_albums_succeeded, cookie, albums)

    def _on_load_albums_failed(self, message: str) -> None:
        self._set_busy(False)
        messagebox.showwarning("无法加载相册", message)
        self._set_status(f"加载相册失败：{message}")

    def _on_load_albums_succeeded(self, cookie: str, albums: list[Album]) -> None:
        self.cookie = cookie
        self.albums = albums
        self._clear_current_album()
        self.album_list.configure(state=tk.NORMAL)
        self.album_list.delete(0, tk.END)
        for album in self.albums:
            album_name = album.name.strip() or "未命名相册"
            self.album_list.insert(tk.END, f"{album_name} ({album.photo_count})")

        self._set_busy(False)
        self._set_status(f"已加载 {len(self.albums)} 个相册。")

    def on_album_click(self, event: tk.Event) -> str | None:
        if self.is_busy:
            return "break"
        if self.album_list.size() == 0:
            return "break"

        index = self.album_list.nearest(event.y)
        bbox = self.album_list.bbox(index)
        if bbox is None:
            return "break"

        _x, y, _width, height = bbox
        if event.y < y or event.y > y + height:
            return "break"
        return None

    def on_album_selected(self, _event: tk.Event) -> None:
        if self.is_busy:
            return
        selected = self.album_list.curselection()
        if not selected or not self.cookie:
            return

        album = self.albums[selected[0]]
        self.photo_load_token += 1
        token = self.photo_load_token
        self.current_album = album
        self.photo_total = album.photo_count
        self.cached_photo_count = 0
        self._reset_photo_view()
        self._show_photo_loading(album)
        self._set_busy(True)
        self._set_status(f"正在拉取相册“{album.name}”的全部照片/视频...")

        thread = threading.Thread(target=self._load_album_photos_worker, args=(token, self.cookie, album), daemon=True)
        thread.start()

    def _show_photo_loading(self, album: Album) -> None:
        self._clear_photo_widgets()
        self.photo_frame.configure(text=f"照片/视频（正在加载：{album.name}）")
        self.photo_table.insert("", tk.END, iid="__loading__", values=("", "加载中...", "", ""))

    def _load_album_photos_worker(self, token: int, cookie: str, album: Album) -> None:
        try:
            result = fetch_album_photos(cookie, album)
            total = result.total or album.photo_count
            cache_path = save_album_cache(album, result.payloads, result.photos, total)
        except ValueError as exc:
            self.after(0, self._on_load_album_photos_failed, token, str(exc))
        else:
            self.after(0, self._on_load_album_photos_succeeded, token, album, result.photos, total, cache_path)

    def _on_load_album_photos_failed(self, token: int, message: str) -> None:
        if token != self.photo_load_token:
            return
        self._set_busy(False)
        self._show_photo_error(message)
        messagebox.showwarning("无法加载照片/视频", message)
        self._set_status(f"加载照片/视频失败：{message}")

    def _show_photo_error(self, message: str) -> None:
        self._clear_photo_widgets()
        self.photo_frame.configure(text="照片/视频（加载失败）")
        self.photo_table.insert("", tk.END, iid="__error__", values=("", f"加载失败：{message}", "", ""))

    def _on_load_album_photos_succeeded(
        self,
        token: int,
        album: Album,
        photos: list[Photo],
        total: int,
        cache_path: Path,
    ) -> None:
        if token != self.photo_load_token:
            return

        self.current_album = album
        self.photos = photos
        self.photo_total = total
        self.cached_photo_count = len(photos)
        self._reset_photo_view()
        self._append_photo_widgets(photos)
        self.loaded_photos = photos
        self.loaded_photo_count = len(photos)
        self._update_photo_title()
        self._set_busy(False)
        self._set_status(f"相册“{album.name}”已加载 {len(photos)} / {self.photo_total} 个文件。")
        self._set_status(f"缓存文件：{cache_path}")

    def _clear_photos(self) -> None:
        self.photos = []
        self.loaded_photos = []
        self.loaded_photo_count = 0
        self.cached_photo_count = 0
        self.photo_total = 0
        self.photo_frame.configure(text="照片/视频")
        self._clear_photo_widgets()

    def _clear_current_album(self) -> None:
        self.current_album = None
        self._clear_photos()

    def _clear_photo_widgets(self) -> None:
        self.photo_selection.clear()
        self.photo_rows.clear()
        self.photo_row_indexes.clear()
        for item_id in self.photo_table.get_children():
            self.photo_table.delete(item_id)

    def _reset_photo_view(self) -> None:
        self._clear_photo_widgets()
        self.loaded_photos = []
        self.loaded_photo_count = 0
        self.photo_table.yview_moveto(0)
        self._update_photo_title()

    def _append_photo_widgets(self, photos: list[Photo]) -> None:
        for photo in photos:
            row_index = len(self.photo_rows)
            item_id = self._photo_table_item_id(row_index)
            self.photo_selection[item_id] = photo.is_downloadable
            self.photo_rows[item_id] = photo
            self.photo_row_indexes[item_id] = row_index
            self.photo_table.insert(
                "",
                tk.END,
                iid=item_id,
                values=self._photo_table_values(photo),
            )

    def _update_photo_title(self) -> None:
        total = self.photo_total or self.cached_photo_count or self.loaded_photo_count
        self.photo_frame.configure(text=f"照片/视频（已显示 {self.loaded_photo_count} / {total}）")

    def _photo_table_values(self, photo: Photo) -> tuple[str, str, str, str]:
        item_id = self._photo_table_item_id_from_photo(photo)
        selected = CHECKED_TEXT if self.photo_selection.get(item_id, False) else UNCHECKED_TEXT
        return selected, photo.name, str(photo.is_video).lower(), photo.url

    def _photo_table_item_id(self, index: int) -> str:
        return f"photo_{index}"

    def _photo_table_item_id_from_photo(self, photo: Photo) -> str:
        for item_id, row_photo in self.photo_rows.items():
            if row_photo is photo:
                return item_id
        return ""

    def on_photo_table_click(self, event: tk.Event) -> str | None:
        if self.is_busy:
            return "break"
        item_id = self.photo_table.identify_row(event.y)
        column = self.photo_table.identify_column(event.x)
        if not item_id or item_id.startswith("__"):
            return "break"
        if column != "#1":
            return None

        photo = self.photo_rows.get(item_id)
        if photo is None or not photo.is_downloadable:
            return "break"

        self.photo_selection[item_id] = not self.photo_selection.get(item_id, False)
        self.photo_table.item(item_id, values=self._photo_table_values(photo))
        return "break"

    def select_all_photos(self) -> None:
        if self.is_busy:
            return
        for item_id, photo in self.photo_rows.items():
            self.photo_selection[item_id] = photo.is_downloadable
            self.photo_table.item(item_id, values=self._photo_table_values(photo))

    def clear_photo_selection(self) -> None:
        if self.is_busy:
            return
        for item_id, photo in self.photo_rows.items():
            self.photo_selection[item_id] = False
            self.photo_table.item(item_id, values=self._photo_table_values(photo))

    def choose_download_dir(self) -> None:
        if self.is_busy:
            return
        initial_dir = self._download_base_dir()
        if not initial_dir.exists():
            initial_dir = Path.cwd()

        directory = filedialog.askdirectory(initialdir=str(initial_dir))
        if directory:
            self.download_dir.set(directory)

    def _download_base_dir(self) -> Path:
        return Path(self.download_dir.get() or ".").expanduser()

    def download_selected_photos(self) -> None:
        if self.is_busy:
            return
        if not self.cookie or self.current_album is None:
            messagebox.showwarning("无法下载", "请先填写 Cookie 并加载相册。")
            return

        try:
            cached_photos = photos_from_cache(self.current_album)
        except ValueError as exc:
            messagebox.showwarning("无法下载", str(exc))
            return

        selected_indexes = {
            self.photo_row_indexes[item_id]
            for item_id, selected in self.photo_selection.items()
            if selected and item_id in self.photo_row_indexes
        }
        selected_photos = [
            photo for index, photo in enumerate(cached_photos) if index in selected_indexes and photo.is_downloadable
        ]
        if not selected_photos:
            messagebox.showwarning("无法下载", "请先选择至少一个可下载文件。")
            return

        self._start_download(selected_photos)

    def download_all_photos(self) -> None:
        if self.is_busy:
            return
        if not self.cookie or self.current_album is None:
            messagebox.showwarning("无法下载", "请先填写 Cookie 并加载相册。")
            return

        try:
            cached_photos = photos_from_cache(self.current_album)
        except ValueError as exc:
            messagebox.showwarning("无法下载", str(exc))
            return

        downloadable_photos = [photo for photo in cached_photos if photo.is_downloadable]
        if not downloadable_photos:
            messagebox.showwarning("无法下载", "当前相册没有可下载文件。")
            return

        self._start_download(downloadable_photos)

    def _start_download(self, selected_photos: list[Photo]) -> None:
        target_dir = self._download_base_dir()
        self.download_token += 1
        token = self.download_token
        cookie = self.cookie
        album = self.current_album
        if album is None:
            messagebox.showwarning("无法下载", "请先选择相册。")
            return

        self._set_download_buttons_state("disabled")
        self.download_progress.configure(maximum=len(selected_photos), value=0)
        self.download_progress.grid()
        self._set_status(f"开始下载 {len(selected_photos)} 个文件...")

        thread = threading.Thread(
            target=self._download_photos_worker,
            args=(token, cookie, album, selected_photos, target_dir),
            daemon=True,
        )
        thread.start()

    def _download_photos_worker(
        self,
        token: int,
        cookie: str,
        album: Album,
        selected_photos: list[Photo],
        target_dir: Path,
    ) -> None:
        def progress_callback(current: int, total: int, name: str) -> None:
            self.after(0, self._update_download_progress, token, current, total, name)

        try:
            saved_paths = download_photos(cookie, album, selected_photos, target_dir, progress_callback)
        except ValueError as exc:
            self.after(0, self._on_download_failed, token, "无法下载", str(exc))
        except OSError as exc:
            self.after(0, self._on_download_failed, token, "写入失败", f"无法写入下载目录：{exc}")
        else:
            self.after(0, self._on_download_succeeded, token, saved_paths)

    def _update_download_progress(self, token: int, current: int, total: int, name: str) -> None:
        if token != self.download_token:
            return
        self.download_progress.configure(maximum=max(total, 1), value=current - 1)
        self._set_status(f"正在下载 {current} / {total}：{name}")

    def _on_download_failed(self, token: int, title: str, message: str) -> None:
        if token != self.download_token:
            return
        self._set_download_buttons_state("normal")
        messagebox.showwarning(title, message)
        self._set_status(f"{title}：{message}")

    def _on_download_succeeded(self, token: int, saved_paths: list[Path]) -> None:
        if token != self.download_token:
            return
        self.download_progress.configure(value=self.download_progress["maximum"])
        self._set_download_buttons_state("normal")

        self._set_status(f"已下载 {len(saved_paths)} 个文件。")
        for path in saved_paths:
            self._set_status(f"目标文件：{path}")

    def _set_download_buttons_state(self, state: str) -> None:
        self.download_button.configure(state=state)
        self.download_all_button.configure(state=state)

    def _set_busy(self, is_busy: bool) -> None:
        self.is_busy = is_busy
        state = "disabled" if is_busy else "normal"
        text_state = tk.DISABLED if is_busy else tk.NORMAL

        for button in (
            self.load_albums_button,
            self.fetch_cookie_button,
            self.clear_cookie_button,
            self.choose_dir_button,
            self.download_button,
            self.download_all_button,
            self.select_all_button,
            self.clear_selection_button,
        ):
            button.configure(state=state)

        self.download_dir_entry.configure(state=state)
        self.cookie_text.configure(state=text_state)
        self.album_list.configure(state=tk.DISABLED if is_busy else tk.NORMAL)
        self.photo_table.configure(selectmode="none")
        self.configure(cursor="watch" if is_busy else "")


def main() -> None:
    app = PhotoDownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
