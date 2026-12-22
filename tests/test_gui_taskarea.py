"""GUI 回归测试：任务进度区可见性、任务行对齐与滚动、视频完成状态、课程列表剩余时间。

背景：任务切换后 scrollregion 残留上一个任务的高度，视图停在旧底部，
新任务的进度条全部落在视口外，界面看起来"任务进度区不显示"。

注意：同一进程内反复创建/销毁 Tk 根实例会让后续实例初始化失败，
所以这里整个模块共用一个根实例与一个 App，用例各自重置状态。
"""

import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gui() -> Any:
    """导入 GUI 模块（导入时会 chdir 到项目根，用完立刻还原）。"""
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
    # 放到屏幕外，避免测试时弹窗打扰
    root.geometry("1200x860+-32000+-32000")
    inst = gui.App(root)
    root.update()
    yield inst
    root.destroy()


@pytest.fixture(autouse=True)
def _reset(app: Any) -> None:
    """每个用例从干净状态开始。"""
    app._clear_tasks()
    app._active_course_id = 0
    app._video_task_active = False
    app._course_items = {}
    app._course_marquee = {}
    app._course_plan = {}
    app.root.update()


def _feed(app: Any, vid: int, pct: float = 10.0) -> None:
    bar = "#" * int(pct / 5)
    line = f"playing {vid} [{bar}{' ' * (40 - len(bar))}] {pct:.1f}%"
    app._handle_progress("\r" + line)


def _row_visible(app: Any, key: str) -> bool:
    row = app._rows[key]
    canvas = app.task_canvas
    top = canvas.canvasy(0)
    y = row.frame.winfo_y()
    return bool(y >= top - 1 and y < top + canvas.winfo_height())


class TestTaskAreaVisibility:
    def test_new_task_rows_visible_after_switch(self, app: Any) -> None:
        """任务 A 结束后开始任务 B，新任务的进度条必须落在视口内。"""
        for i in range(60):
            _feed(app, 1000 + i, 50.0)
        app.root.update()
        assert len(app._rows) == 60

        app._clear_tasks()
        app.root.update()

        _feed(app, 2001, 10.0)
        app.root.update()

        assert "v:2001" in app._rows
        assert _row_visible(app, "v:2001")

    def test_scrollregion_tracks_content(self, app: Any) -> None:
        """scrollregion 必须随内容变化，不能残留上一个任务的高度。"""
        for i in range(40):
            _feed(app, 3000 + i, 50.0)
        app.root.update()
        app._clear_tasks()
        app.root.update()
        _feed(app, 4001, 10.0)
        app.root.update()
        region = app.task_canvas.cget("scrollregion").split()
        content_h = app.task_inner.winfo_reqheight()
        assert float(region[3]) == pytest.approx(content_h, abs=4)


class TestTaskRowLayout:
    def test_progress_bars_align_across_rows(self, app: Any) -> None:
        """标题长短不同时，进度条位置必须一致。"""
        _feed(app, 8001)
        _feed(app, 8002)
        app.root.update()
        app._rows["v:8001"].set_title("短标题")
        app._rows["v:8002"].set_title("非常非常长的视频标题" * 4)
        app.root.update()
        x1 = app._rows["v:8001"].bar_bg.winfo_x()
        x2 = app._rows["v:8002"].bar_bg.winfo_x()
        assert x1 == x2

    def test_long_title_is_truncated_and_scrolls(self, app: Any) -> None:
        """超长标题按最大长度截断，并滚动显示。"""
        _feed(app, 7001)
        app.root.update()
        row = app._rows["v:7001"]
        long_name = "液压缸自动往返回路组装与调试以及故障分析与维护保养教程"
        row.set_title(long_name)
        app.root.update()
        shown = row.title_label.cget("text")
        assert 0 < len(shown) < len(long_name)
        before = shown
        for _ in range(3):
            row.advance_title()
        assert row.title_label.cget("text") != before

    def test_short_title_not_truncated(self, app: Any) -> None:
        _feed(app, 7002)
        app.root.update()
        row = app._rows["v:7002"]
        row.set_title("压力损失")
        app.root.update()
        assert row.title_label.cget("text") == "压力损失"


class TestVideoDoneSignal:
    def test_done_line_marks_completed(self, app: Any) -> None:
        """核心层报告 done 后，任务行不能再停在"播放中"。"""
        _feed(app, 9001, 88.0)
        app.root.update()
        row = app._rows["v:9001"]
        assert row.state_label.cget("text") == "播放中"
        app._handle_progress("      done 9001\n")
        app.root.update()
        assert row.state_label.cget("text") == "完成"
        assert row.pct == 100.0

    def test_done_line_for_unknown_video_is_ignored(self, app: Any) -> None:
        app._handle_progress("      done 999999\n")
        app.root.update()


