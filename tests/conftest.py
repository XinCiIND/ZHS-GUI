"""ZHS 测试全局 fixtures"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from zhs.config import AppConfig


@pytest.fixture
def fixtures_dir() -> Path:
    """测试 fixtures 目录"""
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def mock_config() -> AppConfig:
    """默认 AppConfig 实例"""
    return AppConfig()


@pytest.fixture
def api_response_factory() -> Any:
    """通用 API 响应工厂"""

    def _make(
        code: int = 0,
        data: dict[str, Any] | list[dict[str, Any]] | None = None,
        message: str = "",
        status: int = 200,
    ) -> dict[str, Any]:
        return {"code": code, "data": data or {}, "message": message, "status": status}

    return _make


# ---------------------------------------------------------------------------
# 网络护栏：测试期间禁止访问线上题库（enncy.cn）
#
# 题库客户端的单元测试用 respx 拦了线上域名（respx 在 HTTP 层拦截，不会走 DNS），
# 但其它测试链路可能间接创建真实客户端并发起查询——那会真的消耗用户的线上额度。
# 这里在 DNS 层挡掉该域名：既不影响 respx 的本地 mock，又能兜住任何漏网的真实请求。
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True, scope="session")
def _block_online_question_bank() -> Iterator[None]:
    """拦截线上题库域名的 DNS 解析，测试不得消耗用户额度"""
    import socket

    original = socket.getaddrinfo

    def guarded(host, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host and "enncy.cn" in str(host):
            raise OSError("测试禁止访问线上题库 enncy.cn")
        return original(host, *args, **kwargs)

    socket.getaddrinfo = guarded
    try:
        yield
    finally:
        socket.getaddrinfo = original
