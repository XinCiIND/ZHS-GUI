"""题库缓存的课程目录布局

题库缓存按课程分目录存放：

    data/cache/<课程名>/questions_bank.db

每个目录下的 course.json 记录 course_id / course_name，
用于把课程 ID 反查回目录（读缓存时往往只有 course_id）。
"""

from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_META_NAME = "course.json"
_INDEX_NAME = "_course_index.json"
_DB_NAME = "questions_bank.db"


def sanitize_course_name(name: str) -> str:
    """把课程名转成安全的文件夹名"""
    safe = _ILLEGAL.sub("_", name).strip().strip(".")
    safe = re.sub(r"\s+", " ", safe)
    if len(safe) > 60:
        safe = safe[:60]
    return safe or "未命名课程"


class CourseCacheLayout:
    """课程 → 缓存目录的映射"""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)
        self._resolved: dict[str, Path] = {}
        self._index: dict[str, str] = self._load_index()

    # --- 索引 ---

    @property
    def _index_path(self) -> Path:
        return self._root / _INDEX_NAME

    def _load_index(self) -> dict[str, str]:
        path = self._index_path
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}

    def _save_index(self) -> None:
        with contextlib.suppress(OSError):
            self._index_path.write_text(json.dumps(self._index, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- 目录解析 ---

    def dir_for(self, course_id: int | str, course_name: str = "") -> Path:
        """课程缓存目录（课程名优先；只给 course_id 时走索引/扫描）"""
        key = str(course_id)
        if key in self._resolved:
            return self._resolved[key]

        if course_name:
            target = self._create_dir(course_id, course_name)
            self._resolved[key] = target
            return target

        # 索引命中
        name = self._index.get(key)
        if name:
            candidate = self._root / name
            if candidate.is_dir():
                self._resolved[key] = candidate
                return candidate

        # 扫描目录里的 course.json 反查
        for candidate in sorted(self._root.iterdir()):
            if not candidate.is_dir() or candidate.name == _INDEX_NAME:
                continue
            meta = candidate / _META_NAME
            if not meta.exists():
                continue
            try:
                info = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if str(info.get("course_id")) == key:
                self._resolved[key] = candidate
                return candidate

        # 兜底：按 course_id 建目录
        target = self._root / f"course_{key}"
        target.mkdir(parents=True, exist_ok=True)
        self._resolved[key] = target
        return target

    def _create_dir(self, course_id: int | str, course_name: str) -> Path:
        """创建（或复用）课程目录，并登记索引"""
        key = str(course_id)
        safe = sanitize_course_name(course_name)
        target = self._root / safe
        if target.exists() and not self._belongs_to(target, course_id):
            target = self._root / f"{safe}_{key}"
        target.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            (target / _META_NAME).write_text(
                json.dumps({"course_id": course_id, "course_name": course_name}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if self._index.get(key) != target.name:
            self._index[key] = target.name
            self._save_index()
        return target

    @staticmethod
    def _belongs_to(directory: Path, course_id: int | str) -> bool:
        """目录是否已属于该课程"""
        meta = directory / _META_NAME
        if not meta.exists():
            return False
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        return str(info.get("course_id")) == str(course_id)

    def db_path(self, course_id: int | str, course_name: str = "") -> Path:
        """课程缓存数据库路径"""
        return self.dir_for(course_id, course_name) / _DB_NAME