class TestCourseListEta:
    def test_tree_has_eta_column(self, app: Any) -> None:
        cols = list(app.tree.cget("columns"))
        assert "eta" in cols
        assert app.tree.heading("eta", "text") == "视频预计时间"

    def test_core_eta_updates_course_row(self, app: Any) -> None:
        """核心层上报整门课剩余时间 -> 写回课程列表对应行。"""
        item = app.tree.insert("", "end", values=("液压与气动技术", 123, 456, "0/0 已提交", "-"))
        app._course_items[123] = item
        app._active_course_id = 123
        app._handle_progress("  ETA 15342s 剩余约 4:15:42（12 个视频待刷）\n")
        app.root.update()
        values = list(app.tree.item(item, "values"))
        assert values[4] == "4:15:42"


class TestResponsiveToolbar:
    """顶栏按优先级收纳：窄屏必须保住关键按钮，且不能溢出窗口。"""

    PRIORITY = ("刷新课程", "停止任务", "登录浏览器", "导入登录态", "登出")

    def _texts(self, app: Any) -> list[str]:
        out = []
        for it in app._tool_items:
            w = it["w"]
            if w.winfo_ismapped():
                try:
                    out.append(str(w.cget("text")))
                except Exception:
                    out.append("<combo>")
        return out

    def test_priority_buttons_survive_narrow_window(self, app: Any) -> None:
        old = app.root.geometry()
        try:
            app.root.geometry("900x680")
            app.root.update()
            app.root.update_idletasks()
            texts = self._texts(app)
            for name in self.PRIORITY:
                assert name in texts, f"窄屏下丢失关键按钮: {name}"
        finally:
            app.root.geometry(old)
            app.root.update()

    def test_toolbar_never_overflows(self, app: Any) -> None:
        for width in ("900x680", "1100x760", "1400x860"):
            app.root.geometry(width)
            app.root.update()
            app.root.update_idletasks()
            assert app.bar.winfo_reqwidth() <= app.bar.winfo_width(), (
                f"顶栏在 {width} 下溢出：{app.bar.winfo_reqwidth()} > {app.bar.winfo_width()}"
            )

    def test_task_row_is_right_aligned(self, app: Any) -> None:
        """任务行：名称靠左，进度条/百分比/状态整体靠右。"""
        _feed(app, 9101)
        _feed(app, 9102)
        app.root.update()
        row = app._rows["v:9101"]
        frame_w = row.frame.winfo_width()
        right_edge = row.bar_bg.winfo_x() + row.bar_bg.winfo_width()
        assert right_edge <= frame_w
        # 进度条应贴近右边界（留出状态标签的宽度）
        assert frame_w - right_edge < 90


