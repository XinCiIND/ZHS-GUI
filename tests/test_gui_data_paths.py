"""GUI 运行时数据路径回归测试

浏览器登录态导入 / 登出清理 / Edge profile 必须走 zhs.utils.path 的专用路径
（data/private/…）。之前 GUI 仍用通用的 get_data_dir()，把新导入的 cookie
写到了 data/cookies.json，而程序读的是 data/private/cookies.json，
结果"导入成功但登录态校验失败"（2026-12-21 实测）。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # CI 用 uv run pytest，不会把仓库根放进 sys.path
    sys.path.insert(0, str(ROOT))

import zhs_gui  # noqa: E402
from zhs.utils.path import get_cookies_path, get_edge_session_dir, get_private_dir  # noqa: E402

APP_PY = Path(zhs_gui.__file__).parent / "app.py"


def test_gui_is_a_package() -> None:
    """GUI 已从单文件拆成包"""
    assert Path(zhs_gui.__file__).parent.name == "zhs_gui"


def test_gui_uses_dedicated_private_paths() -> None:
    """GUI 不再使用通用的 get_data_dir 拼路径"""
    text = APP_PY.read_text(encoding="utf-8")
    assert "get_data_dir" not in text
    assert "get_cookies_path" in text
    assert "get_edge_session_dir" in text


def test_cookie_and_profile_live_in_private_dir() -> None:
    """cookie 与浏览器 profile 都落在隐私目录"""
    assert get_cookies_path().parent == get_private_dir()
    assert get_edge_session_dir().parent == get_private_dir()
    assert get_cookies_path().name == "cookies.json"
