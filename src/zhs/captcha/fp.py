"""fp 的读取与格式校验。

fp 是 IRisk 设备指纹，约 190 字符，尾段为 ``:13 位毫秒时间戳``。
只能由使用者手动采集后整串填入配置，不支持续期或改写。
"""

import re

FP_MIN_LEN = 150
FP_MAX_LEN = 260
_FP_TAIL = re.compile(r":\d{13}$")
# fp 尾段是采集时刻的 13 位毫秒时间戳。实测超过约 1 小时后，
# 易盾仍会签发 validate，但知到服务端校验会以「滑动验证码校验失败」拒绝。
# 因此 fp 需要按新鲜度判断是否该重新采集。
FP_MAX_AGE_SECONDS = 3600.0


def fp_age_seconds(fp: str) -> float | None:
    """返回 fp 的采集时间距今多少秒；无法解析时返回 None。"""
    m = _FP_TAIL.search(normalize_fp(fp))
    if not m:
        return None
    try:
        # 正则无捕获组，整个匹配就是 ":13位时间戳"
        ts = int(m.group(0).lstrip(":")) / 1000.0
    except ValueError:
        return None
    import time

    return max(0.0, time.time() - ts)


def is_fp_fresh(fp: str, max_age: float = FP_MAX_AGE_SECONDS) -> bool:
    """fp 是否足够新。无法解析时间戳时按新鲜处理（交给实际校验兜底）。"""
    age = fp_age_seconds(fp)
    if age is None:
        return True
    return age <= max_age


def normalize_fp(text: str) -> str:
    """规范化 fp：去空白换行、去包裹引号、必要时做 URL 解码。

    fp 里出现 %2B / %2F 之类，说明它是从 URL 编码形式拿到的
    （例如 CDP Network.getCookies 或 document.cookie 未解���），
    必须解码后才是易盾认的原始值。
    """
    s = text.strip().strip('"').strip("'").replace("\r", "").replace("\n", "")
    if "%" in s:
        try:
            from urllib.parse import unquote

            decoded = unquote(s)
            # 只有解码后看起来更像原始 fp（长度合理且不再含大量百分号）才采用
            if decoded and decoded.count("%") < s.count("%"):
                s = decoded
        except Exception:
            pass
    return s


def validate_fp_format(fp: str) -> list[str]:
    """返回问题列表，空列表表示格式合法。"""
    problems: list[str] = []
    if not fp:
        problems.append("fp 为空")
        return problems
    if not (FP_MIN_LEN <= len(fp) <= FP_MAX_LEN):
        problems.append(f"长度异常: {len(fp)}（预期约 190）")
    if not _FP_TAIL.search(fp):
        problems.append("尾段不是 :13位毫秒时间戳")
    if "%" in fp:
        problems.append("疑似未做 decodeURIComponent（含 %xx）")
    return problems


__all__ = ["FP_MAX_LEN", "FP_MIN_LEN", "normalize_fp", "validate_fp_format"]
