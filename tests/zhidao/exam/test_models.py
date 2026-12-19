"""知到考试数据模型测试"""

from zhs.zhidao.exam.models import ExamInfo, ExamListResult


class TestExamInfo:
    """考试列表项测试"""

    def test_from_api_data(self) -> None:
        """从 API 响应数据构造（驼峰转蛇形）"""
        data = {
            "id": "exam0001",
            "state": 1,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0001",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-01 00:00:00",
            "endDate": "2026-07-10 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
        }
        info = ExamInfo.from_api(data)
        assert info.id == "exam0001"
        assert info.state == 1
        assert info.score is None
        assert info.achieve_count == 0
        assert info.fa_student_exam_remain_count == 1
        assert info.course_id == 654321
        assert info.course_name == "测试课程"
        assert info.exam_id == "exam0001"
        assert info.exam_name == "测试考试"
        assert info.problem_num == 80
        assert info.total_score == "100"
        assert info.limit_time == 90
        assert info.start_time == "2026-07-01 00:00:00"
        assert info.end_date == "2026-07-10 23:59:59"
        assert info.student_start_time is None
        assert info.student_end_time is None
        assert info.submit_time is None

    def test_from_api_with_score(self) -> None:
        """已提交考试（带得分）"""
        data = {
            "id": "exam0001",
            "state": 1,
            "score": "76",
            "achieveCount": 1,
            "achieve": 0,
            "faStudentExamRemainCount": 0,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0001",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-01 00:00:00",
            "endDate": "2026-07-10 23:59:59",
            "studentStartTime": "2026-07-02 10:00:00",
            "studentEndTime": "2026-07-02 11:30:00",
            "submitTime": "2026-07-02 11:30:00",
        }
        info = ExamInfo.from_api(data)
        assert info.score == "76"
        assert info.achieve_count == 1
        assert info.fa_student_exam_remain_count == 0
        assert info.student_start_time == "2026-07-02 10:00:00"
        assert info.submit_time == "2026-07-02 11:30:00"

    def test_from_api_defaults(self) -> None:
        """缺失可选字段时使用默认值"""
        data = {
            "id": "x1",
            "state": 1,
            "courseId": 100,
            "courseName": "课程",
            "examId": "e1",
            "examName": "考试",
            "problemNum": 10,
            "totalScore": "50",
            "limitTime": 60,
            "startTime": "2026-01-01 00:00:00",
            "endDate": "2026-12-31 23:59:59",
        }
        info = ExamInfo.from_api(data)
        assert info.score is None
        assert info.achieve_count == 0
        assert info.achieve == 0
        assert info.fa_student_exam_remain_count == 0
        assert info.student_start_time is None
        assert info.student_end_time is None
        assert info.submit_time is None

    def test_from_api_none_achieve_count(self) -> None:
        """achieveCount=null 时转为 0（API 未答题时返回 null）"""
        data = {
            "id": "exam0002",
            "state": 1,
            "score": None,
            "achieveCount": None,  # API 返回 null
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0003",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-21 00:00:00",
            "endDate": "2026-07-31 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
        }
        info = ExamInfo.from_api(data)
        assert info.achieve_count == 0  # null → 0
        assert info.id == "exam0002"
        assert info.exam_name == "测试考试"

    def test_is_in_progress_by_progress_type(self) -> None:
        """progressType=2 表示已开考未提交"""
        data = {
            "id": "exam0002",
            "state": 1,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "courseType": 1,
            "examId": "exam0003",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-21 00:00:00",
            "endDate": "2026-07-31 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
            "progressType": 2,
            "backStatus": 0,
        }
        info = ExamInfo.from_api(data)
        assert info.progress_type == 2
        assert info.is_in_progress is True

    def test_not_in_progress_by_progress_type(self) -> None:
        """progressType=0 表示未开考"""
        data = {
            "id": "exam0001",
            "state": 1,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0001",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-01 00:00:00",
            "endDate": "2026-07-10 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
            "progressType": 0,
        }
        info = ExamInfo.from_api(data)
        assert info.progress_type == 0
        assert info.is_in_progress is False

    def test_state_2_is_in_progress(self) -> None:
        """state=2 表示已开考未提交"""
        data = {
            "id": "exam0002",
            "state": 2,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0003",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-21 00:00:00",
            "endDate": "2026-07-31 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
            "progressType": 0,
        }
        info = ExamInfo.from_api(data)
        assert info.state == 2
        assert info.is_in_progress is True

    def test_is_started_by_student_start_time(self) -> None:
        """studentStartTime 不为空表示已开考"""
        data = {
            "id": "exam0002",
            "state": 1,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0003",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-21 00:00:00",
            "endDate": "2026-07-31 23:59:59",
            "studentStartTime": "2026-07-21 10:00:00",
            "studentEndTime": None,
            "submitTime": None,
            "progressType": 0,
        }
        info = ExamInfo.from_api(data)
        assert info.is_started is True

    def test_not_started_when_all_empty(self) -> None:
        """studentStartTime=null, progressType=0, state=1 表示未开考"""
        data = {
            "id": "exam0001",
            "state": 1,
            "score": None,
            "achieveCount": 0,
            "achieve": 0,
            "faStudentExamRemainCount": 1,
            "courseId": 654321,
            "courseName": "测试课程",
            "examId": "exam0001",
            "examName": "测试考试",
            "problemNum": 80,
            "totalScore": "100",
            "limitTime": 90,
            "startTime": "2026-07-01 00:00:00",
            "endDate": "2026-07-10 23:59:59",
            "studentStartTime": None,
            "studentEndTime": None,
            "submitTime": None,
            "progressType": 0,
        }
        info = ExamInfo.from_api(data)
        assert info.is_started is False