class TestLocalEta:
    """「视频预计时间」本地实时推算：不需要联网，答题任务不计时。"""

    def _row(self, app: Any, cid: int = 123) -> str:
        item = app.tree.insert("", "end", values=("课程", cid, 456, "-", "-"))
        app._course_items[cid] = item
        return str(item)

    def test_course_eta_counts_down_locally(self, app: Any) -> None:
        item = self._row(app)
        app._update_course_row(123, "0/0 已提交", 1000.0, 2)
        before = list(app.tree.item(item, "values"))[4]
        plan = app._course_plan[123]
        app._active_course_id = 123
        app._video_task_active = True
        try:
            # 模拟已过去 100 秒
            plan["last"] = time.time() - 100
            app._tick_course_eta()
            after = list(app.tree.item(item, "values"))[4]
            assert before != after, "预计时间应随刷课进度递减"
            assert plan["video_sec"] < 1000.0
        finally:
            app._active_course_id = 0
            app._video_task_active = False

    def test_pause_time_not_counted(self, app: Any) -> None:
        """暂停期间视频进度不前进，不应消耗预计时间。"""
        self._row(app)
        app._update_course_row(123, "-", 1000.0, 2)
        plan = app._course_plan[123]
        app._active_course_id = 123
        app._video_task_active = True
        try:
            plan["last"] = time.time() - 50
            plan["frozen"] = 50.0
            app._tick_course_eta()
            assert plan["video_sec"] > 999.9
        finally:
            app._active_course_id = 0
            app._video_task_active = False

    def test_scan_does_not_reset_live_countdown(self, app: Any) -> None:
        """扫描回来的服务端旧快照不能把正在走的倒计时拉回整门课时长。"""
        item = app.tree.insert("", "end", values=("课程", 123, 456, "-", "-"))
        app._course_items[123] = item
        app._update_course_row(123, "-", 1000.0, 2)
        plan = app._course_plan[123]
        # 本地已经刷掉不少（服务端 studyTotalTime 不知道，本地更准）
        plan["video_sec"] = 300.0
        app._active_course_id = 123
        app._video_task_active = True
        try:
            # 扫描又回来了，服务端快照仍是旧值
            app._update_course_row(123, "-", 1000.0, 2)
            assert plan["video_sec"] == 300.0, "扫描结果冲掉了正在走的倒计时"
        finally:
            app._active_course_id = 0
            app._video_task_active = False

    def test_scan_fills_missing_plan(self, app: Any) -> None:
        """还没有计划的课程，扫描结果直接建立计划。"""
        item = app.tree.insert("", "end", values=("课程", 456, 1, "-", "-"))
        app._course_items[456] = item
        app._update_course_row(456, "-", 800.0, 3)
        assert app._course_plan[456]["video_sec"] == 800.0
        assert app._course_plan[456]["pending"] == 3

    def test_countdown_frozen_when_no_video_task(self, app: Any) -> None:
        """没有在刷视频时，倒计时必须冻结（任务停了不能还自己往下走）。"""
        self._row(app)
        app._update_course_row(123, "-", 1000.0, 2)
        plan = app._course_plan[123]
        app._active_course_id = 123
        app._video_task_active = False
        try:
            plan["last"] = time.time() - 60
            app._tick_course_eta()
            assert plan["video_sec"] == 1000.0, "停掉任务后倒计时仍在推进"
        finally:
            app._active_course_id = 0

    def test_stop_button_freezes_countdown(self, app: Any) -> None:
        """点「停止任务」会立刻冻结倒计时。"""
        app._video_task_active = True
        app._on_stop()
        assert app._video_task_active is False

    def test_core_eta_recalibrates_local_plan(self, app: Any) -> None:
        """核心层上报的剩余时间用于校准本地计划基线。"""
        self._row(app)
        app._update_course_row(123, "-", 1000.0, 1)
        app._active_course_id = 123
        try:
            app._apply_course_eta(600)
            plan = app._course_plan[123]
            # 墙钟 600s = video_sec/speed + pending*4  -> 反推应明显小于 1000
            assert plan["video_sec"] != 1000.0
            assert plan["video_sec"] > 0
        finally:
            app._active_course_id = 0

    def test_done_line_recalibrates_plan(self, app: Any) -> None:
        self._row(app)
        app._update_course_row(123, "-", 1000.0, 5)
        app._active_course_id = 123
        try:
            app._handle_progress("      done 6101 v=800 n=4\n")
            app.root.update()
            plan = app._course_plan[123]
            assert plan["video_sec"] == 800.0
            assert plan["pending"] == 4
        finally:
            app._active_course_id = 0

    def test_video_row_shows_single_video_eta(self, app: Any) -> None:
        """任务行显示剩余内容时间（随倍速变化，能看出倍速是否生效）。"""
        app._handle_progress("\rplaying 5101 [####################] 45.0% eta=125s v=250s")
        app.root.update()
        assert app._rows["v:5101"].time_label.cget("text") == "内容 4:10"

    def test_homework_row_shows_dash(self, app: Any) -> None:
        """答题任务不是视频，时间字段显示 --。"""
        app._handle_progress("[####      ] 50.0% [单选] 下面哪个是正确答案")
        app.root.update()
        rows = [r for k, r in app._rows.items() if k.startswith("hw:")]
        assert rows, "应生成作业任务行"
        assert rows[0].time_label.cget("text") == "--"

    def test_full_progress_shows_completed(self, app: Any) -> None:
        """进度到 100% 时状态应为"完成"，不是"播放中"。"""
        app._handle_progress("\rplaying 9201 [####################] 100.0% eta=0s v=0s")
        app.root.update()
        row = app._rows["v:9201"]
        assert row.state_label.cget("text") == "完成"
        assert row.pct == 100.0

    def test_completed_video_not_reverted_by_later_progress(self, app: Any) -> None:
        """核心层播完会重打一次进度行，不能把状态拉回"播放中"。"""
        app._handle_progress("\rplaying 9202 [####################] 100.0% eta=0s v=0s")
        app._handle_progress("      done 9202 v=100 n=1\n")
        app._handle_progress("\rplaying 9202 [########################################] 100.0% eta=0s v=0s")
        app.root.update()
        row = app._rows["v:9202"]
        assert row.state_label.cget("text") == "完成"

    def test_homework_completion_not_reverted(self, app: Any) -> None:
        """作业完成后再来进度行，状态保持"达标"。"""
        app._handle_progress("[####      ] 50.0% [单选] 正确答案")
        app.root.update()
        row = app._rows.get("hw:作业")
        assert row is not None
        app._capture_context("完成: 作业 100%")
        app._handle_progress("[####      ] 50.0% [单选] 正确答案")
        app.root.update()
        assert row.state_label.cget("text") == "达标 100%"


