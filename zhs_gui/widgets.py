"""界面组件：日志泵、任务行、活动浮层"""

import contextlib

from zhs_gui.common import BAR_RE, DONE_RE, ETA_RE, Any, queue, time, tk, tkfont, ttk
from zhs_gui.utils import fit_chars, scroll_text, strip_ansi


class LogPump:
    """把工作线程 stdout 重定向到队列。

    区分两类输出：

    - 进度行（含 \r 前缀或匹配进度条格式）→ 走 progress 回调，只更新对应任务条

    - 普通日志 → 进日志面板

    """

    def __init__(self) -> None:

        self.q: queue.Queue[tuple[str, str]] = queue.Queue()

    def write(self, text: str) -> int:

        if not text:
            return 0

        clean = strip_ansi(text)

        # ETA / done 行没有进度条，但属于进度类信息，要走 progress 通道

        stripped = clean.strip()

        if "\r" in text or BAR_RE.search(clean) or ETA_RE.match(stripped) or DONE_RE.match(stripped):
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

        self.title_box = tk.Frame(self.frame, bg=t["bg"], width=self.TITLE_W, height=self.TITLE_H)

        self.title_box.pack(side="left", padx=(0, 8))

        self.title_box.pack_propagate(False)

        self.title_label = tk.Label(
            self.title_box,
            text="",
            anchor="w",
            font=("Microsoft YaHei UI", 11),
            bg=t["bg"],
            fg=t["fg"],
            bd=0,
        )

        self.title_label.pack(fill="both", expand=True)

        self.bar_bg = tk.Canvas(
            self.frame,
            width=self.BAR_W,
            height=18,
            highlightthickness=0,
            bd=0,
            bg=t["bg"],
        )

        # 中间弹性区：把进度条 / 百分比 / 状态整体推到右边，

        # 只有标题靠左，视觉上更整齐

        self.spacer = tk.Frame(self.frame, bg=t["bg"])

        self.spacer.pack(side="left", fill="x", expand=True)

        self.bar_bg.pack(side="right", padx=(6, 0))

        self._bar_rect = self.bar_bg.create_rectangle(0, 0, 0, 18, fill=t["accent"], outline="")

        self._bar_bg_rect = self.bar_bg.create_rectangle(0, 0, self.BAR_W, 18, fill=t["bar_bg"], outline="")

        self.bar_bg.tag_lower(self._bar_bg_rect)

        # 单个任务的剩余内容时间：视频任务显示"内容 mm:ss"，

        # 答题任务不是视频，显示 "--"

        self.time_label = tk.Label(
            self.frame,
            text="--",
            width=9,
            anchor="e",
            font=("Microsoft YaHei UI", 10),
            bg=t["bg"],
            fg=t["muted"],
            bd=0,
        )

        self.time_label.pack(side="right", padx=(6, 0))

        self.pct_label = tk.Label(
            self.frame,
            text="0.0%",
            width=8,
            anchor="e",
            font=("Consolas", 11),
            bg=t["bg"],
            fg=t["fg"],
            bd=0,
        )

        self.pct_label.pack(side="right")

        self.state_label = tk.Label(self.frame, text="", width=8, anchor="e", bg=t["bg"], fg=t["fg"], bd=0)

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

        self.title_label.config(text=scroll_text(text, self._title_offset, self._title_chars))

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
            self.header,
            text="",
            anchor="w",
            font=("Microsoft YaHei UI", 10, "bold"),
            bg=theme["sel_bg"],
            fg=theme["fg"],
            bd=0,
            cursor="hand2",
        )
        self.title.pack(side="left", anchor="w")
        # 标题可点可拖：单击折叠/展开，按住拖动整个面板
        for widget in (self.title, self.header):
            widget.bind("<ButtonPress-1>", self._on_title_press)
            widget.bind("<B1-Motion>", self._on_title_motion)
            widget.bind("<ButtonRelease-1>", self._on_title_release)
            widget.configure(cursor="hand2")
        self.close_btn = tk.Label(
            self.canvas,
            text="✕",
            font=("Microsoft YaHei UI", 9),
            bg=theme["sel_bg"],
            fg=theme["muted"],
            bd=0,
            cursor="hand2",
        )
        self.close_btn.bind("<Button-1>", lambda _e: self.close())
        self.status = tk.Label(
            self.content,
            text="",
            anchor="w",
            font=("Microsoft YaHei UI", 9),
            bg=theme["sel_bg"],
            fg=theme["muted"],
            bd=0,
        )
        self.status.pack(side="top", anchor="w", pady=(4, 0))
        self.bar = ttk.Progressbar(self.content, length=110, mode="determinate")
        self.detail = tk.Label(
            self.content,
            text="",
            anchor="nw",
            justify="left",
            font=("Consolas", 8),
            bg=theme["sel_bg"],
            fg=theme["line_dim"],
            bd=0,
        )
        self.detail.pack(side="top", anchor="w", pady=(4, 0))
        self._bg = None
        self._hide_job: Any = None
        self._visible = False
        self._pct: float | None = None
        self._detail = ""
        self._show_stack = False
        self._last_active = 0.0
        self._collapsed = False
        self._drag_start: tuple[int, int, int, int] | None = None
        self._drag_moved = False
        self._pos: tuple[int, int] | None = None
        # 用户是否手动拖动过：拖过才固定自定义位置，否则始终贴右下角
        self._user_moved = False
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
        # 统一重排：标题 → 状态 → 进度条 → 调用栈；折叠时只留标题
        for widget in (self.status, self.bar, self.detail):
            widget.pack_forget()
        if not self._collapsed:
            self.status.pack(side="top", anchor="w", pady=(4, 0))
            if self._pct is not None:
                self.bar.pack(side="top", anchor="w", pady=(4, 0))
            self.detail.pack(side="top", anchor="w", pady=(4, 0))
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
        self.canvas.create_window(w - self.PAD, self.PAD - 2, window=self.close_btn, anchor="ne")
        if self._visible:
            self._place()

    # ---------------- 标题交互：点击折叠 / 拖动面板 ----------------

    def _place(self) -> None:
        """把面板放到指定位置。

        默认用相对锚点（贴右下角）：窗口从小窗变全屏时位置随之更新，
        不会停在小窗时的旧坐标——此前用绝对像素记忆位置，导致放大后错位。
        只有用户手动拖动过（_user_moved）才固定为自定义位置。

        """
        if self._user_moved and self._pos is not None:
            w = self.canvas.winfo_width() or self._width()
            h = self.canvas.winfo_height() or 90
            rw = self.root.winfo_width()
            rh = self.root.winfo_height()
            x, y = self._pos
            # 窗口变小后要把自定义位置夹回可视范围内
            x = max(0, min(x, max(0, rw - w)))
            y = max(0, min(y, max(0, rh - h)))
            self._pos = (x, y)
            # anchor 必须换成 nw：x/y 是面板左上角坐标，
            # 沿用默认的 se 会把坐标当成右下角，导致位置偏移一个面板宽/高
            self.canvas.place_configure(x=x, y=y, relx=0.0, rely=0.0, anchor="nw")
            return
        # 默认：相对锚点，右下角内缩 12px
        self.canvas.place_configure(relx=1.0, rely=1.0, x=-12, y=-12, anchor="se")

    def _on_title_press(self, event: Any) -> None:
        """记录拖动起点。"""
        self._drag_start = (
            int(event.x_root),
            int(event.y_root),
            self.canvas.winfo_x(),
            self.canvas.winfo_y(),
        )
        self._drag_moved = False

    def _on_title_motion(self, event: Any) -> None:
        """按住标题拖动整个面板。"""
        if self._drag_start is None:
            return
        x0, y0, cx, cy = self._drag_start
        dx = int(event.x_root) - x0
        dy = int(event.y_root) - y0
        if abs(dx) > 3 or abs(dy) > 3:
            self._drag_moved = True
        if not self._drag_moved:
            return
        self._user_moved = True
        self._pos = (cx + dx, cy + dy)
        self._place()

    def _on_title_release(self, _event: Any) -> None:
        """没拖动就是点击：折叠 / 展开。"""
        dragged = self._drag_moved
        self._drag_start = None
        self._drag_moved = False
        if not dragged:
            self.toggle_collapse()

    def toggle_collapse(self) -> None:
        """折叠时只留标题行，再点一次展开。"""
        self._collapsed = not self._collapsed
        self._layout()
        self._place()

    # ---------------- 显示控制 ----------------

    def _cancel_hide(self) -> None:
        if self._hide_job is not None:
            with contextlib.suppress(Exception):
                self.root.after_cancel(self._hide_job)
            self._hide_job = None

    def show(
        self,
        title: str,
        status: str = "",
        pct: float | None = None,
        detail: str = "",
        label: str = "",
    ) -> None:
        """显示浮层。

        header 标题固定为全大写英文状态标签（RUNNING / STOPPING / DONE），
        中文详情放在下面的状态行；点标题可折叠/展开，按住标题可拖动面板。

        """

        self.title.config(text=(label or "RUNNING").upper())
        self.status.config(text=status or title)
        self._pct = pct
        self._show_stack = True
        if detail:
            self._detail = detail
            self.detail.config(text=detail)
        self._layout()
        self._place()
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

    def done(self, title: str = "操作已完成", label: str = "DONE") -> None:
        self.title.config(text=label.upper())
        self.status.config(text=title)
        self.detail.config(text="")
        self._collapsed = False
        self._pct = None
        self._show_stack = False
        self._layout()
        self._place()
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


__all__ = [
    "ActivityOverlay",
    "Any",
    "BAR_RE",
    "DONE_RE",
    "ETA_RE",
    "LogPump",
    "TaskRow",
    "fit_chars",
    "queue",
    "scroll_text",
    "strip_ansi",
    "time",
    "tk",
    "ttk",
]
