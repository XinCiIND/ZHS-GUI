"""知到刷课助手 — 桌面图形界面（共享层）

本模块负责：
- 启动准备：stdout 保护、DPI 感知、切换到程序根目录、注入 src 到 sys.path
- 全局共享的导入与正则常量（进度行、ETA、完成标记等）

业务代码按板块拆分为 utils / widgets / theme / app / entry。
"""

from __future__ import annotations

import json
import os
import queue
import re
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path
from typing import Any

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


if sys.stderr is None:
    sys.stderr = sys.stdout


import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

_APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent


# 向上寻找项目根（pyproject.toml / .git），保证数据目录与程序版本一致
for _candidate in (_APP_DIR, *_APP_DIR.parents):
    if (_candidate / "pyproject.toml").exists() or (_candidate / ".git").exists():
        _APP_DIR = _candidate
        break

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


from zhs.cli.bootstrap import (  # noqa: E402
    load_config_and_session,  # noqa: E402
    setup_logger,  # noqa: E402
    try_restore_cookies,  # noqa: E402
)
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


SUBSTATE_RE = re.compile(r"^\s*(?P<action>answering|pause)\s+\[")


SKIP_LINE_MARKERS = ("未知的课程类型", "跳过课程")


HOMEWORK_RE = re.compile(r"^\s*\[[#\s]*\]\s*\d+(?:\.\d+)?%\s*\[(?P<qt>[^\]]+)\]\s*(?P<q>.+?)(?:\s*\.\.\.)?\s*$")


ETA_RE = re.compile(r"^\s*ETA\s+(?P<sec>\d+)s")


DONE_RE = re.compile(r"^\s*done\s+(?P<vid>\d+)(?:\s+v=(?P<vsec>\d+))?(?:\s+n=(?P<pend>\d+))?\s*$")


ETA_SUFFIX_RE = re.compile(r"eta=(?P<sec>\d+)s")


CONTENT_SUFFIX_RE = re.compile(r"v=(?P<sec>\d+)s")


__all__ = [
    "ANSI_RE",
    "Any",
    "ApiError",
    "ApiUnavailableError",
    "BAR_RE",
    "CONTENT_SUFFIX_RE",
    "CaptchaRequired",
    "ConfigManager",
    "DONE_RE",
    "ETA_RE",
    "ETA_SUFFIX_RE",
    "ETA_VIDEO_OVERHEAD_SECONDS",
    "HOMEWORK_RE",
    "HomeworkScanner",
    "LoginFailed",
    "Path",
    "RateLimitError",
    "SKIP_LINE_MARKERS",
    "SUBSTATE_RE",
    "SliderVerificationRequired",
    "VIDEO_RE",
    "ZhidaoCourseManager",
    "ZhsError",
    "ZhsSession",
    "_enable_dpi_awareness",
    "annotations",
    "course_remaining_plan",
    "format_duration",
    "get_data_dir",
    "json",
    "load_config_and_session",
    "messagebox",
    "os",
    "queue",
    "re",
    "run_courses",
    "run_zhidao_exam_by_course",
    "run_zhidao_homework",
    "setup_logger",
    "sys",
    "threading",
    "time",
    "tk",
    "tkfont",
    "traceback",
    "try_restore_cookies",
    "ttk",
    "urllib",
]
