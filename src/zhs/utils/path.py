"""路径工具模块

运行时数据统一放在**程序根目录的 data/** 下，与程序文件完全隔离：

- data/private/   隐私数据：config.toml（含 API Key / fp）、cookies.json、二维码、浏览器登录态
- data/logs/      运行日志
- data/cache/     题库缓存，按课程名分子目录（每门课一个 SQLite 库）

程序根目录的判定：
- 源码运行：包所在的项目根（src/zhs/utils 的上三级）
- 打包运行：从 exe 所在目录向上找项目标记文件（pyproject.toml / .git）
- 找不到标记：退回 exe 所在目录（单文件分发场景）
"""

from __future__ import annotations

import sys
from pathlib import Path

DATA_DIR_NAME = "data"
PRIVATE_DIR_NAME = "private"
LOGS_DIR_NAME = "logs"
CACHE_DIR_NAME = "cache"

_APP_ROOT_MARKERS = ("pyproject.toml", ".git")


def _is_frozen() -> bool:
    """是否运行在 PyInstaller 打包环境"""
    return bool(getattr(sys, "frozen", False))


def get_app_root() -> Path:
    """程序根目录（数据目录的基准）"""
    base = Path(sys.executable).resolve().parent if _is_frozen() else Path(__file__).resolve().parent.parent.parent
    for candidate in (base, *base.parents):
        if any((candidate / marker).exists() for marker in _APP_ROOT_MARKERS):
            return candidate
    return base


def get_data_dir() -> Path:
    """运行时数据根目录（<程序根>/data/），不存在时自动创建"""
    data_dir = get_app_root() / DATA_DIR_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_private_dir() -> Path:
    """隐私数据目录（<程序根>/data/private/）

    存放 API Key、fp、登录 cookie、二维码等敏感内容，与程序文件隔离。
    """
    private_dir = get_data_dir() / PRIVATE_DIR_NAME
    private_dir.mkdir(parents=True, exist_ok=True)
    return private_dir


def get_logs_dir() -> Path:
    """日志目录（<程序根>/data/logs/）"""
    logs_dir = get_data_dir() / LOGS_DIR_NAME
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def get_cache_dir() -> Path:
    """题库缓存根目录（<程序根>/data/cache/），按课程分子目录"""
    cache_dir = get_data_dir() / CACHE_DIR_NAME
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def get_config_path() -> Path:
    """配置文件路径（<程序根>/data/private/config.toml）"""
    return get_private_dir() / "config.toml"


def get_cookies_path() -> Path:
    """登录 cookie 路径（<程序根>/data/private/cookies.json）"""
    return get_private_dir() / "cookies.json"


def get_qrcode_path() -> Path:
    """二维码图片路径（<程序根>/data/private/qrcode.png）"""
    return get_private_dir() / "qrcode.png"


def get_edge_session_dir() -> Path:
    """浏览器登录态目录（<程序根>/data/private/edge_session/）"""
    session_dir = get_private_dir() / "edge_session"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir
