"""文本与像素工具（滚动、截断、ANSI 清理）"""

from zhs_gui.common import ANSI_RE, Any, tkfont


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


__all__ = [
    "ANSI_RE",
    "Any",
    "fit_chars",
    "format_short",
    "scroll_text",
    "scroll_text_px",
    "strip_ansi",
]
