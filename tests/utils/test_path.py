"""utils/path.py 测试用例"""

from pathlib import Path

from zhs.utils.path import (
    get_app_root,
    get_cache_dir,
    get_config_path,
    get_cookies_path,
    get_data_dir,
    get_logs_dir,
    get_private_dir,
    get_qrcode_path,
)


class TestGetDataDir:
    def test_returns_path_ending_with_data(self) -> None:
        """get_data_dir() 返回以 data 结尾的路径"""
        result = get_data_dir()
        assert result.name == "data"

    def test_returns_path_object(self) -> None:
        """get_data_dir() 返回 Path 对象"""
        result = get_data_dir()
        assert isinstance(result, Path)

    def test_creates_directory_if_not_exists(self) -> None:
        """get_data_dir() 目录不存在时会创建"""
        assert get_data_dir().is_dir()


class TestPrivateDir:
    """隐私数据目录（与程序文件隔离）"""

    def test_private_dir_under_data_dir(self) -> None:
        assert get_private_dir().parent == get_data_dir()
        assert get_private_dir().name == "private"

    def test_config_and_cookies_in_private_dir(self) -> None:
        assert get_config_path().parent == get_private_dir()
        assert get_cookies_path().parent == get_private_dir()

    def test_qrcode_in_private_dir(self) -> None:
        assert get_qrcode_path().parent == get_private_dir()


class TestGetConfigPath:
    def test_returns_path_ending_with_config_toml(self) -> None:
        """get_config_path() 返回以 config.toml 结尾的路径"""
        result = get_config_path()
        assert result.name == "config.toml"

    def test_returns_path_object(self) -> None:
        """get_config_path() 返回 Path 对象"""
        result = get_config_path()
        assert isinstance(result, Path)

    def test_parent_is_private_dir(self) -> None:
        """get_config_path() 的父目录是隐私数据目录"""
        config_path = get_config_path()
        assert config_path.parent == get_private_dir()


class TestLogsAndCache:
    def test_logs_dir_under_data_dir(self) -> None:
        assert get_logs_dir().parent == get_data_dir()
        assert get_logs_dir().name == "logs"

    def test_cache_dir_under_data_dir(self) -> None:
        assert get_cache_dir().parent == get_data_dir()
        assert get_cache_dir().name == "cache"


class TestGetAppRoot:
    def test_app_root_contains_project_marker(self) -> None:
        """程序根目录是含项目标记文件的那一层"""
        root = get_app_root()
        assert (root / "pyproject.toml").exists() or (root / ".git").exists()
