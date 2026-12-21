"""深色 / 浅色主题"""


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


__all__ = [
    "Theme",
]
