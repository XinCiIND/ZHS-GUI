"""知到刷课助手 — 桌面图形界面 v2

基于 zhs (pjm314159/zhs, GPL-3.0) 核心库构建的 Tkinter 前端。

业务逻辑全部调用 zhs 原有 service 层，不重复实现。

v2 改进：

- 任务进度面板：每个视频/作业独立进度条 + 百分号，原地更新，不刷屏

- 操作即时反馈：点击后立刻进入"准备中"状态并显示等待提示

- 深色/浅色主题切换

- 验证码自动求解（可选，用 Edge CDP 自动采集 fp）

许可证：GPL-3.0-only

"""

from __future__ import annotations

import json

import os

import queue

import re

import sys

import threading

import time

import urllib.request

import threading

import traceback

from pathlib import Path

from typing import Any

if sys.stdout is None:

    sys.stdout = open(os.devnull, "w", encoding="utf-8")

if sys.stderr is None:

    sys.stderr = sys.stdout

import tkinter as tk

from tkinter import font as tkfont

from tkinter import messagebox, ttk

if getattr(sys, "frozen", False):

    _APP_DIR = Path(sys.executable).parent

else:

    _APP_DIR = Path(__file__).resolve().parent

os.chdir(_APP_DIR)

def _enable_dpi_awareness() -> None:

    """声明 Per-Monitor DPI 感知，必须在任何窗口创建之前调用。

    Windows 11 默认 125% 缩放。非 DPI 感知的进程会被系统按 125% 放大整个

    窗口位图再缩放显示，导致文字发虚。声明感知后由系统直接按真实像素

    渲染，文字清晰。

    """

    if sys.platform != "win32":

        return

    try:

        import ctypes

        user32 = ctypes.windll.user32

        # PER_MONITOR_AWARE_V2 = -4（Win10 1703+），旧版本回退

        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):

            return

        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-3)):

            return

        try:

            ctypes.windll.shcore.SetProcessDpiAwareness(2)

        except Exception:

            ctypes.windll.user32.SetProcessDPIAware()

    except Exception:

        pass

_enable_dpi_awareness()

sys.path.insert(0, str(_APP_DIR / "src"))

from zhs.cli.bootstrap import load_config_and_session  # noqa: E402

from zhs.cli.bootstrap import setup_logger  # noqa: E402

from zhs.cli.bootstrap import try_restore_cookies  # noqa: E402

from zhs.cli.services.exam_service import run_zhidao_exam_by_course  # noqa: E402

from zhs.cli.services.homework_service import run_zhidao_homework  # noqa: E402

from zhs.cli.services.play_service import run_courses  # noqa: E402

from zhs.config import ConfigManager  # noqa: E402

from zhs.exceptions import (  # noqa: E402

    ApiError,

    ApiUnavailableError,

    CaptchaRequired,

    LoginFailed,

    RateLimitError,

    SliderVerificationRequired,

    ZhsError,

)

from zhs.session import ZhsSession  # noqa: E402

from zhs.utils.path import get_data_dir  # noqa: E402

from zhs.zhidao.course import ZhidaoCourseManager  # noqa: E402

from zhs.zhidao.homework.scanner import HomeworkScanner  # noqa: E402

from zhs.zhidao.video import (  # noqa: E402

    ETA_VIDEO_OVERHEAD_SECONDS,

    course_remaining_plan,

    format_duration,

)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

BAR_RE = re.compile(r"\[(?P<bar>[#\s]*)\]\s*(?P<pct>\d+(?:\.\d+)?)%")

VIDEO_RE = re.compile(r"^\s*playing\s+(?P<vid>\d+)\s+\[")

# answering / pause 是同一视频的子状态，不应各自成为独立任务行

SUBSTATE_RE = re.compile(r"^\s*(?P<action>answering|pause)\s+\[")

# 这些是普通日志，不该进任务列表

SKIP_LINE_MARKERS = ("未知的课程类型", "跳过课程")

# zhs 的作业进度有两种格式：progress() 版末尾带 "... "，print() 版不带。

# 两种都必须匹配，否则 print 版会掉进兜底分支生成垃圾任务行。

HOMEWORK_RE = re.compile(

    r"^\s*\[[#\s]*\]\s*\d+(?:\.\d+)?%\s*\[(?P<qt>[^\]]+)\]\s*(?P<q>.+?)(?:\s*\.\.\.)?\s*$"

)

# ETA 行：核心层输出的整门课剩余时间预估，机器可解析

ETA_RE = re.compile(r"^\s*ETA\s+(?P<sec>\d+)s")

# done 行：核心层告知某个视频已刷完（否则任务行永远停在"播放中"）

# 尾部 v= 剩余累计学习秒、n= 待刷视频数，用来校准本地的预计时间

DONE_RE = re.compile(

    r"^\s*done\s+(?P<vid>\d+)(?:\s+v=(?P<vsec>\d+))?(?:\s+n=(?P<pend>\d+))?\s*$"

)

# 进度行尾部：eta= 剩余墙钟秒数，v= 剩余内容秒数

ETA_SUFFIX_RE = re.compile(r"eta=(?P<sec>\d+)s")

CONTENT_SUFFIX_RE = re.compile(r"v=(?P<sec>\d+)s")

def format_short(seconds: float) -> str:

    """紧凑时长：3:25 / 1:02:03。"""

    total = max(0, int(round(seconds)))

    hours, rest = divmod(total, 3600)

    minutes, secs = divmod(rest, 60)

    if hours:

        return f"{hours}:{minutes:02d}:{secs:02d}"

    return f"{minutes}:{secs:02d}"

def strip_ansi(text: str) -> str:

    return ANSI_RE.sub("", text)

def fit_chars(font: "tkfont.Font", text: str, limit_px: int) -> int:

    """按像素宽度算出一段文本能放下多少个字符。"""

    total = 0

    count = 0

    for ch in text:

        w = font.measure(ch)

        if total + w > limit_px:

            break

        total += w

        count += 1

    return max(1, count)

def scroll_text(text: str, offset: int, chars: int) -> str:

    """长文本的滚动切片：移出左端，同时把开头接到末尾形成连续滚动。"""

    if chars <= 0 or len(text) <= chars:

        return text

    offset %= len(text)

    head = text[offset:]

    if len(head) >= chars:

        return head[:chars]

    return head + text[: chars - len(head)]



def scroll_text_px(font: Any, text: str, offset: int, limit_px: int) -> str:
    """按**像素**裁剪的滚动切片。

    之前按字符数裁剪：fit_chars 是按开头字符量的，滚动到后面遇到更宽的字符
    （如全角）就会超出列宽，被 Treeview 裁掉尾巴 -> "显示不全"。
    """
    try:
        if not text or font.measure(text) <= limit_px:
            return text
    except Exception:
        return text
    offset %= len(text)
    head = text[offset:]
    out: list[str] = []
    total = 0
    for ch in head:
        w = font.measure(ch)
        if total + w > limit_px:
            break
        total += w
        out.append(ch)
    return "".join(out)

class LogPump:

    """把工作线程 stdout 重定向到队列。

    区分两类输出：

    - 进度行（含 \r 前缀或匹配进度条格式）→ 走 progress 回调，只更新对应任务条

    - 普通日志 → 进日志面板

    """

    def __init__(self) -> None:

        self.q: "queue.Queue[tuple[str, str]]" = queue.Queue()

    def write(self, text: str) -> int:

        if not text:

            return 0

        clean = strip_ansi(text)

        # ETA / done 行没有进度条，但属于进度类信息，要走 progress 通道

        stripped = clean.strip()

        if (

            "\r" in text

            or BAR_RE.search(clean)

            or ETA_RE.match(stripped)

            or DONE_RE.match(stripped)

        ):

            self.q.put(("progress", text))

        else:

            self.q.put(("log", text))

        return len(text)

    def flush(self) -> None:

        pass

class TaskRow:

    """单个任务（视频/作业）的进度条条目。

    标题区固定像素宽度、进度条宽度统一，保证多行任务的进度条上下对齐；

    标题过长时按像素裁出可见字符，由 App 的 ticker 统一滚动显示。

    """

    TITLE_W = 220

    TITLE_H = 26

    BAR_W = 160

    def __init__(

        self,

        parent: tk.Widget,

        key: str,

        title: str,

        theme: dict,

        font: "tkfont.Font",

    ) -> None:

        self.key = key

        self._theme = theme

        self._font = font

        self._full_title = ""

        self._title_offset = 0

        self._title_chars = 0

        t = theme

        self.frame = tk.Frame(parent, bg=t["bg"])

        self.frame.pack(fill="x", pady=(2, 0))

        # 标题区固定宽度：所有行的进度条才能对齐

        self.title_box = tk.Frame(

            self.frame, bg=t["bg"], width=self.TITLE_W, height=self.TITLE_H

        )

        self.title_box.pack(side="left", padx=(0, 8))

        self.title_box.pack_propagate(False)

        self.title_label = tk.Label(

            self.title_box, text="", anchor="w", font=("Microsoft YaHei UI", 11),

            bg=t["bg"], fg=t["fg"], bd=0,

        )

        self.title_label.pack(fill="both", expand=True)

        self.bar_bg = tk.Canvas(

            self.frame, width=self.BAR_W, height=18, highlightthickness=0, bd=0,

            bg=t["bg"],

        )

        # 中间弹性区：把进度条 / 百分比 / 状态整体推到右边，

        # 只有标题靠左，视觉上更整齐

        self.spacer = tk.Frame(self.frame, bg=t["bg"])

        self.spacer.pack(side="left", fill="x", expand=True)

        self.bar_bg.pack(side="right", padx=(6, 0))

        self._bar_rect = self.bar_bg.create_rectangle(

            0, 0, 0, 18, fill=t["accent"], outline=""

        )

        self._bar_bg_rect = self.bar_bg.create_rectangle(

            0, 0, self.BAR_W, 18, fill=t["bar_bg"], outline=""

        )

        self.bar_bg.tag_lower(self._bar_bg_rect)

        # 单个任务的剩余内容时间：视频任务显示"内容 mm:ss"，

        # 答题任务不是视频，显示 "--"

        self.time_label = tk.Label(

            self.frame, text="--", width=9, anchor="e",

            font=("Microsoft YaHei UI", 10),

            bg=t["bg"], fg=t["muted"], bd=0,

        )

        self.time_label.pack(side="right", padx=(6, 0))

        self.pct_label = tk.Label(

            self.frame, text="0.0%", width=8, anchor="e", font=("Consolas", 11),

            bg=t["bg"], fg=t["fg"], bd=0,

        )

        self.pct_label.pack(side="right")

        self.state_label = tk.Label(

            self.frame, text="", width=8, anchor="e", bg=t["bg"], fg=t["fg"], bd=0

        )

        self.state_label.pack(side="right", padx=(0, 6))

        self.pct = 0.0

        # 已完成标记：完成后不再被后续进度行拉回"播放中"

        self.finished = False

        self.set_title(title)

        self.set_pct(0.0)

    # ---------------- 标题滚动显示 ----------------

    def _refresh_title(self) -> None:

        text = self._full_title

        if not text:

            self.title_label.config(text="")

            return

        limit = self.TITLE_W - 10

        if self._font.measure(text) <= limit:

            self._title_chars = 0

            self.title_label.config(text=text)

            return

        self._title_chars = fit_chars(self._font, text, limit)

        self.title_label.config(

            text=scroll_text(text, self._title_offset, self._title_chars)

        )

    def advance_title(self) -> None:

        """滚动长标题（由 App 的 ticker 统一调用）。"""

        if not self._full_title or not self._title_chars:

            return

        self._title_offset += 1

        if self._title_offset >= len(self._full_title):

            self._title_offset = 0

        self._refresh_title()

    # ---------------- 常规更新 ----------------

    def set_title(self, title: str) -> None:

        self._full_title = title

        self._title_offset = 0

        self._refresh_title()

    def set_title_width(self, width: int) -> None:

        """调整标题区宽度（窗口变宽变窄时统一调整，各行仍保持对齐）。"""

        self.title_box.configure(width=max(60, int(width)))

        self._refresh_title()

    def set_pct(self, pct: float) -> None:

        self.pct = max(0.0, min(100.0, pct))

        w = self.BAR_W * self.pct / 100.0

        if self.pct > 0:

            # 长视频每秒只涨零点几个像素，Canvas 取整后看起来纹丝不动；

            # 保证至少 1px 的可见步进

            w = max(1.0, w)

        self.bar_bg.coords(self._bar_rect, 0, 0, w, 18)

        self.pct_label.config(text=f"{self.pct:.1f}%")

    def set_state(self, text: str, color: str) -> None:

        self.state_label.config(text=text, fg=color)

    def set_time(self, text: str) -> None:

        """显示该任务的预计剩余时间（答题任务显示 "--"）。"""

        self.time_label.config(text=text)

    def destroy(self) -> None:

        self.frame.destroy()