class TestSpeedLiveChange:
    """倍速在运行期可即时调整。"""

    def test_speed_change_sets_override(self, app: Any) -> None:
        from zhs.zhidao.video import get_speed_override, set_speed_override

        try:
            app.speed.set("2.0")
            app._on_speed_change()
            assert get_speed_override() == 2.0
        finally:
            set_speed_override(None)

    def test_course_eta_uses_live_speed(self, app: Any) -> None:
        """课程预计时间用的是界面实时倍速，改倍速立刻重算。"""
        item = app.tree.insert("", "end", values=("课程", 321, 456, "-", "-"))
        app._course_items[321] = item
        app._update_course_row(321, "-", 1000.0, 1)
        fast = list(app.tree.item(item, "values"))[4]
        app.speed.set("1.0")
        app._on_speed_change()
        slow = list(app.tree.item(item, "values"))[4]
        assert fast != slow, "改倍速后课程预计时间应立即变化"
        from zhs.zhidao.video import set_speed_override

        set_speed_override(None)


class _FakeEvent:
    """模拟 Tk 鼠标事件（只需要 x_root / y_root）。"""

    def __init__(self, x_root: int, y_root: int) -> None:
        self.x_root = x_root
        self.y_root = y_root


class TestAccountSwitchAndOverlay:
    """切号必须清掉上一个账号的课程计划；右下角要有活动提示。"""

    def test_reset_course_state_clears_plan(self, app: Any) -> None:
        item = app.tree.insert("", "end", values=("课程", 123, 456, "-", "-"))
        app._course_items[123] = item
        app._update_course_row(123, "-", 1000.0, 2)
        assert app._course_plan
        app._reset_course_state()
        assert app._course_plan == {}
        assert app._active_course_id == 0
        assert app._video_task_active is False

    def test_new_account_gets_fresh_plan(self, app: Any) -> None:
        """旧账号显示"已完成"的课程，换账号后不能沿用旧计划。"""
        item = app.tree.insert("", "end", values=("课程", 123, 456, "-", "-"))
        app._course_items[123] = item
        app._update_course_row(123, "-", 1000.0, 0)  # 旧账号：全部刷完
        assert app._plan_wall_text(123) == "已完成"
        # 换账号
        app._reset_course_state()
        item2 = app.tree.insert("", "end", values=("课程", 123, 456, "-", "-"))
        app._course_items[123] = item2
        app._update_course_row(123, "-", 1000.0, 2)  # 新账号：还有 2 个没刷
        assert app._plan_wall_text(123) != "已完成"

    def test_activity_overlay_shows_progress(self, app: Any) -> None:
        """弹幕面板：标题全大写标签 + 中文状态行 + 进度条，可手动关闭。"""
        app._activity.show("正在刷新课程列表 3/8", pct=37.5, label="RUNNING")
        app.root.update()
        assert app._activity.title.cget("text") == "RUNNING"
        assert app._activity.status.cget("text") == "正在刷新课程列表 3/8"
        assert app._activity.canvas.winfo_ismapped() == 1
        app._activity.close()
        app.root.update()
        assert app._activity.canvas.winfo_ismapped() == 0

    def test_activity_overlay_title_is_uppercase(self, app: Any) -> None:
        """浮层标题统一全大写（RUNNING / STOPPING / DONE）。"""
        app._activity.show("正在执行：刷视频", label="running")
        app.root.update()
        assert app._activity.title.cget("text") == "RUNNING"
        app._activity.show("正在停止任务…", label="STOPPING")
        app.root.update()
        assert app._activity.title.cget("text") == "STOPPING"
        app._activity.done("刷视频 已完成")
        app.root.update()
        assert app._activity.title.cget("text") == "DONE"

    def test_activity_overlay_click_title_toggles_collapse(self, app: Any) -> None:
        """点标题能折叠 / 展开（之前点了没反应）。"""
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()
        assert app._activity.status.winfo_ismapped() == 1

        app._activity.toggle_collapse()
        app.root.update()
        assert app._activity._collapsed is True
        assert app._activity.status.winfo_ismapped() == 0

        app._activity.toggle_collapse()
        app.root.update()
        assert app._activity._collapsed is False
        assert app._activity.status.winfo_ismapped() == 1

    def test_activity_overlay_follows_window_resize(self, app: Any) -> None:
        """窗口放大后浮层要重新贴到右下角（此前停在小窗时的旧坐标）。"""
        app.root.geometry("1200x860+-32000+-32000")
        app.root.update()
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()

        small = app._activity.canvas.winfo_x(), app._activity.canvas.winfo_y()

        # 放大窗口（模拟全屏）
        app.root.geometry("1900x1000+-32000+-32000")
        app.root.update()
        app._activity.relayout()
        app.root.update()

        big = app._activity.canvas.winfo_x(), app._activity.canvas.winfo_y()

        # 位置应随窗口右下角移动（x 变大），而不是停在旧坐标
        assert big[0] > small[0], f"浮层未跟随窗口放大: {small} -> {big}"
        # 且仍在窗口内
        root_w = app.root.winfo_width()
        root_h = app.root.winfo_height()
        assert big[0] + app._activity.canvas.winfo_width() <= root_w
        assert big[1] + app._activity.canvas.winfo_height() <= root_h

    def test_activity_overlay_keeps_user_dragged_position(self, app: Any) -> None:
        """用户手动拖动后，位置按用户意愿固定（不被重置回右下角）。"""
        app.root.geometry("1200x860+-32000+-32000")
        app.root.update()
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()

        # 往左拖（默认贴在最右，往右拖会被夹在边界内看不出变化）
        app._activity._on_title_press(_FakeEvent(500, 500))
        app._activity._on_title_motion(_FakeEvent(200, 540))
        app.root.update()
        assert app._activity._user_moved is True
        dragged_x = app._activity.canvas.winfo_x()
        assert dragged_x < app.root.winfo_width() - app._activity.canvas.winfo_width() - 10

        # 放大窗口后仍保持用户设定的位置
        app.root.geometry("1900x1000+-32000+-32000")
        app.root.update()
        app._activity.relayout()
        app.root.update()
        assert app._activity.canvas.winfo_x() == dragged_x

    def test_activity_overlay_title_click_event_toggles(self, app: Any) -> None:
        """标题上真的绑了鼠标事件：按下-抬起（未拖动）等于点击。"""
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()
        before = app._activity._collapsed
        app._activity._on_title_press(_FakeEvent(100, 100))
        app._activity._on_title_release(_FakeEvent(100, 100))
        app.root.update()
        assert app._activity._collapsed is not before

    def test_activity_overlay_drag_moves_panel(self, app: Any) -> None:
        """按住标题拖动可以移动面板位置。"""
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()
        start = app._activity._pos
        app._activity._on_title_press(_FakeEvent(500, 500))
        app._activity._on_title_motion(_FakeEvent(560, 540))
        app.root.update()
        assert app._activity._pos != start
        assert app._activity._drag_moved is True
        app._activity._on_title_release(_FakeEvent(560, 540))

    def test_activity_overlay_done_shows_completed(self, app: Any) -> None:
        app._activity.show("正在执行：刷视频", label="RUNNING")
        app.root.update()
        app._activity.done("刷视频 已完成")
        app.root.update()
        assert app._activity.title.cget("text") == "DONE"
        assert "已完成" in app._activity.status.cget("text")
        assert app._activity.canvas.winfo_ismapped() == 1

    def test_activity_overlay_scales_with_window(self, app: Any) -> None:
        """宽度按窗口比例自适应，小窗口与全屏都不突兀。"""
        app.root.geometry("900x680+-32000+-32000")
        app.root.update()
        app._activity.show("正在执行：刷新课程列表", label="RUNNING")
        app.root.update()
        narrow = int(app._activity.canvas.cget("width"))
        app.root.geometry("1600x900+-32000+-32000")
        app.root.update()
        app._activity.relayout()
        app.root.update()
        wide = int(app._activity.canvas.cget("width"))
        assert narrow < wide
        assert narrow >= app._activity.MIN_W and wide <= app._activity.MAX_W
