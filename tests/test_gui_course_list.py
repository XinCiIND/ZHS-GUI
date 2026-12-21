"""课程列表去重回归测试（2026-12-21 实测）

登录态过期后重新导入登录态并刷新课程，同一门课程在列表里出现了两次。
根因：登录过期时旧实现直接 tree.insert 追加"登录已过期"的行（旧行没删），
而刷新时的行索引只按 courseId 键，重复行既不会被删也不会被复用。
"""

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # CI 用 uv run pytest，不会把仓库根放进 sys.path
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def gui() -> Any:
    """导入 GUI 模块（导入时会 chdir 到项目根，用完立刻还原）"""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    cwd = os.getcwd()
    try:
        import zhs_gui
    finally:
        os.chdir(cwd)
    return zhs_gui


@pytest.fixture(scope="module")
def app(gui: Any) -> Iterator[Any]:
    tk = pytest.importorskip("tkinter")
    gui.App._init_session = lambda self: None
    try:
        root = tk.Tk()
    except Exception as exc:  # pragma: no cover - 无显示环境
        pytest.skip(f"Tk 不可用: {exc}")
    root.geometry("1200x860+-32000+-32000")
    inst = gui.App(root)
    root.update()
    yield inst
    root.destroy()


class _Course:
    """课程列表行需要的最小字段集合"""

    def __init__(self, course_id: int, recruit_id: str, course_name: str = "测试课程") -> None:
        self.course_id = course_id
        self.recruit_id = recruit_id
        self.course_name = course_name


def _clear(app: Any) -> None:
    for item in app.tree.get_children():
        app.tree.delete(item)


class TestCourseListNoDuplicates:
    """课程列表不允许出现重复行"""

    def test_login_expired_marks_row_instead_of_appending(self, app: Any) -> None:
        """登录过期只改状态，不新增行"""
        _clear(app)
        app._courses = [_Course(204821, "552311")]
        app.tree.insert("", "end", values=("测试课程", 204821, "552311", "未开始", "-"))

        app._mark_courses_login_expired()

        rows = app.tree.get_children()
        assert len(rows) == 1
        assert app.tree.item(rows[0], "values")[3] == "登录已过期"

    def test_login_expired_twice_still_single_row(self, app: Any) -> None:
        """反复刷新（登录过期）也不会堆出多行"""
        _clear(app)
        app._courses = [_Course(204821, "552311")]
        app.tree.insert("", "end", values=("测试课程", 204821, "552311", "未开始", "-"))

        app._mark_courses_login_expired()
        app._mark_courses_login_expired()

        assert len(app.tree.get_children()) == 1

    def test_duplicate_rows_are_collapsed(self, app: Any) -> None:
        """历史遗留的重复行在索引时合并为一行"""
        _clear(app)
        app.tree.insert("", "end", values=("测试课程", 204821, "552311", "未开始", "-"))
        app.tree.insert("", "end", values=("测试课程", 204821, "552311", "登录已过期", "-"))

        index = app._index_course_rows()

        assert len(app.tree.get_children()) == 1
        assert len(index) == 1

    def test_same_course_different_enrollment_kept_separate(self, app: Any) -> None:
        """同一门课的不同招募（不同账号）应视为两条，不算重复"""
        _clear(app)
        app.tree.insert("", "end", values=("测试课程", 204821, "552311", "未开始", "-"))
        app.tree.insert("", "end", values=("测试课程", 204821, "552312", "未开始", "-"))

        index = app._index_course_rows()

        assert len(app.tree.get_children()) == 2
        assert len(index) == 2