class ActivityOverlay:
    """右下角悬浮面板（弹幕式）：展示"按下按钮 -> 操作真正跑起来"这段黑箱期。

    设计要点（上一版用 Canvas 多边形画圆角，内容会被裁掉，这次改掉）：
    - 底图用 PIL 画圆角矩形，Canvas 尺寸**由内容区实测高度决定**，不会裁切
    - 不可量化阶段：显示「操作执行中」+ 实时调用栈窗口
    - 可量化阶段：显示进度条
    - 操作结束：「操作已完成」，2 秒后自动关闭；右上角 ✕ 可手动关
    - 闲置无进展会自动收起，不会一直挂着
    """

    MIN_W = 280
    MAX_W = 560
    RATIO = 0.38
    RADIUS = 14
    PAD = 14

    def __init__(self, root: tk.Tk, theme: dict) -> None:
        self.root = root
        self._theme = theme
        self.canvas = tk.Canvas(root, highlightthickness=0, bd=0, bg=theme["bg"])
        # 内容区：所有控件放这里，由它决定面板高度
        self.content = tk.Frame(self.canvas, bg=theme["sel_bg"], bd=0)
        # 标题行：标题靠左、关闭按钮靠右
        self.header = tk.Frame(self.content, bg=theme["sel_bg"], bd=0)
        self.header.pack(side="top", fill="x")
        self.title = tk.Label(
            self.header, text="", anchor="w", font=("Microsoft YaHei UI", 10, "bold"),
            bg=theme["sel_bg"], fg=theme["fg"], bd=0,
        )
        self.title.pack(side="left", anchor="w")
        self.close_btn = tk.Label(
            self.canvas, text="✕", font=("Microsoft YaHei UI", 9),
            bg=theme["sel_bg"], fg=theme["muted"], bd=0, cursor="hand2",
        )
        self.close_btn.bind("<Button-1>", lambda _e: self.close())
        self.status = tk.Label(
            self.content, text="", anchor="w", font=("Microsoft YaHei UI", 9),
            bg=theme["sel_bg"], fg=theme["muted"], bd=0,
        )
        self.status.pack(side="top", anchor="w", pady=(4, 0))
        self.bar = ttk.Progressbar(self.content, length=110, mode="determinate")
        self.detail = tk.Label(
            self.content, text="", anchor="nw", justify="left",
            font=("Consolas", 8), bg=theme["sel_bg"], fg=theme["line_dim"], bd=0,
        )
        self.detail.pack(side="top", anchor="w", pady=(4, 0))
        self._bg = None
        self._hide_job: Any = None
        self._visible = False
        self._pct: float | None = None
        self._detail = ""
        self._show_stack = False
        self._last_active = 0.0
        self._layout()

    # ---------------- 布局 ----------------

    def _width(self) -> int:
        try:
            w = self.root.winfo_width()
        except Exception:
            w = 0
        if w <= 1:
            w = 1000
        return max(self.MIN_W, min(self.MAX_W, int(w * self.RATIO)))

    def _make_bg(self, w: int, h: int) -> Any:
        """PIL 画圆角矩形底图（失败则返回 None，退化为纯色底）。"""
        try:
            from PIL import Image, ImageDraw, ImageTk

            img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(
                [0, 0, w - 1, h - 1],
                radius=self.RADIUS,
                # 底色用"选中色"（与窗口底色有可辨差异），边框加粗到 2px
                fill=self._theme["sel_bg"],
                outline=self._theme["fg"],
                width=2,
            )
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def _layout(self) -> None:
        """按内容实测高度重排：底图铺满，内容区放中间，绝不裁切。"""
        w = self._width()
        inner = max(120, w - 2 * self.PAD)
        self.detail.config(wraplength=inner)
        if self._pct is None:
            self.bar.pack_forget()
        else:
            self.bar.pack(side="top", anchor="w", pady=(4, 0))
        try:
            self.content.update_idletasks()
            h = self.content.winfo_reqheight() + 2 * self.PAD
        except Exception:
            h = 90
        self.canvas.config(width=w, height=h, bg=self._theme["bg"])
        self.canvas.delete("all")
        bg = self._make_bg(w, h)
        if bg is not None:
            self._bg = bg
            self.canvas.create_image(0, 0, image=bg, anchor="nw")
        self.canvas.create_window(self.PAD, self.PAD, window=self.content, anchor="nw")
        # 关闭按钮直接钉在画布右上角，不受内容区宽度影响
        self.canvas.create_window(
            w - self.PAD, self.PAD - 2, window=self.close_btn, anchor="ne"
        )

    # ---------------- 显示控制 ----------------

    def _cancel_hide(self) -> None:
        if self._hide_job is not None:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

    def show(
        self,
        title: str,
        status: str = "操作执行中",
        pct: float | None = None,
        detail: str = "",
    ) -> None:
        self.title.config(text=title)
        self.status.config(text=status)
        self._pct = pct
        self._show_stack = True
        if detail:
            self._detail = detail
            self.detail.config(text=detail)
        self._layout()
        self.canvas.place(relx=0.985, rely=0.975, anchor="se")
        self._visible = True
        self._last_active = time.time()
        self._cancel_hide()

    def update(self, status: str | None = None, pct: float | None = None) -> None:
        if not self._visible:
            return
        self._last_active = time.time()
        if status is not None:
            self.status.config(text=status)
        if pct is not None:
            self._pct = pct
        self._layout()

    def refresh(self, detail: str = "") -> None:
        if not self._visible or not self._show_stack:
            return
        self._last_active = time.time()
        if detail:
            self._detail = detail
            self.detail.config(text=detail)
            self._layout()

    def relayout(self) -> None:
        if self._visible:
            self._layout()

    def idle_check(self, running: bool) -> None:
        if not self._visible or running:
            return
        if self._last_active and time.time() - self._last_active > 6:
            self.close()

    def done(self, title: str = "操作已完成") -> None:
        self.title.config(text=title)
        self.status.config(text="")
        self.detail.config(text="")
        self._pct = None
        self._show_stack = False
        self._layout()
        self.canvas.place(relx=0.985, rely=0.975, anchor="se")
        self._visible = True
        self._last_active = time.time()
        self._cancel_hide()
        self._hide_job = self.root.after(2000, self.close)

    def close(self) -> None:
        self.canvas.place_forget()
        self._visible = False
        self._hide_job = None

    def hide(self) -> None:
        self.close()

    def apply_theme(self, theme: dict) -> None:
        self._theme = theme
        self.canvas.config(bg=theme["bg"])
        self.content.config(bg=theme["sel_bg"])
        self.header.config(bg=theme["sel_bg"])
        self.title.config(bg=theme["sel_bg"], fg=theme["fg"])
        self.status.config(bg=theme["sel_bg"], fg=theme["muted"])
        self.detail.config(bg=theme["sel_bg"], fg=theme["line_dim"])
        self.close_btn.config(bg=theme["sel_bg"], fg=theme["muted"])
        self._layout()



class Theme:

    """深色/浅色主题配色。

    深色为纯黑底 (#000000) + 白色细线描边，按钮无填充块，

    整体贴合「终端/极简」观感，避免 vista 原生控件破坏配色。

    """

    DARK = {

        "name": "dark",

        "bg": "#000000",

        "panel": "#000000",

        "fg": "#ffffff",

        "muted": "#8a8a8a",

        "accent": "#4fc3f7",

        "ok": "#4ec9b0",

        "warn": "#d7ba7d",

        "err": "#f14c4c",

        "log_bg": "#000000",

        "log_fg": "#d4d4d4",

        "bar_bg": "#2a2a2a",

        "entry_bg": "#000000",

        "sel_bg": "#1a1a1a",

        "line": "#ffffff",

        "line_dim": "#4a4a4a",

        "btn_bg": "#000000",

        "btn_fg": "#ffffff",

        "btn_line": "#ffffff",

    }

    LIGHT = {

        "name": "light",

        "bg": "#f5f5f5",

        "panel": "#ffffff",

        "fg": "#1a1a1a",

        "muted": "#6b6b6b",

        "accent": "#0067c0",

        "ok": "#107c10",

        "warn": "#9d5d00",

        "err": "#c42b1c",

        "log_bg": "#ffffff",

        "log_fg": "#1a1a1a",

        "bar_bg": "#d0d0d0",

        "entry_bg": "#ffffff",

        "sel_bg": "#cce4f7",

        "line": "#c8c8c8",

        "line_dim": "#dcdcdc",

        "btn_bg": "#f0f0f0",

        "btn_fg": "#1a1a1a",

        "btn_line": "#9a9a9a",

    }

