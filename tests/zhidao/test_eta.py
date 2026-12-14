"""ETA 预估测试：整门课程剩余时间估算（zhidao）。

核心口径：还需要的累计学习秒 = video_sec * end_threshold - 服务端已累计秒；
墙钟时间 = 累计秒 / 倍速 + 随机暂停期望开销 + 每视频固定开销。
"""

from typing import Any
from unittest.mock import MagicMock

import pytest

from zhs.zhidao.models import (
    CourseInfo,
    VideoChapter,
    VideoLesson,
    VideoSmallLesson,
    ZhidaoContext,
    ZhidaoCourse,
)
from zhs.zhidao.video import (
    ETA_VIDEO_OVERHEAD_SECONDS,
    ZhidaoVideoPlayer,
    estimate_course_remaining_seconds,
    format_duration,
    format_eta_line,
)


def _make_ctx(specs: list[tuple[int, int, int, int]]) -> ZhidaoContext:
    """specs: (video_id, video_sec, watch_state, study_total_time)"""
    videos: dict[int, VideoSmallLesson] = {}
    for vid, sec, state, total in specs:
        videos[vid] = VideoSmallLesson(
            video_id=vid,
            id=vid + 100000,
            name=f"视频{vid}",
            lesson_id=10,
            chapter_id=1,
            video_sec=sec,
            watch_state=state,
            study_total_time=total,
        )
    lesson = VideoLesson(id=10, name="1.1 第一节", video_small_lessons=list(videos.values()))
    chapter = VideoChapter(id=1, name="第一章", video_lessons=[lesson])
    course = ZhidaoCourse(
        secret="RAC1",
        course_name="测试课程",
        course_info=CourseInfo(course_id=1, name="测试课程"),
        recruit_id=2,
    )
    return ZhidaoContext(course=course, chapters=[chapter], videos=videos)


def _player(**kwargs: Any) -> ZhidaoVideoPlayer:
    return ZhidaoVideoPlayer(MagicMock(), **kwargs)


class TestFormatDuration:
    def test_below_one_hour(self) -> None:
        assert format_duration(0) == "00:00"
        assert format_duration(65) == "01:05"

    def test_above_one_hour(self) -> None:
        assert format_duration(3600) == "1:00:00"
        assert format_duration(3661) == "1:01:01"

    def test_negative_clamped(self) -> None:
        assert format_duration(-5) == "00:00"

    def test_eta_line_is_machine_parsable(self) -> None:
        line = format_eta_line(15342.4, 12)
        assert line.startswith("ETA 15342s")
        assert "4:15:42" in line


class TestEstimateRemaining:
    def test_fresh_course_uses_speed_and_overhead(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0), (2, 600, 0, 0)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        seconds, pending = player._estimate_remaining_seconds(ctx)
        need = 600 * 0.91 * 2
        assert pending == 2
        assert seconds == pytest.approx(need / 2.0 + 2 * ETA_VIDEO_OVERHEAD_SECONDS)

    def test_completed_videos_excluded(self) -> None:
        ctx = _make_ctx([(1, 600, 1, 600), (2, 600, 0, 0)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        seconds, pending = player._estimate_remaining_seconds(ctx)
        assert pending == 1
        assert seconds == pytest.approx(600 * 0.91 / 2.0 + ETA_VIDEO_OVERHEAD_SECONDS)

    def test_partial_progress_subtracted(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 300)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        seconds, pending = player._estimate_remaining_seconds(ctx)
        assert pending == 1
        assert seconds == pytest.approx((600 * 0.91 - 300) / 2.0 + ETA_VIDEO_OVERHEAD_SECONDS)

    def test_done_ids_excluded(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0), (2, 600, 0, 0)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        _, pending = player._estimate_remaining_seconds(ctx, {1})
        assert pending == 1

    def test_pause_overhead_accounted(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0)])
        base = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        with_pause = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0025, pause_seconds=30)
        a, _ = base._estimate_remaining_seconds(ctx)
        b, _ = with_pause._estimate_remaining_seconds(ctx)
        assert b > a
        assert b == pytest.approx(a * 1.075, rel=0.02)

    def test_all_completed_returns_zero(self) -> None:
        ctx = _make_ctx([(1, 600, 1, 0), (2, 600, 1, 0)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        seconds, pending = player._estimate_remaining_seconds(ctx)
        assert pending == 0
        assert seconds == 0.0

    def test_default_speed_is_1_5(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0)])
        player = _player(end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        seconds, _ = player._estimate_remaining_seconds(ctx)
        assert seconds == pytest.approx(600 * 0.91 / 1.5 + ETA_VIDEO_OVERHEAD_SECONDS)


class TestEmitEta:
    def test_eta_line_printed(self, capsys: pytest.CaptureFixture[str]) -> None:
        ctx = _make_ctx([(1, 600, 0, 0), (2, 600, 0, 0)])
        player = _player(speed=2.0, end_threshold=0.91, pause_chance=0.0, pause_seconds=0)
        player._emit_eta(ctx)
        out = capsys.readouterr().out
        assert "ETA " in out
        assert "s 剩余约" in out


class TestEstimateCourseRemainingSeconds:
    """公共估算函数（GUI 课程列表与核心刷课共用同一口径）。"""

    def test_all_completed_is_zero(self) -> None:
        ctx = _make_ctx([(1, 600, 1, 0), (2, 600, 1, 0)])
        seconds, pending = estimate_course_remaining_seconds(ctx, speed=2.0)
        assert pending == 0
        assert seconds == 0.0

    def test_matches_player_estimate(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0), (2, 900, 0, 0)])
        player = ZhidaoVideoPlayer(
            MagicMock(),
            speed=2.0,
            end_threshold=0.91,
            pause_chance=0.0025,
            pause_seconds=30,
        )
        a = player._estimate_remaining_seconds(ctx)
        b = estimate_course_remaining_seconds(
            ctx,
            speed=2.0,
            end_threshold=0.91,
            pause_chance=0.0025,
            pause_seconds=30,
        )
        assert a == pytest.approx(b)

    def test_done_ids_excluded(self) -> None:
        ctx = _make_ctx([(1, 600, 0, 0), (2, 600, 0, 0)])
        _, pending = estimate_course_remaining_seconds(ctx, done_ids={1})
        assert pending == 1