class TestExamListResult:
    """考试列表结果测试"""

    def test_all_combines_uncompleted_and_completed(self) -> None:
        """all 属性合并未完成和已完成"""
        uncompleted = [_make_exam("e1", state=1, remain=1)]
        completed = [_make_exam("e2", state=1, remain=0, score="80")]
        result = ExamListResult(uncompleted=uncompleted, completed=completed)
        assert len(result.all) == 2
        assert result.all[0].id == "e1"
        assert result.all[1].id == "e2"

    def test_pending_filters_state_and_remain(self) -> None:
        """pending 筛选：state in (1,2) 且 studentEndTime 为空"""
        uncompleted = [
            _make_exam("e1", state=1, remain=1),  # 未开考
            _make_exam("e2", state=2, remain=1),  # 已开考未提交
            _make_exam("e3", state=1, remain=0),  # 无剩余次数但可做最后一次
            _make_exam("e4", state=4, remain=1),  # 已提交状态
        ]
        result = ExamListResult(uncompleted=uncompleted, completed=[])
        pending = result.pending
        assert len(pending) == 3
        assert pending[0].id == "e1"
        assert pending[1].id == "e2"
        assert pending[2].id == "e3"

    def test_pending_keeps_exam_with_student_end_time(self) -> None:
        """已开考的考试即使写入了 studentEndTime 也必须留在 pending

        平台在开考之后会把考试截止时间写进 studentEndTime，之前的过滤条件
        会把"已经开启考试"当成"没有待处理考试"（实测 2026-12-19）。
        """
        e_opened = _make_exam("e5", state=2, remain=1)
        e_opened.student_end_time = "2026-07-21 11:00:00"
        uncompleted = [
            _make_exam("e1", state=2, remain=1),
            e_opened,
        ]
        result = ExamListResult(uncompleted=uncompleted, completed=[])
        pending = result.pending
        assert len(pending) == 2
        assert [e.id for e in pending] == ["e1", "e5"]

    def test_pending_empty_when_no_uncompleted(self) -> None:
        """无未完成考试时 pending 为空"""
        result = ExamListResult(uncompleted=[], completed=[])
        assert result.pending == []


def _make_exam(
    exam_id: str,
    *,
    state: int = 1,
    remain: int = 1,
    score: str | None = None,
) -> ExamInfo:
    """构造测试用 ExamInfo"""
    return ExamInfo(
        id=exam_id,
        state=state,
        score=score,
        achieve_count=0,
        achieve=0,
        fa_student_exam_remain_count=remain,
        course_id=100,
        course_name="测试课程",
        exam_id=exam_id,
        exam_name="测试考试",
        problem_num=10,
        total_score="100",
        limit_time=60,
        start_time="2026-01-01 00:00:00",
        end_date="2026-12-31 23:59:59",
    )


class TestExamInfoTolerance:
    """考试字段容错回归测试（2026-12-19 实测修复）"""

    def test_null_limit_time_does_not_drop_exam(self) -> None:
        """平台对无时限的考试返回 limitTime=null，整条数据不能被丢弃"""
        info = ExamInfo.from_api(_api_dict(limitTime=None))
        assert info.limit_time is None
        assert info.exam_name == "期末考试"

    def test_null_counters_default_to_zero(self) -> None:
        """achieveCount / progressType / faStudentExamRemainCount 为 null 时按 0 处理"""
        info = ExamInfo.from_api(_api_dict(achieveCount=None, progressType=None, faStudentExamRemainCount=None))
        assert info.achieve_count == 0
        assert info.progress_type == 0
        assert info.fa_student_exam_remain_count == 0

    def test_empty_time_strings_normalized_to_none(self) -> None:
        """空串表示"无值"，不能当成已开考"""
        info = ExamInfo.from_api(_api_dict(studentStartTime="", studentEndTime="", submitTime=""))
        assert info.student_start_time is None
        assert info.student_end_time is None
        assert info.submit_time is None
        assert info.is_started is False

    def test_started_by_progress_type_only(self) -> None:
        """progressType=2 即已开考（state 仍是 1 时也算已开考）"""
        info = ExamInfo.from_api(_api_dict(state=1, progressType=2))
        assert info.is_started is True
        assert info.is_in_progress is True

    def test_submitted_by_state_4(self) -> None:
        """state=4 表示已交卷，不应再算作进行中"""
        info = ExamInfo.from_api(_api_dict(state=4))
        assert info.is_submitted is True
        assert info.is_in_progress is False


def _api_dict(**overrides: object) -> dict[str, object]:
    """构造 getStudentFinalExam 的原始响应元素"""
    data: dict[str, object] = {
        "id": "exam0001",
        "state": 1,
        "score": None,
        "achieveCount": 0,
        "achieve": 0,
        "faStudentExamRemainCount": 1,
        "courseId": 654321,
        "courseName": "测试课程",
        "examId": "exam0001",
        "examName": "期末考试",
        "problemNum": 80,
        "totalScore": "100",
        "limitTime": 90,
        "startTime": "2026-07-01 00:00:00",
        "endDate": "2026-07-10 23:59:59",
        "studentStartTime": None,
        "studentEndTime": None,
        "submitTime": None,
    }
    data.update(overrides)
    return data