class App:

    """主窗口。"""

    def __init__(self, root: tk.Tk) -> None:

        self.root = root

        self.root.title("知到刷课助手")

        self.root.geometry("1320x860")

        self.root.minsize(940, 680)

        self.theme = Theme.DARK

        self._bus = LogPump()

        self._stdout = sys.stdout

        self._running = False

        self._thread: Any = None

        self._session: Any = None

        self._config: Any = None

        self._courses: list[Any] = []

        self._qr_photo: Any = None

        self._qr_dlg: Any = None

        self._rows: dict[str, TaskRow] = {}

        self._row_order: list[str] = []

        self._pending_note = ""

        self._start_time = 0.0

        self._current_homework: str = ""

        self._video_titles: dict[str, str] = {}

        self._active_video_id: str = ""

        # 工作线程不能访问 Tk 变量，这里用普通属性镜像无人值守开关

        self._unattended = False

        self._pending_task: Any = None

        # 随机暂停总时长，用于把 pause 行的倒计时百分比换算成剩余秒数

        self._pause_total = 60

        # 课程列表行：courseId -> Treeview item id

        self._course_items: dict[int, str] = {}

        # 课程名滚动：item -> (全名, 偏移, 可见字符数)

        self._course_marquee: dict[str, tuple[str, int, int]] = {}

        # 当前正在刷的课程（核心层上报的 ETA 归属到它）

        self._active_course_id = 0

        # 课程列表扫描：同一时间只允许一个扫描线程，

        # 否则多个刷新叠在一起，既重复请求服务端又会互相覆盖倒计时

        self._scan_running = False

        self._scan_pending = False

        # 是否正在跑"刷视频"任务：

        # 预计时间倒计时只在真正刷视频时推进，任务停了必须冻结，

        # 否则停掉任务后倒计时还在自己往下走。

        self._video_task_active = False

        # 课程预计时间计划：courseId -> {"video_sec", "pending", "last", "frozen"}

        self._course_plan: dict[int, dict[str, Any]] = {}

        self._build_style()

        # 统一字体：标题滚动与课程名滚动都要按像素量文字宽度

        self._title_font = tkfont.Font(family="Microsoft YaHei UI", size=11)

        try:

            tree_font = self.style.lookup("Treeview", "font") or "TkDefaultFont"

        except Exception:

            tree_font = "TkDefaultFont"

        self._tree_font = tkfont.Font(font=tree_font)

        self._build_ui()

        self._activity = ActivityOverlay(self.root, self.theme)

        self.root.after(100, self._drain)

        self.root.after(260, self._tick_marquee)

        self.root.after(600, self._init_session)

        self.root.after(1000, self._tick_course_eta)

        self.root.after(1000, self._tick_clock)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------- 样式 ----------------

    def _build_style(self) -> None:

        style = ttk.Style()

        self.style = style

        self._setup_fonts()

        self._apply_theme()

    def _setup_fonts(self) -> None:

        """放大全局字号并统一字族。

        Tk 默认 9pt，在 125% 缩放下偏小；这里统一提到 11pt，

        让正文清晰可读。

        """

        import tkinter.font as tkfont

        family = "Microsoft YaHei UI"

        for name in (

            "TkDefaultFont", "TkTextFont", "TkMenuFont",

            "TkHeadingFont", "TkIconFont", "TkTooltipFont",

            "TkFixedFont",

        ):

            try:

                fo = tkfont.nametofont(name)

                fo.configure(family=family, size=11)

            except Exception:

                pass

        try:

            tkfont.nametofont("TkFixedFont").configure(family="Consolas", size=11)

        except Exception:

            pass

    def _apply_theme(self) -> None:

        """全量重绘 ttk 控件外观。

        vista 主题由系统绘制控件，颜色不可控（深色下会出现白底按钮），

        因此统一改用 clam 主题 —— 它完全由 ttk 绘制，可任意定制。

        """

        t = self.theme

        dark = t["name"] == "dark"

        st = self.style

        try:

            st.theme_use("clam")

        except Exception:

            pass

        self.root.configure(bg=t["bg"])

        st.configure(".", background=t["bg"], foreground=t["fg"],

                     troughcolor=t["bg"], fieldbackground=t["bg"],

                     bordercolor=t["line_dim"], darkcolor=t["bg"],

                     lightcolor=t["bg"], focuscolor=t["accent"])

        st.configure("TFrame", background=t["bg"])

        st.configure("TLabel", background=t["bg"], foreground=t["fg"])

        st.configure("TLabelframe", background=t["bg"], bordercolor=t["line_dim"],

                     relief="solid", borderwidth=1)

        st.configure("TLabelframe.Label", background=t["bg"], foreground=t["fg"])

        # 按钮：细线描边、无填充块

        st.configure(

            "TButton",

            background=t["btn_bg"], foreground=t["btn_fg"],

            bordercolor=t["btn_line"], lightcolor=t["btn_bg"], darkcolor=t["btn_bg"],

            relief="solid", borderwidth=1, focuscolor=t["btn_line"],

            padding=(16, 9), anchor="center",

            # clam 主题的按钮默认有 ~143px 最小宽度（不跟文字走），

            # 顶栏十几个按钮会被撑到 2000px；width=0 让按钮贴合文字

            width=0,

        )

        # 按钮刚出现时短暂高亮一下，避免"凭空冒出"的突兀感

        st.configure(

            "Pulse.TButton",

            background=t["sel_bg"], foreground=t["btn_fg"],

            bordercolor=t["accent"], lightcolor=t["sel_bg"], darkcolor=t["sel_bg"],

            relief="solid", borderwidth=1, focuscolor=t["accent"],

            padding=(16, 9), anchor="center", width=0,

        )

        st.map(

            "Pulse.TButton",

            background=[("disabled", t["bg"]), ("pressed", t["sel_bg"]),

                        ("active", t["sel_bg"]), ("hover", t["sel_bg"])],

            foreground=[("disabled", t["muted"]), ("active", t["btn_fg"])],

            bordercolor=[("disabled", t["muted"]), ("active", t["accent"]),

                         ("hover", t["accent"])],

        )

        st.map(

            "TButton",

            background=[("disabled", t["bg"]), ("pressed", t["sel_bg"]),

                        ("active", t["sel_bg"]), ("hover", t["sel_bg"])],

            foreground=[("disabled", t["muted"]), ("active", t["btn_fg"])],

            bordercolor=[("disabled", t["muted"]), ("active", t["accent"]),

                         ("hover", t["accent"])],

            lightcolor=[("pressed", t["sel_bg"])],

            darkcolor=[("pressed", t["sel_bg"])],

        )

        # clam 主题的勾选框由 indicatorbackground / indicatorforeground 绘制。

        # 注意：selected 状态下 indicatorbackground 仍需为背景色，

        # 否则 clam 会把整个 indicator 涂成选中色，看起来像一块色块压住文字。

        st.configure(

            "TCheckbutton",

            background=t["bg"], foreground=t["fg"],

            focuscolor=t["accent"],

            indicatorbackground=t["bg"],

            indicatorforeground=t["accent"],

            bordercolor=t["line_dim"],

            lightcolor=t["bg"], darkcolor=t["bg"],

            padding=(2, 4),

        )

        st.map(

            "TCheckbutton",

            background=[("active", t["bg"])],

            foreground=[("disabled", t["muted"])],

            indicatorbackground=[("selected", t["bg"]), ("active", t["bg"]),

                                 ("disabled", t["bg"])],

            indicatorforeground=[("disabled", t["muted"]), ("selected", t["accent"]),

                                 ("active", t["accent"])],

        )

        st.configure("TEntry", fieldbackground=t["entry_bg"], foreground=t["fg"],

                     bordercolor=t["line_dim"], lightcolor=t["entry_bg"],

                     darkcolor=t["entry_bg"], insertcolor=t["fg"], borderwidth=1)

        st.map("TEntry", bordercolor=[("focus", t["accent"])],

               lightcolor=[("focus", t["entry_bg"])],

               darkcolor=[("focus", t["entry_bg"])])

        st.configure("TCombobox", fieldbackground=t["entry_bg"], background=t["btn_bg"],

                     foreground=t["fg"], bordercolor=t["line_dim"],

                     lightcolor=t["entry_bg"], darkcolor=t["entry_bg"],

                     arrowcolor=t["fg"], borderwidth=1)

        st.map("TCombobox", fieldbackground=[("readonly", t["entry_bg"])],

               bordercolor=[("focus", t["accent"])],

               arrowcolor=[("disabled", t["muted"])])

        st.configure("Treeview", background=t["panel"], fieldbackground=t["panel"],

                     foreground=t["fg"], bordercolor=t["line_dim"],

                     lightcolor=t["bg"], darkcolor=t["bg"], borderwidth=1,

                     rowheight=32)

        st.map("Treeview", background=[("selected", t["sel_bg"])],

               foreground=[("selected", t["fg"])])

        st.configure("Treeview.Heading", background=t["bg"], foreground=t["fg"],

                     bordercolor=t["line_dim"], lightcolor=t["bg"], darkcolor=t["bg"],

                     relief="flat", borderwidth=1, padding=(4, 6))

        st.map("Treeview.Heading",

               background=[("active", t["sel_bg"])],

               foreground=[("active", t["fg"])])

        st.configure("Vertical.TScrollbar", background=t["bg"], troughcolor=t["bg"],

                     bordercolor=t["bg"], arrowcolor=t["fg"], darkcolor=t["bg"],

                     lightcolor=t["bg"])

        st.map("Vertical.TScrollbar", background=[("active", t["line_dim"])])

        # 下拉列表（ Combobox 弹出层由 Tk 绘制，需单独设置）

        try:

            self.root.option_add("*TCombobox*Listbox.background", t["entry_bg"])

            self.root.option_add("*TCombobox*Listbox.foreground", t["fg"])

            self.root.option_add("*TCombobox*Listbox.selectBackground", t["accent"])

            self.root.option_add("*TCombobox*Listbox.selectForeground", t["bg"])

        except Exception:

            pass

        # 标题栏需在窗口真正显示后再设置，见 _schedule_titlebar

        self._schedule_titlebar(dark)

    def _schedule_titlebar(self, dark: bool) -> None:

        """窗口显示后再设置标题栏深色，并重试几次确保生效。"""

        def attempt(n: int) -> None:

            self._apply_titlebar(dark)

            if n > 0:

                self.root.after(250, attempt, n - 1)

        self.root.after(120, attempt, 3)

    def _apply_titlebar(self, dark: bool) -> None:

        """把 Windows 标题栏切成深色（DWM 属性，Win11 22000+ 用 20，旧版用 19）。

        关键：必须拿到真正的顶层窗口 HWND。root.winfo_id() 返回的是 Tk 内部

        窗口，对它调用 DWM 不生效；root.wm_frame() 才返回真正的顶层句柄。

        """

        try:

            import ctypes

            frame = self.root.wm_frame()

            hwnd = int(frame, 16) if frame else 0

            if not hwnd:

                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())

            if not hwnd:

                return

            # 属性 20/19 = USE_IMMERSIVE_DARK_MODE（标题栏深色）

            value = ctypes.c_int(1 if dark else 0)

            for attr in (20, 19):

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(attr),

                    ctypes.byref(value), ctypes.sizeof(value)

                )

            # 属性 34 = MICA_EFFECT，35 = SYSTEMBACKDROP_TYPE

            # 单独设置深色属性在 Win11 上不生效，必须配合背景材质一起设。

            if dark:

                mica = ctypes.c_int(1)

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(34),

                    ctypes.byref(mica), ctypes.sizeof(mica)

                )

                backdrop = ctypes.c_int(2)  # 2 = Mica（跟随系统深浅色）

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(35),

                    ctypes.byref(backdrop), ctypes.sizeof(backdrop)

                )

                # 深色下把 Mica 压成纯黑，避免半透明灰底

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(35),

                    ctypes.byref(ctypes.c_int(3)), ctypes.sizeof(ctypes.c_int(3))

                )

            else:

                # 还原为不透明（关闭背景材质）

                zero = ctypes.c_int(0)

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(35),

                    ctypes.byref(zero), ctypes.sizeof(zero)

                )

                ctypes.windll.dwmapi.DwmSetWindowAttribute(

                    ctypes.c_void_p(hwnd), ctypes.c_int(34),

                    ctypes.byref(zero), ctypes.sizeof(zero)

                )

            self.root.update_idletasks()

        except Exception:

            pass

    # ---------------- 界面 ----------------

    def _build_ui(self) -> None:

        t = self.theme

        bar = ttk.Frame(self.root, padding=(10, 8))

        bar.pack(fill="x")

        self.bar = bar

        self.action_buttons: list[ttk.Button] = []

        # 顶栏按"优先级"动态收纳：窗口变窄时先保住关键按钮，

        # 宽度够了再按完整顺序补齐，补齐瞬间给一次轻提示动效。

        self._tool_items: list[dict[str, Any]] = []

        self._tool_visible: set[int] = set()

        self._tool_ready = False

        self.bar_left = ttk.Frame(bar)

        self.bar_left.pack(side="left")

        self.bar_right = ttk.Frame(bar)

        self.bar_right.pack(side="right")

        def add_tool(text: str, cmd: Any, group: tk.Widget, prio: int) -> ttk.Button:

            """登记一个工具栏按钮：prio 越小越优先保留。"""

            b = ttk.Button(group, text=text, command=cmd)

            self._tool_items.append({"w": b, "group": group, "prio": prio})

            return b

        # 左侧组（视觉顺序 = 打包顺序）

        self.refresh_btn = add_tool("刷新课程", self._on_fetch, self.bar_left, 0)

        self.action_buttons.append(self.refresh_btn)

        self.stop_btn = add_tool("停止任务", self._on_stop, self.bar_left, 1)

        self.stop_btn.state(["disabled"])

        # 右侧组：优先级按「刷新课程 > 停止任务 > 浏览器导入类 > 登出」排

        for text, cmd, prio in (


            ("登录浏览器", self._open_session_browser, 2),

            ("导入登录态", self._on_import_browser_session, 3),

            ("登出", self._on_logout, 4),

            ("当前账号", self._on_show_account, 8),


        ):

            btn = add_tool(text, cmd, self.bar_right, prio)

            if text.startswith("无人值守"):

                self.unattend_btn = btn

        # 扫码 / 密码登录 / 自动过码

        self.qr_btn = add_tool("扫码登录", self._on_login, self.bar_left, 5)

        self.action_buttons.append(self.qr_btn)


        self.cap_btn = add_tool("自动过码", self._on_enable_captcha, self.bar_left, 7)

        self.action_buttons.append(self.cap_btn)

        # 账号快捷切换：顶栏下拉，随时切账号

        self.acct_combo = ttk.Combobox(self.bar_right, width=10, state="readonly")



        self.theme_btn = ttk.Button(self.bar_right, text="浅色", command=self._toggle_theme)

        self._tool_items.append(

            {"w": self.theme_btn, "group": self.bar_right, "prio": 11}

        )

        self._layout_toolbar()

        # 状态显示放在右侧面板标题行：顶栏 7 个按钮已占满，放这里才看得清

        self._status_text = "初始化中…"

        # 主体：左右分栏。左侧固定宽度、右侧自适应，分隔处不可拖动，

        # 避免每次启动/缩放后按钮被遮挡。

        body = ttk.Frame(self.root)

        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        body.columnconfigure(0, weight=0)

        body.columnconfigure(1, weight=1)

        body.rowconfigure(0, weight=1)

        # 左侧固定宽度：width + pack_propagate(False) 才能真正锁死，

        # 只用 minsize 会被内部控件撑开。

        # 左栏宽度按窗口比例动态计算，这里给初值

        LEFT_W = 560

        self._left_width = LEFT_W

        self._task_title_w = 220

        left = ttk.Frame(body, padding=6, width=LEFT_W)

        left.grid(row=0, column=0, sticky="nsw")

        left.grid_propagate(False)

        left.pack_propagate(False)

        right = ttk.Frame(body, padding=6)

        right.grid(row=0, column=1, sticky="nsew")

        self.left = left

        self.right = right

        # 窗口尺寸变化时重排：左右比例、列显示、工具栏收纳一起处理

        self.root.bind("<Configure>", self._on_root_resize)

        ttk.Label(left, text="课程列表", font=("Microsoft YaHei UI", 12, "bold")).pack(

            anchor="w")

        # Treeview 固定行高 + 滚动条用 grid 排布（pack 顺序错会让滚动条被挤掉）

        tf = ttk.Frame(left)

        tf.pack(fill="x", pady=(4, 0))

        cols = ("name", "id", "recruit", "state", "eta")

        self.tree = ttk.Treeview(

            tf, columns=cols, show="headings", selectmode="browse", height=4

        )

        # 列宽总和必须落在 Treeview 实际宽度内，否则最后一列会被裁掉

        # 列宽按实际字体测量：写死宽度会在不同字号下裁掉表头或内容。

        # 表头是粗体（Treeview.Heading 字体），要单独量一次。

        body_font = tkfont.Font(

            font=self.style.lookup("Treeview", "font") or "TkDefaultFont"

        )

        head_font = tkfont.Font(

            font=self.style.lookup("Treeview.Heading", "font") or "TkDefaultFont"

        )

        # 表头是粗体且有额外内边距，留 16px；

        # 五列宽度合计必须 <= Treeview 实际宽度，否则最后一列被裁掉

        def _cw(text: str, font: tkfont.Font, minimum: int = 0) -> int:

            return max(minimum, font.measure(text) + 10)

        widths = {

            "name": max(130, _cw("课程名称", head_font)),

            "id": _cw("courseId", head_font),

            "recruit": _cw("recruitId", head_font),

            "state": max(_cw("作业状态", head_font), _cw("11/11 已提交", body_font)),

            "eta": max(_cw("视频预计时间", head_font), _cw("12:34:56", body_font)),

        }

        self._col_w = dict(widths)

        for key, title in (

            ("name", "课程名称"),

            ("id", "courseId"),

            ("recruit", "recruitId"),

            ("state", "作业状态"),

            ("eta", "视频预计时间"),

        ):

            self.tree.heading(key, text=title, anchor="center")

            # 课程名称列不可压缩（minwidth=width 且 stretch=False），

            # 空间不够时由其余列被挤压；每列内容居中显示

            self.tree.column(

                key,

                width=widths[key],

                minwidth=60 if key == "name" else 40,

                anchor="center",

                stretch=False,

            )

        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)

        hsb = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)

        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")

        vsb.grid(row=0, column=1, sticky="ns")

        hsb.grid(row=1, column=0, sticky="ew")

        tf.columnconfigure(0, weight=1)

        self.tree.tag_configure("odd", background=t["bg"])

        # 参数区：每项独占一行，适配左侧 500px 固定宽度

        # （多列横向排布会被裁掉右侧的输入框）

        opts = ttk.LabelFrame(left, text="参数", padding=8)

        opts.pack(fill="x", pady=(10, 0))

        opts.columnconfigure(1, weight=1)

        def row(label: str, widget: tk.Widget, r: int) -> None:

            ttk.Label(opts, text=label).grid(row=r, column=0, sticky="w", pady=3)

            widget.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=3)

        self.speed = ttk.Combobox(opts, values=["1.0", "1.25", "1.5", "1.75", "2.0"], width=8)

        self.speed.current(2)

        self.speed.bind("<<ComboboxSelected>>", self._on_speed_change)

        row("倍速", self.speed, 0)

        self.limit = ttk.Entry(opts, width=10)

        self.limit.insert(0, "0")

        row("时长上限(分钟, 0=不限)", self.limit, 1)

        self.pause_sec = ttk.Entry(opts, width=10)

        self.pause_sec.insert(0, "60")

        row("随机暂停(秒, 0=关闭)", self.pause_sec, 2)

        self.cap_retry = ttk.Entry(opts, width=10)

        self.cap_retry.insert(0, "60")

        row("验证码重试间隔(秒)", self.cap_retry, 3)

        self._submit = tk.BooleanVar(value=True)

        self._redo = tk.BooleanVar(value=True)

        self._skip_cap = tk.BooleanVar(value=True)

        ttk.Checkbutton(opts, text="考试答题后提交", variable=self._submit).grid(

            row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Checkbutton(opts, text="允许重做未达标作业", variable=self._redo).grid(

            row=5, column=0, columnspan=2, sticky="w")

        ttk.Checkbutton(opts, text="验证码失败时跳过该任务继续", variable=self._skip_cap).grid(

            row=6, column=0, columnspan=2, sticky="w")

        # 账号密码的输入框在顶栏「无人值守」设置窗口里，

        # 这里只保留隐藏的变量载体，供快照与配置读写使用。

        self.acct = ttk.Entry(opts)

        self.pwd = ttk.Entry(opts)

        self._auto_login = tk.BooleanVar(value=False)

        ttk.Label(

            opts,

            text="账号密码 / 无人值守：点右上角「无人值守」设置",

            foreground=t["muted"],

        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))

        # 按钮从 row=8 起，绝不与上方标签同排（曾因同排导致遮挡）

        b1 = ttk.Button(opts, text="开始刷视频", command=self._on_play)

        b1.grid(row=8, column=0, sticky="ew", pady=(10, 4))

        b2 = ttk.Button(opts, text="开始做作业", command=self._on_homework)

        b2.grid(row=8, column=1, sticky="ew", padx=(8, 0), pady=(10, 4))

        b3 = ttk.Button(opts, text="开始做考试", command=self._on_exam)

        b3.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        self.action_buttons.extend([b1, b2, b3])

        # 右侧：任务进度 + 日志

        hdr = ttk.Frame(right)

        hdr.pack(fill="x")

        ttk.Label(hdr, text="任务进度", font=("Microsoft YaHei UI", 12, "bold")).pack(

            side="left")

        self.status = ttk.Label(hdr, text="初始化中…", foreground=t["muted"])

        self.status.pack(side="right")

        taskf = ttk.Frame(right)

        taskf.pack(fill="both", expand=True, pady=(4, 6))

        self.task_canvas = tk.Canvas(taskf, highlightthickness=0, borderwidth=0,

                                     bg=t["bg"], height=210)

        tscb = ttk.Scrollbar(taskf, orient="vertical", command=self.task_canvas.yview)

        self.task_sb = tscb

        self.task_inner = tk.Frame(self.task_canvas, bg=t["bg"])

        self.task_win = self.task_canvas.create_window((0, 0), window=self.task_inner, anchor="nw")

        self.task_canvas.configure(yscrollcommand=tscb.set)

        self.task_canvas.pack(side="left", fill="both", expand=True)

        tscb.pack(side="right", fill="y")

        # Canvas 默认不响应鼠标滚轮，必须显式绑定，否则任务区滚不动

        self.task_canvas.bind("<MouseWheel>", self._on_task_wheel)

        self.task_inner.bind("<MouseWheel>", self._on_task_wheel)

        self.task_inner.bind("<Configure>", lambda e: self._sync_scrollregion())

        # 内嵌窗口宽度要扣掉右侧滚动条，否则任务行（进度条）会压在滚动条下面

        def _sync_task_width(e: Any) -> None:

            try:

                sb_w = self.task_sb.winfo_width()

            except Exception:

                sb_w = 0

            self.task_canvas.itemconfigure(

                self.task_win, width=max(1, e.width - sb_w)

            )

        self.task_canvas.bind("<Configure>", _sync_task_width)

        ttk.Label(right, text="运行日志", font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")

        logf = ttk.Frame(right)

        logf.pack(fill="both", expand=True, pady=(4, 0))

        self.log = tk.Text(logf, wrap="none", bg=t["log_bg"], fg=t["log_fg"],

                           insertbackground=t["fg"], relief="flat",

                           highlightthickness=0, borderwidth=0,

                           font=("Microsoft YaHei UI", 11))

        self.log.pack(side="left", fill="both", expand=True)

        lsb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)

        self.log.configure(yscrollcommand=lsb.set)

        lsb.pack(side="right", fill="y")

        self.log.configure(state="disabled")

    # ---------------- 主题切换 ----------------

    def _toggle_theme(self) -> None:

        self.theme = Theme.LIGHT if self.theme["name"] == "dark" else Theme.DARK

        t = self.theme

        self._apply_theme()

        self.task_canvas.configure(bg=t["bg"])

        self.task_inner.configure(bg=t["bg"])

        self.log.configure(bg=t["log_bg"], fg=t["log_fg"],

                           insertbackground=t["fg"], highlightbackground=t["bg"])

        self.theme_btn.config(text="深色" if t["name"] == "light" else "浅色")

        try:

            self._activity.apply_theme(t)

        except Exception:

            pass

        for row in self._rows.values():

            row.frame.configure(bg=t["bg"])

            row.bar_bg.configure(bg=t["bg"], highlightthickness=0)

            row.bar_bg.itemconfigure(row._bar_bg_rect, fill=t["bar_bg"])

            row.bar_bg.itemconfigure(row._bar_rect, fill=t["accent"])

            row.title_box.config(bg=t["bg"])

            row.title_label.config(bg=t["bg"], fg=t["fg"])

            row.pct_label.config(bg=t["bg"], fg=t["fg"])

            row.time_label.config(bg=t["bg"], fg=t["muted"])

            row.state_label.config(bg=t["bg"])

        self._schedule_titlebar(t["name"] == "dark")

    # ---------------- 输出分发 ----------------

    def _drain(self) -> None:

        try:

            while True:

                kind, text = self._bus.q.get_nowait()

                if kind == "progress":

                    self._handle_progress(text)

                elif kind == "qr":

                    self._show_qr_image(text)

                elif kind == "open_qr":

                    self._open_qr_dialog(text or "扫码登录")

                elif kind == "captcha_fp":

                    self._append_log(f"fp 采集成功（{len(text)} 字符）")

                    cb = getattr(self, "_captcha_fp_box", None)

                    if cb is not None:

                        try:

                            cb.delete(0, "end")

                            cb.insert(0, text)

                        except Exception:

                            pass

                elif kind == "captcha_msg":

                    self._append_log(str(text))

                elif kind == "start_qr_login":

                    # 开窗 + 排队拉起扫码任务（等当前密码登录任务彻底结束）

                    self._open_qr_dialog(text or "扫码登录")

                    self._start_bg(self._task_login, "扫码登录")

                elif kind == "login_ok":

                    self._session = None  # 强制下次重新校验

                    # 换了账号：课程 id 可能重复，先清掉旧账号的剩余时间计划

                    self._reset_course_state()

                    self._close_qr_dialog()

                    self._append_log("登录成功，正在刷新课程列表…")

                    self.status.config(text="已登录", foreground=self.theme["ok"])

                    # 登录任务本身仍占用 _running，直接调用会被忙碌守卫拦下，

                    # 因此延迟到任务收尾后再拉取。

                    self.root.after(1200, self._refresh_after_login)

                elif kind == "activity":

                    msg, pct = text

                    if "已刷新" in msg or "已完成" in msg:
                        self._activity.done(msg)
                    else:
                        self._activity.show(msg, "操作执行中", pct=pct)

                elif kind == "course_row":

                    cid, state, video_sec, pending = text

                    self._update_course_row(cid, state, video_sec, pending)

                elif kind == "relogin_refresh":

                    threading.Thread(

                        target=self._relogin_then_refresh, daemon=True

                    ).start()

                elif kind == "session_lost":

                    # 会话失效：丢弃内存中的 session，强制下次重新校验

                    self._session = None

                    self._append_log(

                        f"⚠ {text}——请点击「扫码登录」重新登录后再继续"

                    )

                    self.status.config(text=text, foreground=self.theme["err"])

                else:

                    self._append_log(text)

        except queue.Empty:

            pass

        self.root.after(100, self._drain)

    def _append_log(self, text: str) -> None:

        # 工作线程不能直接操作 Tk：转成队列消息，由主线程渲染。

        import threading as _th

        if _th.current_thread() is not _th.main_thread():

            self._bus.q.put(("log", text))

            return

        for raw in text.replace("\r", "\n").split("\n"):

            line = strip_ansi(raw).rstrip()

            if not line.strip():

                continue

            self._capture_context(line)

            self.log.configure(state="normal")

            self.log.insert("end", line + "\n")

            self.log.see("end")

            self.log.configure(state="disabled")

    def _capture_context(self, line: str) -> None:

        """从日志行里识别当前作业名、视频名与状态，用于任务条标题/状态。"""

        m = re.search(r"作业:\s*(.+?)\s*$", line)

        if m and "[" in line:

            name = m.group(1).strip()

            self._current_homework = name

            row = self._rows.get(f"hw:{name}")

            if row is not None:

                row.set_title(name)

            return

        m2 = re.search(r"课时:\s*(.+?)\s*$", line)

        if m2:

            vid = self._active_video_id

            if vid:

                name = m2.group(1).strip()

                self._video_titles[vid] = name

                row = self._rows.get(f"v:{vid}")

                if row is not None:

                    row.set_title(name)

            return

        # 作业完成标志：完成: {作业名} {得分率}% / 未达标: ...

        mc = re.search(r"(完成|未达标):\s*(.+?)\s*([\d.]+)%", line)

        if mc and ("[" in line or "完成" in line):

            done = mc.group(1) == "完成"

            name = mc.group(2).strip()

            row = self._rows.get(f"hw:{name}")

            if row is not None:

                row.finished = True

                row.set_state(

                    f"达标 {mc.group(3)}%" if done else f"未达标 {mc.group(3)}%",

                    self.theme["ok"] if done else self.theme["warn"],

                )

                if done:

                    row.set_pct(100.0)

            return

        # 状态：跳过(已完成)/跳过(时间限制)/视频失败 等

        for marker, state, color in (

            ("跳过(累计已达标)", "已达标", "ok"),

            ("跳过(已完成)", "已完成", "ok"),

            ("跳过(时间限制)", "超时", "warn"),

            ("视频失败", "失败", "err"),

        ):

            if marker in line:

                vid = self._active_video_id

                if vid:

                    name = line.split(":", 1)[-1].split("-")[0].strip() if ":" in line else ""

                    if name:

                        self._video_titles[vid] = name

                    row = self._rows.get(f"v:{vid}")

                    if row is not None:

                        if name:

                            row.set_title(name)

                        row.set_state(state, self.theme[color])

                return

    def _handle_progress(self, text: str) -> None:

        """解析进度行，只更新对应任务条，不写入日志。

        三类进度行：

        - playing {vid} [..] x%  → 视频自身的观看进度，更新该视频任务条

        - answering [..] x%      → 同一视频正卡在弹窗答题，更新同一行并标注状态

        - pause [..] x%          → 同一视频的随机暂停倒计时，**只改状态不改百分比**

                                  （它的 x% 是剩余秒数占比，混进进度条会倒退）

        - [{..}] x% [题型] 题干  → 整份作业的进度，按作业名建一条

        """

        for raw in text.replace("\r", "\n").split("\n"):

            line = strip_ansi(raw).strip()

            if not line:

                continue

            if any(marker in line for marker in SKIP_LINE_MARKERS):

                continue

            # done 行：核心层显式告知该视频已刷完

            dm = DONE_RE.match(line)

            if dm:

                self._mark_video_done(dm.group("vid"), dm)

                continue

            # ETA 行：整门课剩余时间预估，刷新课程列表对应行

            em = ETA_RE.match(line)

            if em:

                self._apply_course_eta(int(em.group("sec")))

                self._append_log(line)

                continue

            m = BAR_RE.search(line)

            if not m:

                continue

            pct = float(m.group("pct"))

            vm = VIDEO_RE.match(line)

            if vm:

                vid = vm.group("vid")

                self._active_video_id = vid

                key = f"v:{vid}"

                title = self._video_titles.get(vid, f"视频 {vid}")

                self._ensure_row(key, title, "")

                row = self._rows.get(key)

                if row is not None:

                    # 已完成的视频不再回退成"播放中"：

                    # 核心层播完会重打一次进度行（保持进度条在底部），

                    # 无条件改状态就会停在"播放中"

                    if not row.finished:

                        # _update_row 在 pct>=100 时会把状态置为"完成"，

                        # 这时不能再覆盖回"播放中"

                        self._update_row(key, pct)

                        if row.pct < 100.0:

                            row.set_state("播放中", self.theme["accent"])

                    self._apply_row_time(row, line)

                    self._activity.hide()

                continue

            sm = SUBSTATE_RE.match(line)

            if sm:

                # 子状态：归并到当前视频的任务行

                vid = self._active_video_id

                if not vid:

                    continue

                key = f"v:{vid}"

                row = self._rows.get(key)

                if row is None:

                    continue

                if row.finished:

                    self._apply_row_time(row, line)

                    continue

                action = sm.group("action")

                if action == "answering":

                    # 答题等待期观看进度冻结，百分比仍可安全更新

                    self._update_row(key, pct)

                    row.set_state("答题中", self.theme["warn"])

                else:

                    # pause 携带的是倒计时，绝不写入进度条，只提示剩余时间

                    remain = round(self._pause_total * pct / 100.0)

                    row.set_state(f"暂停{remain}s", self.theme["warn"])

                self._apply_row_time(row, line)

                # 暂停 / 答题期间视频进度不前进：累计到课程计划的冻结时间里

                plan = (

                    self._course_plan.get(int(self._active_course_id))

                    if self._active_course_id

                    else None

                )

                if plan is not None:

                    plan["frozen"] += 1.0

                continue

            hm = HOMEWORK_RE.match(line)

            if hm:

                # 作业进度是整份作业的百分比，按作业名建一条

                name = self._current_homework or "作业"

                key = f"hw:{name}"

                qtext = hm.group("q").strip()

                # 去掉 zhs 补的省略号与首尾空白，避免标题里出现残缺括号

                if qtext.endswith("..."):

                    qtext = qtext[:-3].rstrip()

                title = f"{name} — {hm.group('qt')} {qtext}" if qtext else name

                self._ensure_row(key, title, "")

                row = self._rows.get(key)

                if row is not None:

                    # 已完成的作业不再被后续进度行拉回"答题中"

                    if not row.finished:

                        self._update_row(key, pct)

                        row.set_state("答题中", self.theme["accent"])

                self._activity.hide()

                continue

            # 兜底：无法识别的格式一律写日志，不再新建任务行。

            # 之前在这里建行会导致每道题多出一条带进度条阶梯的垃圾行，

            # 且百分比冻结在创建时刻，看起来像"进度卡住不动"。

            self._append_log(line)

    def _on_task_wheel(self, event: Any) -> None:

        """任务进度区滚轮滚动。"""

        if getattr(event, "num", None) == 4:

            delta = -1

        elif getattr(event, "num", None) == 5:

            delta = 1

        else:

            delta = -1 if (event.delta or 0) > 0 else 1

        self.task_canvas.yview_scroll(delta, "units")

        return "break"

    def _bind_wheel(self, widget: Any) -> None:

        """递归给控件及其子控件绑定滚轮。"""

        try:

            widget.bind("<MouseWheel>", self._on_task_wheel)

        except Exception:

            pass

        for child in widget.winfo_children():

            self._bind_wheel(child)

    def _ensure_row(self, key: str, title: str, sub: str) -> TaskRow:

        row = self._rows.get(key)

        if row is None:

            row = TaskRow(self.task_inner, key, title, self.theme, self._title_font)

            self._rows[key] = row

            self._row_order.append(key)

            # 新任务条自动滚到底部，避免"新进度在看不见的地方"。

            # 必须先同步 scrollregion：只靠 task_inner 的 <Configure> 回调会留下

            # 上一个任务的高度，视图停在旧底部，新行落在视口外看不见。

            self.task_canvas.update_idletasks()

            self._sync_scrollregion()

            self.task_canvas.yview_moveto(1.0)

            self._bind_wheel(row.frame)
            row.set_title_width(getattr(self, "_task_title_w", 220))

        elif sub:

            row.set_title(sub)

        return row

    def _sync_scrollregion(self) -> None:

        """把画布的 scrollregion 同步到当前内容的真实尺寸。

        之前只依赖 task_inner 的 <Configure> 回调：任务切换时旧行被销毁、

        新行还没撑开画布，scrollregion 仍是旧任务的高度，视图也停在旧底部，

        于是新任务的进度条全部落在视口外——界面看起来"任务进度区不显示"。

        """

        try:

            bbox = self.task_canvas.bbox("all")

        except Exception:

            bbox = None

        if bbox:

            self.task_canvas.configure(scrollregion=bbox)

    def _apply_row_time(self, row: Any, line: str) -> None:

        """把进度行里的剩余内容时间（v=246s）写到任务行。

        显示内容时间而不是墙钟时间：内容时间随倍速递减，

        2 倍速时每秒掉 2 秒，能直观看出倍速有没有生效

        （墙钟剩余时间在任何倍速下都是每秒减 1，看不出倍速）。

        """

        m = CONTENT_SUFFIX_RE.search(line)

        if not m:

            return

        try:

            row.set_time("内容 " + format_short(int(m.group("sec"))))

        except Exception:

            pass

    def _apply_course_eta(self, seconds: int) -> None:

        """核心层上报整门课剩余时间：刷新课程列表对应行，并校准本地计划。

        核心层每刷完一个视频会给出一次准确值，用它重设本地推算的基线，

        本地推算只在两次校准之间做平滑递减。

        """

        cid = self._active_course_id

        if not cid:

            return

        item = self._course_items.get(int(cid))

        if not item:

            return

        plan = self._course_plan.get(int(cid))

        if plan is not None:

            speed = self._current_speed()

            pf = 1.0 + max(0.0, self._pause_chance() * self._pause_seconds())

            raw = max(

                0.0,

                float(seconds) - plan["pending"] * ETA_VIDEO_OVERHEAD_SECONDS,

            )

            plan["video_sec"] = raw / max(pf, 1e-6) * speed

            plan["last"] = time.time()

            plan["frozen"] = 0.0

        try:

            values = list(self.tree.item(item, "values"))

        except Exception:

            return

        if len(values) < 5:

            return

        values[4] = format_duration(max(0, int(seconds)))

        self.tree.item(item, values=values)

    def _mark_video_done(self, vid: str, m: Any = None) -> None:

        """核心层报告视频已刷完：状态改成"完成"，不再停在"播放中"。

        同时用核心层回传的最新剩余量校准本地计划（本地推算只用于两次校准

        之间的平滑递减）。

        """

        row = self._rows.get(f"v:{vid}")

        if row is not None:

            row.finished = True

            row.set_pct(100.0)

            row.set_state("完成", self.theme["ok"])

            row.set_time("0:00")

        cid = self._active_course_id

        if not cid:

            return

        plan = self._course_plan.get(int(cid))

        if plan is None:

            return

        if m is not None:

            try:

                vsec = m.group("vsec")

                pend = m.group("pend")

                if vsec is not None:

                    plan["video_sec"] = float(vsec)

                if pend is not None:

                    plan["pending"] = int(pend)

                plan["last"] = time.time()

                plan["frozen"] = 0.0

            except Exception:

                pass

        else:

            plan["pending"] = max(0, plan["pending"] - 1)

        self._refresh_course_cell(int(cid))

    def _update_row(self, key: str, pct: float) -> None:

        row = self._rows.get(key)

        if row is None:

            return

        row.set_pct(pct)

        if pct >= 100.0:

            row.set_state("完成", self.theme["ok"])

    def _clear_tasks(self) -> None:

        for key in list(self._row_order):

            row = self._rows.pop(key, None)

            if row is not None:

                row.destroy()

        self._row_order.clear()

        # 清空后把 scrollregion 与视图一起复位，否则新任务会被顶到视口外

        self.task_canvas.update_idletasks()

        self._sync_scrollregion()

        self.task_canvas.yview_moveto(0.0)

    # ---------------- 响应式布局 ----------------

    def _layout_toolbar(self, event: Any = None) -> None:

        """按可用宽度安排顶栏按钮。

        空间不足时按优先级保留：刷新课程 > 停止任务 > 浏览器导入类 > 登出 …

        宽度足够时其余按钮按完整顺序补齐；补齐的那一瞬给一次高亮动效，

        避免按钮凭空出现。

        """

        bar = self.bar

        width = bar.winfo_width()

        if width <= 1:

            return

        # 左右留白必须算进去：按钮不能直接贴在窗口边缘

        avail = width - 36

        used = 0

        keep: set[int] = set()

        for item in sorted(self._tool_items, key=lambda it: it["prio"]):

            need = item["w"].winfo_reqwidth() + 8  # 含左右间距

            if used + need > avail:

                continue

            used += need

            keep.add(id(item))

        if keep == self._tool_visible:

            # 只是窗口尺寸变化：排布没变就别重排，避免拖动窗口时闪烁

            bar.update_idletasks()

            if bar.winfo_reqwidth() <= width:

                return

        keep = self._apply_toolbar(keep)

        # 复核：估算与实际有偏差时，撤掉优先级最低的一个再排

        for _ in range(4):

            bar.update_idletasks()

            if bar.winfo_reqwidth() <= width:

                break

            low = [it for it in self._tool_items if id(it) in keep]

            if not low:

                break

            victim = max(low, key=lambda it: it["prio"])

            keep.discard(id(victim))

            keep = self._apply_toolbar(keep)

        if self._tool_ready:

            for item in self._tool_items:

                if id(item) in keep and id(item) not in self._tool_visible:

                    self._pulse(item["w"])

        self._tool_ready = True

        self._tool_visible = keep

    def _apply_toolbar(self, keep: set[int]) -> set[int]:

        """按给定集合重排顶栏（集合内保持原有视觉顺序）。"""

        for item in self._tool_items:

            item["w"].pack_forget()

        for item in self._tool_items:

            if id(item) in keep:

                item["w"].pack(side="left", padx=3)

        self.bar.update_idletasks()

        return keep

    def _pulse(self, widget: tk.Widget) -> None:

        """按钮刚出现时的轻提示：短暂高亮后复原。"""

        if not isinstance(widget, ttk.Button):

            return

        try:

            widget.configure(style="Pulse.TButton")

        except Exception:

            return

        self.root.after(320, lambda: self._unpulse(widget))

    def _unpulse(self, widget: tk.Widget) -> None:

        try:

            widget.configure(style="TButton")

        except Exception:

            pass

    def _on_root_resize(self, event: Any = None) -> None:

        """窗口尺寸变化时统一重排：左右比例、课程列、任务行标题、工具栏。"""

        width = self.root.winfo_width()

        if width <= 1:

            return

        # 左侧课程列表占 46%，整体略偏右，课程名能拿到更多空间

        target = max(420, min(860, int(width * 0.46)))

        if target != getattr(self, "_left_width", 0):

            self._left_width = target

            try:

                self.left.configure(width=target)

            except Exception:

                pass

            self._update_course_columns(target)

        right_w = max(320, width - target - 40)

        title_w = max(110, min(300, int(right_w * 0.30)))

        if title_w != getattr(self, "_task_title_w", 0):

            self._task_title_w = title_w

            for row in list(self._rows.values()):

                row.set_title_width(title_w)

        self._layout_toolbar()

        try:

            self._activity.relayout()

        except Exception:

            pass

    def _update_course_columns(self, pane_w: int) -> None:

        """按课程列表宽度决定显示哪些列：窄屏先藏 ID 列，把空间让给课程名。"""

        try:

            show_ids = pane_w >= 540

            # 窄屏用短表头，把宽度让给课程名

            self.tree.heading("eta", text="视频预计时间" if pane_w >= 560 else "预计时间")

            for col in ("id", "recruit"):

                want = self._col_w.get(col, 80) if show_ids else 0

                if int(self.tree.column(col, "width")) != want:

                    self.tree.column(col, width=want, stretch=False)

            # 名称列宽度变了，滚动显示的可视字符数要跟着重算

            for item, (full, _off, _chars) in list(self._course_marquee.items()):

                self._setup_course_marquee(item, full)

        except Exception:

            pass

    def _tick_marquee(self) -> None:

        """滚动显示过长的课程名与任务标题。"""

        # 列宽被拖拽/缩放改变后，必须重算可见字符数，否则显示空间不会跟着变
        try:
            col_w = int(self.tree.column("name", "width"))
        except Exception:
            col_w = 0
        if col_w and col_w != getattr(self, "_last_name_w", 0):
            self._last_name_w = col_w
            for _item, (_full, _o, _c) in list(self._course_marquee.items()):
                try:
                    self._setup_course_marquee(_item, _full)
                except Exception:
                    self._course_marquee.pop(_item, None)

        for row in list(self._rows.values()):

            row.advance_title()

        for item, (full, off, chars) in list(self._course_marquee.items()):

            if not full or chars <= 0:

                continue

            off = (off + 1) % len(full)

            self._course_marquee[item] = (full, off, chars)

            try:

                limit = max(40, int(self.tree.column("name", "width")) - 30)
                self.tree.set(
                    item, "name", scroll_text_px(self._tree_font, full, off, limit)
                )

            except Exception:

                pass

        self.root.after(260, self._tick_marquee)

    def _tick_clock(self) -> None:

        """刷新状态栏的已用时，让用户知道程序在动。"""

        if self._running and self._start_time:

            el = int(__import__("time").time() - self._start_time)

            self.status.config(

                text=f"{self._pending_note}（已运行 {el // 60:02d}:{el % 60:02d}）",

                foreground=self.theme["accent"],

            )

        self.root.after(1000, self._tick_clock)

    # ---------------- 二维码 ----------------

    # ---------------- 账号状态 / 登出 ----------------

    def _on_show_account(self) -> None:

        """显示当前程序实际登录的是哪个账号（向服务端查，不靠猜）。"""

        if self._running:

            return

        self._start_bg(self._task_show_account, "查询当前账号")

    def _task_show_account(self) -> None:

        cfg = self._config

        try:

            sess = ZhsSession(cfg)

            res = sess.api_query(

                f"{sess.urls.base}/gateway/f/v1/login/getLoginUserInfo",

                data={"time": 0},

                method="GET",

            )

            rt = res.get("result") or {}

            uid = rt.get("uuid") or rt.get("id") or ""

            name = rt.get("username") or rt.get("name") or rt.get("nickname") or ""

            phone = rt.get("mobile") or rt.get("phone") or ""

            who = " ".join(str(x) for x in (name, phone) if x).strip()

            info = who or uid or "未知"

            self._bus.q.put(("log", f"当前登录账号：{info}（uid={uid}）"))

            self._bus.q.put(("log", f"配置中的账号：{cfg.login.account}"))

            self._ui(

                lambda: self.status.config(

                    text=f"已登录：{info}", foreground=self.theme["ok"]

                )

            )

            self._ui(self._refresh_state)

        except Exception as exc:

            self._bus.q.put(

                ("log", f"查询当前账号失败（可能未登录）：{type(exc).__name__}: {exc}")

            )

    def _reset_course_state(self) -> None:

        """清空课程列表的本地状态。

        必须在切换账号 / 登出 / 重新登录时调用：课程 id 在不同账号间可能

        重复，上一个账号的"剩余时间"计划会被新账号的扫描结果复用，

        于是新账号的同一门课直接显示成"已完成"。

        """

        self._course_plan = {}

        self._course_items = {}

        self._course_marquee = {}

        self._active_course_id = 0

        self._video_task_active = False

    def _on_logout(self) -> None:

        """清除本地登录态，回到未登录状态。"""

        if self._running:

            return

        if not messagebox.askyesno(

            "登出", "将清除本机保存的智慧树登录态（cookie），确定吗？"

        ):

            return

        self._session = None

        self._courses = []

        self._reset_course_state()

        for i in self.tree.get_children():

            self.tree.delete(i)

        try:

            from zhs.utils.path import get_data_dir as _gdd

            path = _gdd() / "cookies.json"

            if path.exists():

                path.unlink()

                self._append_log("已删除本地 cookies.json，登录态已清除")

            else:

                self._append_log("本地没有 cookies.json，已清除内存会话")

        except Exception as exc:

            self._append_log(f"登出时清理失败：{exc}")

        self.status.config(text="已登出", foreground=self.theme["warn"])

        self._append_log("已登出，可点「扫码登录」或「导入浏览器登录态」重新登录")

    def _on_import_browser_session(self) -> None:

        """从登录浏览器导入 cookie 与 fp。"""

        if self._running:

            return

        self._start_bg(self._task_import_browser_session, "导入浏览器登录态")

    # ---------------- 浏览器会话接管 ----------------

    #

    # 根因：知到的滑块/点选验证码 token 里嵌了设备指纹(fp)，

    # 服务端会拿 token 里的 fp 与该账号已绑定的 fp 比对。

    # 浏览器里登录时用的是浏览器自己的 fp；程序用另一套 fp 求解，

    # 即使验证码解对了也会被拒——这就是"浏览器正常、程序登不上"的原因。

    #

    # 正解：直接复用浏览器的登录态。

    # 打开一个专用 profile 的真实 Edge，人在里面正常登录（验证码自己过），

    # 再把浏览器 cookie 导入程序，程序就等于"那个浏览器"，无需再登录。

    SESSION_BROWSER_PORT = 9333

    _session_browser_port = 9333

    def _open_session_browser(self) -> None:

        """打开专用 profile 的真实 Edge，供人工登录。"""

        if self._running:

            return

        self._start_bg(self._task_open_session_browser, "打开登录浏览器")

    def _kill_profile_instances(self, profile: str) -> None:

        """结束占用该 profile 的 Edge 实例。

        Edge 单例机制：同一 profile 已有实例在跑时，新启动的进程会把请求

        转发过去后立即退出（code=0、无 stderr），调试端口根本起不来。

        启动前先清干净才能拿到端口。

        """

        import subprocess

        try:

            out = subprocess.run(

                [

                    "powershell", "-NoProfile", "-Command",

                    "(Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "

                    "Where-Object { $_.CommandLine -like '*" + profile + "*' } | "

                    "ForEach-Object { $_.ProcessId }) -join ' '",

                ],

                capture_output=True, text=True, timeout=25,

            ).stdout.strip()

        except Exception:

            return

        for pid in out.split():

            try:

                subprocess.run(

                    ["taskkill", "/T", "/F", "/PID", str(pid)],

                    capture_output=True, timeout=25,

                )

            except Exception:

                pass

        if out:

            time.sleep(1.5)

    def _task_open_session_browser(self) -> None:

        import subprocess

        browser = self._find_browser()

        if not browser:

            self._bus.q.put(("log", "未找到 Edge/Chrome"))

            return

        profile = os.path.abspath(

            os.path.join(str(get_data_dir()), "edge_session")

        )

        os.makedirs(profile, exist_ok=True)

        last_err = ""

        for port in (9333, 9334, 9335, 9336):

            # 先清掉占用同 profile 的旧实例，否则新进程会被单例转发掉

            self._kill_profile_instances(profile)

            try:

                subprocess.Popen(

                    [

                        browser, f"--remote-debugging-port={port}",

                        f"--user-data-dir={profile}",

                        "--no-first-run", "--no-default-browser-check",

                        "--remote-allow-origins=*",

                        "https://login.zhihuishu.com/",

                    ],

                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,

                )

            except Exception as exc:

                last_err = str(exc)

                continue

            for _ in range(40):

                time.sleep(0.5)

                try:

                    with urllib.request.urlopen(

                        f"http://127.0.0.1:{port}/json", timeout=3

                    ) as r:

                        r.read(1)

                    self._session_browser_port = port

                    self._bus.q.put(

                        (

                            "log",

                            f"已打开登录浏览器（端口 {port}）。请在窗口里正常登录智慧树"

                            "（验证码自己过一次），登录成功后点「导入浏览器登录态」。",

                        )

                    )

                    return

                except Exception:

                    continue

            last_err = f"端口 {port} 调试服务未就绪"

        self._bus.q.put(("log", f"启动登录浏览器失败：{last_err}"))

    def _find_browser(self) -> str:

        for c in (

            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",

            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",

            r"C:\Program Files\Google\Chrome\Application\chrome.exe",

            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",

        ):

            if os.path.exists(c):

                return c

        return ""

    def _task_import_browser_session(self) -> None:

        """从已打开的登录浏览器读取 cookie，导入程序登录态。"""

        _json = json

        try:

            import websocket

        except ImportError:

            self._bus.q.put(("log", "缺少 websocket-client"))

            return

        port = getattr(self, "_session_browser_port", self.SESSION_BROWSER_PORT)

        ws = None

        try:

            with urllib.request.urlopen(

                f"http://127.0.0.1:{port}/json", timeout=5

            ) as r:

                tabs = _json.load(r)

        except Exception:

            self._bus.q.put(

                ("log", "连不上登录浏览器，请先点「打开登录浏览器」并保持窗口不关")

            )

            return

        pages = [

            t for t in tabs

            if t.get("type") == "page" and t.get("webSocketDebuggerUrl")

        ]

        if not pages:

            self._bus.q.put(("log", "登录浏览器没有可用标签页"))

            return

        try:

            ws = websocket.create_connection(

                pages[0]["webSocketDebuggerUrl"], timeout=30

            )

        except Exception as exc:

            self._bus.q.put(("log", f"连接浏览器失败：{exc}"))

            return

        mid = [0]

        def cdp(method: str, params: Any = None) -> Any:

            mid[0] += 1

            ws.send(

                _json.dumps(

                    {"id": mid[0], "method": method, "params": params or {}}

                )

            )

            while True:

                msg = _json.loads(ws.recv())

                if msg.get("id") == mid[0]:

                    return msg

        try:

            cdp("Network.enable")

            res = cdp("Network.getAllCookies")

            raw = (res.get("result", {}) or {}).get("cookies", []) or []

            picked = []

            fp = ""

            for c in raw:

                dom = c.get("domain", "") or ""

                if "zhihuishu.com" not in dom:

                    continue

                picked.append(

                    {

                        "name": c.get("name", ""),

                        "value": c.get("value", ""),

                        "domain": dom,

                        "path": c.get("path", "/") or "/",

                    }

                )

                if c.get("name") == "gdxidpyhxdE":

                    fp = c.get("value", "") or ""

            ws.close()

        except Exception as exc:

            self._bus.q.put(("log", f"读取 cookie 失败：{exc}"))

            return

        if not picked:

            self._bus.q.put(

                ("log", "浏览器里没有智慧树 cookie，请先在窗口里登录一次")

            )

            return

        from zhs.utils.path import get_data_dir as _gdd

        path = _gdd() / "cookies.json"

        with open(path, "w", encoding="utf-8") as f:

            _json.dump(picked, f, indent=2, ensure_ascii=False)

        self._bus.q.put(("log", f"已导入 {len(picked)} 条 cookie 到 {path}"))

        # 同一个浏览器的 fp 与登录态天然匹配，一并采用

        if fp:

            cfg = self._config

            cfg.captcha.enabled = True

            cfg.captcha.fp = fp

            cfg.captcha.api_key = cfg.ai.api_key

            cfg.captcha.base_url = cfg.ai.base_url

            cfg.captcha.model = cfg.ai.model

            ConfigManager().save(cfg)

            self._bus.q.put(("log", "已同步浏览器设备指纹 fp（与登录态匹配）"))

        self._session = None

        self._bus.q.put(("log", "正在校验登录态…"))

        res2 = load_config_and_session(False, False, None)

        if res2 is None:

            self._bus.q.put(("log", "导入完成，但登录态校验未通过，可点「刷新课程」再试"))

        else:

            self._config, self._session = res2

            self._bus.q.put(("log", "登录态校验通过，可以刷新课程了"))

            self._ui(lambda: self._refresh_state())

    # ---------------- 多账号管理 ----------------

    def _open_qr_dialog(self, title: str = "扫码登录") -> None:

        """打开独立的二维码窗口。

        二维码不再内嵌在主界面左侧：它会撑高左侧内容、把参数区挤到可视区外。

        """

        t = self.theme

        # 已有二维码窗口且还活着：直接置前，不销毁重建（否则会连环弹窗）

        old = getattr(self, "_qr_dlg", None)

        if old is not None:

            try:

                if old.winfo_exists():

                    old.deiconify()

                    old.lift()

                    old.focus_force()

                    return

            except Exception:

                pass

        dlg = tk.Toplevel(self.root)

        dlg.title(title)

        dlg.transient(self.root)

        dlg.configure(bg=t["bg"])

        dlg.resizable(False, False)

        frm = ttk.Frame(dlg, padding=16)

        frm.pack(fill="both", expand=True)

        ttk.Label(

            frm, text="请用知到 / 智慧树 App 扫描下面的二维码",

            font=("Microsoft YaHei UI", 11),

        ).pack(anchor="w", pady=(0, 10))

        self.qr_label = ttk.Label(frm, text="二维码加载中…", anchor="center")

        self.qr_label.pack(padx=10, pady=6)

        ttk.Label(

            frm,

            text="二维码约 2 分钟过期，过期会自动换新；扫码后本窗口可关闭。",

            foreground=t["muted"],

        ).pack(anchor="w", pady=(10, 0))

        self._qr_dlg = dlg

        dlg.update_idletasks()

        w = max(380, dlg.winfo_reqwidth())

        h = max(340, dlg.winfo_reqheight())

        dlg.geometry(f"{w}x{h}")

        try:

            x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2

            y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2

            dlg.geometry(f"+{max(0, x)}+{max(0, y)}")

        except Exception:

            pass

    def _close_qr_dialog(self) -> None:

        dlg = getattr(self, "_qr_dlg", None)

        if dlg is not None:

            try:

                dlg.destroy()

            except Exception:

                pass

        self._qr_dlg = None

    def _show_qr_image(self, img_bytes: bytes) -> None:

        """直接用回调传来的字节渲染二维码。

        不依赖轮询磁盘文件：config.qr.image_path 为空时 zhs 不会把图片落盘，

        只有 qr_callback 能拿到 bytes。

        """

        try:

            photo = tk.PhotoImage(data=self._png_to_base64(img_bytes))

            if photo.width() > 240:

                photo = photo.subsample(max(1, photo.width() // 240))

            self._qr_photo = photo

            self.qr_label.configure(image=photo, text="")

        except Exception as exc:

            self._append_log(f"二维码渲染失败：{exc}")

    @staticmethod

    def _png_to_base64(img_bytes: bytes) -> str:

        import base64

        return base64.b64encode(img_bytes).decode("ascii")

    # ---------------- 会话 ----------------

    def _init_session(self) -> None:

        try:

            cfg = ConfigManager().load()

        except Exception:

            cfg = None

        if cfg is None:

            self.status.config(text="配置缺失", foreground=self.theme["err"])

            return

        self._config = cfg

        try:

            self._pause_total = max(1, int(cfg.video.pause_seconds))

            if hasattr(self, "pause_sec"):

                self.pause_sec.delete(0, "end")

                self.pause_sec.insert(0, str(cfg.video.pause_seconds))

            # 回填无人值守设置

            if hasattr(self, "acct"):

                self.acct.delete(0, "end")

                self.acct.insert(0, cfg.login.account or "")

                self.pwd.delete(0, "end")

                self.pwd.insert(0, cfg.login.password or "")

                self._auto_login.set(bool(cfg.login.auto_login))

                self._unattended = bool(cfg.login.auto_login)



        except Exception:

            pass

        setup_logger(cfg, False, False)

        sess = ZhsSession(cfg)

        if not try_restore_cookies(sess, cfg):

            self.status.config(text="未登录，请扫码", foreground=self.theme["warn"])

            self._append_log("未找到登录 Cookie，请点击「扫码登录」")

            return

        # Cookie 文件存在 ≠ 登录态有效：还要向服务端校验（CASTGC 可能已过期）

        self.status.config(text="正在校验登录状态…", foreground=self.theme["muted"])

        self.root.after(0, self._verify_session_now)

    def _verify_session_now(self) -> None:

        """启动时向服务端校验登录态，避免 Cookie 过期却显示"已登录"。"""

        try:

            res = load_config_and_session(False, False, None)

        except Exception as exc:

            _, detail = self._classify_error(exc)

            self._append_log(f"登录状态校验异常：{detail}")

            self.status.config(text="网络异常", foreground=self.theme["err"])

            return

        if res is None:

            self._session = None

            self.status.config(text="登录已过期", foreground=self.theme["err"])

            self._append_log("登录状态已过期，请点击「扫码登录」重新登录")

            return

        self._config, self._session = res

        self.status.config(text="已登录", foreground=self.theme["ok"])

        self._append_log("登录状态有效，可直接使用")

    def _on_login(self) -> None:

        if self._busy_guard():

            return

        self._open_qr_dialog("扫码登录")

        self._start_bg(self._task_login, "扫码登录")

    def _task_login(self) -> None:

        from zhs.login import LoginManager

        cfg = self._config

        sess = ZhsSession(cfg)

        mgr = LoginManager(sess, cfg)

        # 二维码字节通过回调拿到：不能依赖 config.qr.image_path 落盘，

        # 因为默认为空时 zhs 不会写文件，只有回调才有数据。

        def on_qr(img_bytes: bytes) -> None:

            self._bus.q.put(("qr", img_bytes))

        try:

            result = mgr.login_with_qr(on_qr, image_path=cfg.qr.image_path)

        except Exception as exc:

            state, detail = self._classify_error(exc)

            self._bus.q.put(("log", f"登录失败（{state}）：{detail}"))

            self._bus.q.put(("session_lost", state))

            return

        if not result.success:

            self._bus.q.put(("log", "登录失败：未能获取登录态"))

            self._bus.q.put(("session_lost", "登录失败"))

            return

        from zhs.cli.bootstrap import save_login_cookies

        save_login_cookies(cfg, result.cookies)

        self._bus.q.put(("log", "登录成功，Cookie 已保存"))

        self._bus.q.put(("login_ok", ""))

    def _on_fetch(self) -> None:

        if self._busy_guard():

            return

        self._start_bg(self._task_fetch, "拉取课程列表")

    def _refresh_after_login(self) -> None:

        """登录成功后的课程列表刷新（等登录任务彻底结束再执行）。"""

        if self._running:

            self.root.after(1500, self._refresh_after_login)

            return

        self._start_bg(self._task_fetch, "拉取课程列表")

    def _task_fetch(self) -> None:

        sess = self._ensure_session()

        if sess is None:

            return

        mgr = ZhidaoCourseManager(sess)

        self._courses = mgr.get_course_list()

        self._append_log(f"共 {len(self._courses)} 门课程")

        self._ui(self._fill_courses)

    def _ensure_session(self) -> Any:

        if self._session is not None:

            return self._session

        res = None

        err: Exception | None = None

        try:

            res = load_config_and_session(False, False, None)

        except Exception as exc:

            err = exc

        if res is None:

            # 区分"登录过期"与"网络异常"，避免误导

            if err is not None:

                _, detail = self._classify_error(err)

                self._append_log(f"会话建立失败：{detail}")

                hint = "网络异常"

            else:

                self._append_log("登录状态已过期，请点击「扫码登录」重新登录")

                hint = "登录已过期"

            self._session = None

            self._ui(

                lambda h=hint: self.status.config(text=h, foreground=self.theme["err"])

            )

            return None

        self._config, self._session = res

        return self._session

    # ---------------- 课程选择 ----------------

    def _selected_course(self) -> Any:

        sel = self.tree.selection()

        if not sel:

            return None

        cid = self.tree.item(sel[0])["values"][1]

        for c in self._courses:

            if str(c.course_id) == str(cid):

                return c

        return None

    def _require_course(self) -> Any | None:

        course = self._selected_course()

        if course is None:

            messagebox.showinfo("提示", "请先在左侧选择一个课程")

            self.status.config(text="未选择课程", foreground=self.theme["warn"])

        return course

    # ---------------- 操作入口（即时反馈） ----------------

    def _on_play(self) -> None:

        if self._busy_guard():

            return

        course = self._require_course()

        if course is None:

            return

        self._start_bg(lambda: self._task_play(course), "刷视频")

    def _task_play(self, course: Any) -> None:

        sess = self._ensure_session()

        if sess is None:

            return

        self._active_course_id = int(course.course_id)

        self._video_task_active = True

        # 计时基线归零：任务启动前的那段时间不该被算成刷课消耗

        plan = self._course_plan.get(int(course.course_id))

        if plan is not None:

            plan["last"] = time.time()

            plan["frozen"] = 0.0

        cfg = self._config

        pr = self._params

        cfg.video.zhidao_speed = pr["speed"]

        try:

            from zhs.zhidao.video import set_speed_override

            set_speed_override(pr["speed"])

        except Exception:

            pass

        cfg.limit = pr["limit"]

        # 随机暂停时长：0 = 关闭随机暂停

        pause = max(0, min(600, pr["pause"]))

        cfg.video.pause_seconds = pause

        cfg.video.skip_on_captcha = bool(pr["skip_cap"])

        cfg.captcha.retry_interval = pr.get("cap_retry", 60.0)

        self._pause_total = max(1, pause)


        self._save_config()

        run_courses(sess, cfg, [str(course.course_id)], "zhidao")

    def _on_speed_change(self, _event: Any = None) -> None:

        """倍速改动：立刻作用于正在跑的任务，并刷新课程列表的预计时间。

        以前倍速只在任务启动时读一次，中途调倍速毫无反应，

        看上去就像"倍速没生效"。

        """

        val = self._current_speed()

        try:

            from zhs.zhidao.video import set_speed_override

            set_speed_override(val)

        except Exception:

            pass

        # 课程列表的预计时间用的是界面实时倍速，立刻重算

        for cid in list(self._course_plan.keys()):

            self._refresh_course_cell(cid)

        try:

            if self._config is not None:

                self._config.video.zhidao_speed = val

                self._save_config()

        except Exception:

            pass

        self._append_log(f"倍速已调整为 {val:g}x（对正在运行的任务立即生效）")

    def _save_config(self) -> None:

        """把界面参数写回配置文件（保留其它字段）。"""

        try:

            ConfigManager().save(self._config)

        except Exception as exc:

            self._append_log(f"配置保存失败: {exc}")

    def _on_homework(self) -> None:

        if self._busy_guard():

            return

        course = self._require_course()

        if course is None:

            return

        self._start_bg(lambda: self._task_homework(course), "做作业")

    def _task_homework(self, course: Any) -> None:

        sess = self._ensure_session()

        if sess is None:

            return

        cfg = self._config

        cfg.homework.max_submit = 0 if self._redo.get() else 1


        self._save_config()

        run_zhidao_homework(sess, cfg, str(course.recruit_id), course.course_id)

    def _on_exam(self) -> None:

        if self._busy_guard():

            return

        course = self._require_course()

        if course is None:

            return

        submit = self._submit.get()

        if submit:

            ok = messagebox.askyesno(

                "确认提交考试",

                "考试提交后不可重做，确定要答题并提交吗？\n\n建议先完成全部作业，让正确答案进入本地缓存。",

            )

            if not ok:

                return

        self._start_bg(lambda: self._task_exam(course, submit), "做考试")

    def _task_exam(self, course: Any, submit: bool) -> None:

        sess = self._ensure_session()

        if sess is None:

            return


        self._save_config()

        run_zhidao_exam_by_course(sess, self._config, str(course.course_id), submit=submit)

    # ---------------- 线程管理 ----------------

    def _start_bg(self, fn: Any, title: str) -> None:

        """启动任务：立刻给出反馈（状态栏 + 任务面板提示），再执行。

        已有任务在跑时排队，不并发——并发会导致两个线程同时登录、

        日志交错、互相覆盖 session。

        """

        import time as _time

        if self._running:

            self._pending_task = (fn, title)

            self._append_log(f"「{title}」已排队，等当前任务结束后自动执行")

            return

        self._running = True

        self._start_time = _time.time()

        self._pending_note = title

        # 必须在主线程读取 Tk 变量：工作线程访问 Tk 会抛

        # "main thread is not in main loop"。这里做一次快照存为普通属性。

        self._params = {

            "speed": float(self.speed.get() or 1.5),

            "limit": int(self.limit.get() or 0),

            "pause": int(self.pause_sec.get() or 0),

            "skip_cap": bool(self._skip_cap.get()),

            "account": (self.acct.get() or "").strip(),

            "password": self.pwd.get() or "",

            "auto_login": bool(self._auto_login.get()),

            "cap_retry": float(self.cap_retry.get() or 60),

        }

        self._unattended = self._params["auto_login"]

        self.status.config(text=f"{title}：正在准备，请稍候…", foreground=self.theme["accent"])

        self._activity.show(f"正在执行：{title}", "操作执行中")

        self._append_log(f"--- {title}：已启动 ---")

        self._clear_tasks()

        self._set_buttons_busy(True)

        sys.stdout = self._bus

        sys.stderr = self._bus

        def target() -> None:

            try:

                fn()

            except Exception as exc:

                state, detail = self._classify_error(exc)

                self._bus.q.put(("log", f"任务中断（{state}）：{detail}"))

                self._bus.q.put(("log", traceback.format_exc(limit=4)))

                # 无人值守：登录过期时自动重登并重跑本任务

                recovered = False

                if state == "登录已过期" and self._unattended:
                    pass  # 占位：原分支已删除

                if not recovered:

                    self._bus.q.put(("session_lost", state))

            finally:

                self._bus.q.put(("log", f"--- {title}：任务结束 ---"))

        self._thread = threading.Thread(target=target, daemon=True)

        self._thread.start()

        def watch() -> None:

            if self._thread and self._thread.is_alive():

                self.root.after(500, watch)

                return

            self._running = False

            elapsed = int(_time.time() - self._start_time) if self._start_time else 0
            try:
                for _row in list(self._rows.values()):
                    if getattr(_row, "finished", False):
                        continue
                    if _row.state_label.cget("text") in ("答题中", "播放中"):
                        _row.set_state("已结束", self.theme["muted"])
            except Exception:
                pass

            self._start_time = 0.0

            # 任务已结束：预计时间倒计时冻结，不再自行往下走

            self._video_task_active = False

            self._activity.done(f"{title} 已完成（用时 {elapsed // 60:02d}:{elapsed % 60:02d}）")

            sys.stdout = self._stdout

            sys.stderr = self._stdout

            self.status.config(text="空闲", foreground=self.theme["muted"])

            self._set_buttons_busy(False)

            self._ui(self._refresh_state)

            # 执行排队的任务（如密码登录失败后的扫码兜底）

            pending = getattr(self, "_pending_task", None)

            if pending:

                self._pending_task = None

                self.root.after(400, lambda f=pending[0], t=pending[1]: self._start_bg(f, t))

        self.root.after(500, watch)

    def _set_buttons_busy(self, busy: bool) -> None:

        """任务运行时禁用动作按钮，避免重复点击被静默忽略。"""

        for b in self.action_buttons:

            if busy:

                b.state(["disabled"])

            else:

                b.state(["!disabled"])

        if busy:

            self.stop_btn.state(["!disabled"])

        else:

            self.stop_btn.state(["disabled"])

    def _busy_guard(self) -> bool:

        """运行中再次点击操作时给出明确反馈，而不是静默返回。"""

        if self._running:

            self.status.config(

                text=f"任务进行中（{self._pending_note}），请先停止或等待完成",

                foreground=self.theme["warn"],

            )

            self._append_log(

                f"⚠ 当前正在执行「{self._pending_note}」，无法同时启动其它任务"

            )

            return True

        return False

    def _on_stop(self) -> None:

        # 停止是异步的，倒计时先冻结，避免停了还在自己往下走

        self._video_task_active = False

        # 先清掉排队任务，否则停止后它还会自动启动（曾导致停不下来的连环弹窗）

        if getattr(self, "_pending_task", None) is not None:

            self._append_log("已取消排队中的任务")

            self._pending_task = None

        if not self._running or not self._thread or not self._thread.is_alive():

            self._append_log("当前没有正在运行的任务")

            return

        self._activity.show("正在停止任务…", "操作执行中")

        self._append_log("正在停止任务…")

        import ctypes

        ident = self._thread.ident

        if ident is None:

            return

        res = ctypes.pythonapi.PyThreadState_SetAsyncExc(

            ctypes.c_long(ident), ctypes.py_object(SystemExit)

        )

        if res > 0:

            self._append_log("已发送停止信号")

        else:

            self._append_log("停止信号发送失败")

    # ---------------- 错误分类 ----------------

    def _classify_error(self, exc: Exception) -> tuple[str, str]:

        """把异常翻译成 (状态列文案, 日志说明)。

        之前的实现用 except Exception 一律吞掉并显示"读取失败"，

        导致登录过期、网络故障、验证码拦截全都显示同一句话，无法排障。

        """

        text = str(exc)

        name = type(exc).__name__

        if isinstance(exc, SliderVerificationRequired):

            return "需滑块验证", f"需要滑块验证：{text}"

        if isinstance(exc, CaptchaRequired):

            return "触发验证码", f"触发风控验证码：{text}"

        if isinstance(exc, LoginFailed):

            return "登录失败", f"登录失败：{text}"

        if isinstance(exc, RateLimitError):

            return "被限流", f"接口限流（429），请降低频率后重试：{text}"

        if isinstance(exc, ApiUnavailableError):

            return "接口不可用", f"接口不可用（网络或服务端异常）：{text}"

        if isinstance(exc, ApiError):

            return "接口报错", f"接口返回错误：{text}"

        if "过期" in text or "未登录" in text or "重新" in text and "登录" in text:

            return "登录已过期", f"{name}: {text}"

        if isinstance(exc, ZhsError):

            return "读取失败", f"{name}: {text}"

        # httpx 网络类异常

        mod = type(exc).__module__ or ""

        if mod.startswith("httpx"):

            return "网络异常", f"网络请求失败：{name}: {text}"

        return "读取失败", f"{name}: {text}"

    # ---------------- 课程列表刷新 ----------------

    def _fill_courses(self) -> None:



        self._course_items = {}

        self._course_marquee = {}

        sess = self._ensure_session()

        if sess is None:

            # 会话已失效：无人值守时自动重登并重试

            if self._unattended:

                self._append_log("会话已失效，正在自动重登…")

                # 重登要采集 fp（约 10 秒），放后台线程，别卡住界面

                threading.Thread(target=self._relogin_then_refresh, daemon=True).start()

                return

            for c in self._courses:

                self.tree.insert(

                    "", "end",

                    values=(c.course_name, c.course_id, c.recruit_id, "登录已过期", "-"),

                )

            return

        if self._scan_running:

            # 上一次扫描还没跑完：记一次待刷新，等它结束再补一次。

            # 这里不能重建行，否则正在走的倒计时单元格会被重置成"计算中…"。

            self._scan_pending = True

            return

        # 就地更新已有行，不要删掉重插：否则列表会"闪出来又瞬间消失"

        existing: dict[int, str] = {}

        for i in self.tree.get_children():

            try:

                vals = self.tree.item(i, "values")

                existing[int(vals[1])] = i

            except Exception:

                continue

        wanted = {int(c.course_id) for c in self._courses}

        for cid, item in existing.items():

            if cid not in wanted:

                self.tree.delete(item)

        for c in self._courses:

            cid = int(c.course_id)

            item = existing.get(cid)

            if item is None:

                item = self.tree.insert(

                    "", "end",

                    values=(

                        c.course_name, c.course_id, c.recruit_id, "读取中…", "计算中…"

                    ),

                )

            else:

                try:

                    values = list(self.tree.item(item, "values"))

                    if len(values) >= 5:

                        values[3] = "读取中…"

                        values[4] = "计算中…"

                        self.tree.item(item, values=values)

                except Exception:

                    pass

            self._course_items[cid] = item

            self._setup_course_marquee(item, c.course_name)

        pr = {

            "speed": float(self.speed.get() or 1.5),

            "pause": int(self.pause_sec.get() or 0),

        }

        self._scan_running = True

        threading.Thread(

            target=self._scan_courses, args=(sess, pr), daemon=True

        ).start()

    def _setup_course_marquee(self, item: str, name: str) -> None:

        """课程名过长时按像素裁剪，滚动显示。"""

        try:

            col_w = int(self.tree.column("name", "width"))

        except Exception:

            col_w = 176

        # 留 30px 余量：Treeview 单元格还有内边距，贴太满会被裁掉尾巴
        limit = max(40, col_w - 30)

        if self._tree_font.measure(name) <= limit:

            self._course_marquee[item] = (name, 0, 0)
            # 关键：放得下时必须把完整名字写回单元格（原来直接 return，
            # 单元格里还留着上次滚动的半截文字 -> 拖宽了也不显示）
            try:
                self.tree.set(item, "name", name)
            except Exception:
                pass

            return

        chars = fit_chars(self._tree_font, name, limit)

        self._course_marquee[item] = (name, 0, chars)

        self.tree.set(
            item, "name", scroll_text_px(self._tree_font, name, 0, limit)
        )

    def _scan_courses(self, sess: Any, pr: dict) -> None:

        """后台扫描各门课程的作业状态与视频剩余时间。

        无论中途是否异常退出，都要放开扫描锁并处理待补的刷新，

        否则一次登录过期就会让课程列表再也刷不出来。

        """

        try:

            self._scan_courses_inner(sess, pr)

        finally:

            self._scan_running = False

            self._bus.q.put(("activity", ("课程列表已刷新", 100.0)))

            if self._scan_pending:

                self._scan_pending = False

                self.root.after(200, self._fill_courses)

    def _scan_courses_inner(self, sess: Any, pr: dict) -> None:

        """真正干活的扫描：作业状态 + 视频剩余时间。

        视频剩余时间 = 整门课还没刷的视频按当前倍速折算的墙钟时间；

        作业要等模型答题，耗时不可预测，因此不计入。

        """

        cfg = self._config

        threshold = float(getattr(cfg, "threshold", 0.91) or 0.91)

        vcfg = getattr(cfg, "video", None)

        pause_chance = float(getattr(vcfg, "pause_chance", 0.0) or 0.0)

        pause_seconds = int(getattr(vcfg, "pause_seconds", 0) or 0)

        speed = float(pr.get("speed", 1.5) or 1.5)

        mgr = ZhidaoCourseManager(sess)

        courses = list(self._courses)

        total = len(courses)

        for idx, c in enumerate(courses, start=1):

            self._bus.q.put(

                ("activity", (f"正在刷新课程列表 {idx}/{total}", idx / max(total, 1) * 100.0))

            )

            state = "-"

            try:

                sc = HomeworkScanner(sess, cfg)

                items = sc.scan_homework(str(c.recruit_id), c.course_id)

                done = sum(1 for x in items if x.state == 4)

                state = f"{done}/{len(items)} 已提交"

            except Exception as exc:

                st, detail = self._classify_error(exc)

                state = detail or st

                self._bus.q.put(("log", f"[课程状态] {c.course_name}：{detail}"))

                if st == "登录已过期":

                    if self._unattended:

                        self._bus.q.put(("relogin_refresh", ""))

                    else:

                        self._bus.q.put(("session_lost", st))

                    return

            video_sec = 0.0

            pending = 0

            try:

                ctx = mgr.get_context(c.secret)

                video_sec, pending = course_remaining_plan(

                    ctx, end_threshold=threshold

                )

            except Exception:

                pass

            # 只把原始量发回主线程：倍速换算与实时递减都在本地做

            self._bus.q.put(

                ("course_row", (int(c.course_id), state, video_sec, pending))

            )

    def _update_course_row(

        self, course_id: int, state: str, video_sec: float, pending: int

    ) -> None:

        """写回课程列表对应行：作业状态 + 视频预计时间（本地换算）。"""

        cid = int(course_id)

        item = self._course_items.get(cid)

        if not item:

            return

        old = self._course_plan.get(cid)

        live = (

            old is not None

            and self._video_task_active

            and cid == self._active_course_id

        )

        if old is not None and live:

            # 服务端快照通常不反映本地已刷的量（服务端 studyTotalTime 常年是 0，

            # 它不知道你刚刷过），直接覆盖会把正在走的倒计时拉回整门课的时长。

            # 取"剩余更少"的那个：本地值更准，扫描只负责补齐落后的一侧。

            old["video_sec"] = min(float(video_sec), old["video_sec"])

            old["pending"] = min(int(pending), old["pending"])

            # 计时基线归零：扫描期间的等待不算刷课消耗

            old["last"] = time.time()

            old["frozen"] = 0.0

        elif old is not None:

            # 没在刷这门课：以服务端快照为准（它反映的是真实剩余量）

            old["video_sec"] = float(video_sec)

            old["pending"] = int(pending)

            old["last"] = time.time()

            old["frozen"] = 0.0

        else:

            self._course_plan[cid] = {

                "video_sec": float(video_sec),

                "pending": int(pending),

                "last": time.time(),

                "frozen": 0.0,

            }

        self._refresh_course_cell(cid, state)

    def _refresh_course_cell(self, cid: int, state: str | None = None) -> None:

        """刷新课程行的「视频预计时间」单元格。"""

        item = self._course_items.get(int(cid))

        if not item:

            return

        try:

            values = list(self.tree.item(item, "values"))

        except Exception:

            return

        if len(values) < 5:

            return

        if state is not None:

            values[3] = state

        values[4] = self._plan_wall_text(int(cid))

        self.tree.item(item, values=values)

    def _plan_wall(self, plan: dict) -> float:

        """剩余累计学习秒 → 墙钟秒（含随机暂停期望开销与每视频固定开销）。"""

        speed = self._current_speed()

        pf = 1.0 + max(0.0, self._pause_chance() * self._pause_seconds())

        return (

            plan["video_sec"] / max(speed, 0.1) * pf

            + plan["pending"] * ETA_VIDEO_OVERHEAD_SECONDS

        )

    def _plan_wall_text(self, cid: int) -> str:

        plan = self._course_plan.get(int(cid))

        if plan is None:

            return "-"

        if plan["pending"] <= 0:

            return "已完成"

        return format_duration(self._plan_wall(plan))

    def _current_speed(self) -> float:

        try:

            return float(self.speed.get() or 1.5)

        except Exception:

            return 1.5

    def _pause_seconds(self) -> int:

        try:

            return int(self.pause_sec.get() or 0)

        except Exception:

            return 0

    def _pause_chance(self) -> float:

        try:

            vcfg = getattr(self._config, "video", None)

            return float(getattr(vcfg, "pause_chance", 0.0) or 0.0)

        except Exception:

            return 0.0

    def _worker_stack_text(self) -> str:

        """当前工作线程的调用栈。

        黑箱阶段（网络请求、登录、指纹采集…）用户看不到程序在干嘛，

        把调用栈摊开就能一眼看出它卡在哪一行。

        """

        try:

            ident = self._thread.ident if self._thread else None

            if ident is None:

                return ""

            frame = sys._current_frames().get(ident)

            if frame is None:

                return ""

            out: list[str] = []

            while frame is not None and len(out) < 4:

                code = frame.f_code

                fname = str(code.co_filename).replace("/", "\\").split("\\")[-1]

                out.append(f"{fname}:{code.co_firstlineno} {code.co_name}()")

                frame = frame.f_back

            return "\n".join(reversed(out))

        except Exception:

            return ""

    def _tick_course_eta(self) -> None:

        """本地推进当前课程的「视频预计时间」（每秒一次，不联网）。

        依据：刷新时拿到的剩余累计学习秒 × 当前倍速，并扣掉刷课过程中

        暂停 / 答题冻结掉的时间。核心层每刷完一个视频会回传最新剩余量校准。

        """

        try:

            # 没有在刷视频就不该倒计时：任务一停，倒计时立刻冻结

            if not self._video_task_active:

                return

            cid = self._active_course_id

            plan = self._course_plan.get(int(cid)) if cid else None

            if plan is None:

                return

            now = time.time()

            dt = now - plan["last"]

            plan["last"] = now

            if dt <= 0:

                return

            # 暂停 / 答题期间视频进度不前进，这段时间不计入消耗

            frozen = min(dt, plan["frozen"])

            plan["frozen"] = max(0.0, plan["frozen"] - frozen)

            active = dt - frozen

            if active > 0:

                plan["video_sec"] = max(

                    0.0, plan["video_sec"] - active * self._current_speed()

                )

            self._refresh_course_cell(int(cid))

        finally:

            # 黑箱阶段每秒刷新一次调用栈窗口

            try:

                self._activity.refresh(self._worker_stack_text())

                self._activity.idle_check(bool(self._running))

            except Exception:

                pass

            # 自我续期：每秒推进一步

            self.root.after(1000, self._tick_course_eta)

    def _refresh_state(self) -> None:

        self._fill_courses()

    def _ui(self, fn: Any) -> None:

        try:

            self.root.after(0, fn)

        except Exception:

            pass

    # ---------------- 无人值守设置窗口 ----------------

    def _on_enable_captcha(self) -> None:

        """打开验证码设置窗口（可自动采集，也可手动粘贴 fp）。"""

        if self._busy_guard():

            return

        self._open_captcha_dialog()

    def _open_captcha_dialog(self) -> None:

        """验证码设置：自动采集（真实可见浏览器）或手动粘贴 fp。"""

        t = self.theme

        dlg = tk.Toplevel(self.root)

        dlg.title("验证码设置")

        dlg.transient(self.root)

        dlg.configure(bg=t["bg"])

        frm = ttk.Frame(dlg, padding=16)

        frm.pack(fill="both", expand=True)

        ttk.Label(

            frm, text="易盾设备指纹 (fp)", font=("Microsoft YaHei UI", 12, "bold")

        ).pack(anchor="w")

        ttk.Label(

            frm,

            text=(

                "fp 决定易盾是否认你是真人。无头浏览器的指纹会被风控判为自动化而拒绝。\n"

                "推荐用「自动采集」：会打开一个真实的 Edge 窗口（不是无头），"

                "并用独立 profile 持久化浏览器身份，指纹因此稳定可用。\n"

                "也可以从你自己浏览器粘贴：打开 https://login.zhihuishu.com/ ，"

                "F12 Console 执行\n"

                "  decodeURIComponent(document.cookie.match("

                "/(?:^|;\\s*)gdxidpyhxdE=([^;]+)/i)[1])"

            ),

            foreground=t["muted"],

            wraplength=620,

            justify="left",

        ).pack(anchor="w", pady=(6, 10))

        e_fp = ttk.Entry(frm)

        e_fp.pack(fill="x")

        self._captcha_fp_box = e_fp

        cur = self._config.captcha.fp if self._config else ""

        if cur:

            e_fp.insert(0, cur)

        status = ttk.Label(frm, text="", foreground=t["muted"])

        status.pack(anchor="w", pady=(8, 0))

        def do_collect() -> None:

            status.config(text="正在打开 Edge 采集，请稍候…", foreground=t["accent"])

            dlg.update_idletasks()

            def worker() -> None:

                fp = self._collect_fp(attempts=2, visible=True)

                if not fp:

                    self._bus.q.put(("captcha_msg", "采集失败，请改用手动粘贴"))

                    return

                self._bus.q.put(("captcha_fp", fp))

            threading.Thread(target=worker, daemon=True).start()

        def do_save() -> None:

            fp = e_fp.get().strip()

            if not fp:

                messagebox.showinfo("提示", "请先采集或粘贴 fp")

                return

            from zhs.captcha.fp import validate_fp_format

            problems = validate_fp_format(fp)

            if problems:

                messagebox.showwarning("格式提示", "\n".join(problems))

                return

            cfg = self._config

            cfg.captcha.enabled = True

            cfg.captcha.fp = fp

            cfg.captcha.api_key = cfg.ai.api_key

            cfg.captcha.base_url = cfg.ai.base_url

            cfg.captcha.model = cfg.ai.model

            cfg.captcha.timeout = 120.0

            cfg.captcha.max_retry = 3

            ConfigManager().save(cfg)

            self._append_log(f"fp 已保存（{len(fp)} 字符），自动过验证码已启用")

            self.status.config(text="自动过验证码已启用", foreground=self.theme["ok"])

            dlg.destroy()

        btns = ttk.Frame(frm)

        btns.pack(fill="x", pady=(14, 0))

        ttk.Button(btns, text="自动采集", command=do_collect).pack(side="left", padx=(0, 6))

        ttk.Button(btns, text="保存并启用", command=do_save).pack(side="left", padx=6)

        ttk.Button(btns, text="关闭", command=dlg.destroy).pack(side="right")

        dlg.update_idletasks()

        w = max(660, dlg.winfo_reqwidth())

        h = max(400, dlg.winfo_reqheight())

        dlg.geometry(f"{w}x{h}")

        try:

            x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2

            y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2

            dlg.geometry(f"+{max(0, x)}+{max(0, y)}")

        except Exception:

            pass

    def _task_enable_captcha(self) -> None:

        from zhs.captcha.fp import validate_fp_format

        self._append_log("正在启动 Edge 采集设备指纹 fp...")

        fp = self._collect_fp()

        if not fp:

            self._append_log("fp 采集失败，请确认系统已安装 Edge/Chrome")

            return

        problems = validate_fp_format(fp)

        if problems:

            self._append_log("fp 格式校验失败: " + "; ".join(problems))

            return

        self._append_log(f"fp 采集成功（{len(fp)} 字符）")

        cfg = self._config

        cfg.captcha.enabled = True

        cfg.captcha.fp = fp

        cfg.captcha.api_key = cfg.ai.api_key

        cfg.captcha.base_url = cfg.ai.base_url

        cfg.captcha.model = cfg.ai.model

        cfg.captcha.timeout = 120.0

        cfg.captcha.max_retry = 2

        mgr = ConfigManager()

        mgr.save(cfg)

        self._append_log("已写入配置，自动过验证码已启用")

        self._ui(lambda: self.status.config(text="自动过验证码已启用", foreground=self.theme["ok"]))

    @staticmethod

    def _close_browser(cdp: Any, proc: Any, subprocess: Any = None) -> None:

        """优雅关闭浏览器，让 cookie 落盘到持久化 profile。

        先用 CDP Browser.close（优雅退出，cookie 才会写盘），

        再用 taskkill /T 杀整个进程树（Edge 会派生很多子进程，

        只 terminate 父进程会残留一堆 msedge 进程）。

        """

        try:

            cdp("Browser.close")

        except Exception:

            pass

        try:

            proc.wait(timeout=6)

        except Exception:

            pass

        if subprocess is not None:

            try:

                subprocess.run(

                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],

                    capture_output=True, timeout=20,

                )

            except Exception:

                pass

        else:

            try:

                proc.terminate()

            except Exception:

                pass

    def _collect_fp(self, attempts: int = 3, visible: bool = False) -> str:

        """用 Edge 的 CDP 打开登录页，读取 gdxidpyhxdE cookie 作为 fp。

        稳定性要点：

        1. 动态申请空闲端口（原先用 9400+pid%500 会撞车，连到别的 Edge 实例

           导致取到空 cookie）

        2. 校验目标页面 URL 确实是智慧树登录页，避免取到错误实例的页面

        3. 失败自动换端口重试

        """

        import json

        import shutil

        import socket

        import subprocess

        import tempfile

        import time

        import urllib.request

        try:

            import websocket

        except ImportError:

            self._append_log("缺少 websocket-client，无法自动采集 fp")

            return ""

        candidates = [

            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",

            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",

            r"C:\Program Files\Google\Chrome\Application\chrome.exe",

            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",

        ]

        browser = next((c for c in candidates if os.path.exists(c)), "")

        if not browser:

            self._append_log("未找到 Edge/Chrome 可执行文件")

            return ""

        mods = {

            "websocket": websocket, "json": json, "shutil": shutil, "socket": socket,

            "subprocess": subprocess, "tempfile": tempfile, "time": time,

            "urllib_request": urllib.request,

        }

        mods["visible"] = visible

        for attempt in range(1, attempts + 1):

            fp = self._collect_fp_once(browser, mods)

            if fp:

                return fp

            self._append_log(f"fp 采集第 {attempt}/{attempts} 次失败，换端口重试…")

            time.sleep(2)

        return ""

    def _collect_fp_once(self, browser: str, mods: dict) -> str:

        """单次 fp 采集：动态空闲端口 + 校验页面 URL。

        mods 传入所需模块，避免在签名里写 urllib.request 这种非法标识符。

        """

        websocket = mods["websocket"]

        json = mods["json"]

        shutil = mods["shutil"]

        socket = mods["socket"]

        subprocess = mods["subprocess"]

        tempfile = mods["tempfile"]

        time = mods["time"]

        urllib_request = mods["urllib_request"]

        # 端口必须在低位区间挑选。

        # 不能用 bind(("127.0.0.1", 0))：Windows 会分配 49152+ 的动态端口段，

        # 浏览器在那一段可能静默起不来调试服务（表现为"无法连接调试端口"）。

        port = None

        for cand in range(9200, 9300):

            try:

                s = socket.socket()

                s.bind(("127.0.0.1", cand))

                s.close()

                port = cand

                break

            except OSError:

                continue

        if port is None:

            port = 9400 + (os.getpid() % 500)

        # 每次用全新临时 profile：

        # 1) 避免 Edge 单例转发/残留 SingletonLock 导致新实例起不来调试端口；

        # 2) 每次都是全新指纹，不会出现"fp 用了几小时被判过期"的问题。

        profile = tempfile.mkdtemp(prefix="zhs_fp_")

        # visible=True：不用 --headless。无头环境的 Canvas/WebGL/行为特征是假的，

        # 易盾服务端风控会判为自动化并拒绝 validate。可见浏览器指纹可信度高得多。

        # 但会自动刷新 fp 时不能弹窗（无人值守会连环弹窗），所以默认走无头。

        args = [

            browser, f"--remote-debugging-port={port}", f"--user-data-dir={profile}",

            "--no-first-run", "--no-default-browser-check",

            "--disable-features=Translate", "--remote-allow-origins=*",

            "about:blank",

        ]

        if not mods.get("visible"):

            args.insert(1, "--headless=new")

        proc = subprocess.Popen(

            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,

        )

        ws = None

        try:

            page = None

            for _ in range(60):

                time.sleep(0.5)

                try:

                    with urllib_request.urlopen(f"http://127.0.0.1:{port}/json", timeout=3) as r:

                        tabs = json.load(r)

                    pages = [

                        t for t in tabs

                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl")

                    ]

                    if pages:

                        # 直接连第一个标签页，再由 CDP 主动导航到登录页。

                        # （用 URL 过滤反而会连到恢复出来的旧标签上。）

                        page = pages[0]

                        break

                except Exception:

                    continue

            if page is None:

                self._append_log("无法连接浏览器调试端口")

                return ""

            ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)

            mid = [0]

            def cdp(method: str, params: Any = None) -> Any:

                mid[0] += 1

                ws.send(json.dumps({"id": mid[0], "method": method, "params": params or {}}))

                while True:

                    msg = json.loads(ws.recv())

                    if msg.get("id") == mid[0]:

                        return msg

            # 主动导航到登录页：持久化 profile 首次启动时 Edge 会弹欢迎页，

            # 启动参数里的 URL 可能根本没被打开。

            try:

                cdp("Page.enable")

                cdp("Page.navigate", {"url": "https://login.zhihuishu.com/"})

            except Exception:

                pass

            cdp("Runtime.enable")

            try:

                cdp("Network.enable")

            except Exception:

                pass

            expr = (

                "(() => {const m = document.cookie.match("

                "/(?:^|;\\s*)gdxidpyhxdE=([^;]+)/i);"

                "return m ? decodeURIComponent(m[1]) : '';})()"

            )

            def _eval_cookie() -> str:

                res = cdp("Runtime.evaluate", {"expression": expr, "returnByValue": True})

                return (res.get("result", {}).get("result", {}) or {}).get("value", "") or ""

            fp = ""

            for _ in range(20):

                fp = _eval_cookie()

                if fp:

                    break

                time.sleep(0.5)

            # 持久化 profile 会恢复出多个标签，当前标签未必是登录页：

            # 逐个切到智慧树域的标签再取一次。

            if not fp:

                try:

                    targets = (

                        (cdp("Target.getTargets").get("result", {}) or {}).get("targetInfos", [])

                        or []

                    )

                    for tgt in targets:

                        if tgt.get("type") != "page":

                            continue

                        if "zhihuishu.com" not in (tgt.get("url") or ""):

                            continue

                        try:

                            cdp("Target.activateTarget", {"targetId": tgt.get("targetId")})

                        except Exception:

                            pass

                        time.sleep(0.8)

                        fp = _eval_cookie()

                        if fp:

                            break

                except Exception:

                    pass

            # 兜底：gdxidpyhxdE 是 HttpOnly，document.cookie 看不见；

            # Network.getCookies 是浏览器级的，不受当前标签影响。

            if not fp:

                try:

                    res = cdp(

                        "Network.getCookies",

                        {

                            "urls": [

                                "https://login.zhihuishu.com/",

                                "https://www.zhihuishu.com/",

                                "https://studyvideoh5.zhihuishu.com/",

                            ]

                        },

                    )

                    for c in (res.get("result", {}) or {}).get("cookies", []) or []:

                        if c.get("name") == "gdxidpyhxdE":

                            from urllib.parse import unquote

                            fp = unquote(c.get("value", "") or "")

                            if fp:

                                break

                except Exception:

                    pass

            self._close_browser(cdp, proc, subprocess)

            return fp

        except Exception as exc:

            self._append_log(f"fp 采集异常: {type(exc).__name__} {exc}")

            return ""

        finally:

            if ws is not None:

                try:

                    ws.close()

                except Exception:

                    pass

            proc.terminate()

            try:

                proc.wait(timeout=5)

            except Exception:

                proc.kill()

            shutil.rmtree(profile, ignore_errors=True)

    def _on_close(self) -> None:

        if self._running:

            if not messagebox.askyesno("退出", "任务仍在运行，确定退出吗？"):

                return

        sys.stdout = self._stdout

        sys.stderr = self._stdout

        self.root.destroy()

def main() -> None:

    root = tk.Tk()

    App(root)

    root.mainloop()

if __name__ == "__main__":

    main()
