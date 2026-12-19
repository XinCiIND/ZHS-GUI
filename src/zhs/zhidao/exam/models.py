"""知到考试数据模型

定义知到考试相关的 pydantic 模型：
- ExamInfo: 考试列表项（getStudentFinalExam 返回的 rt 数组元素）
- ExamListResult: 考试列表查询结果（未交卷 + 已交卷）

与知到作业 HomeworkItem 的主要区别：
- flag 含义不同：考试 flag=1=未完成/0=已完成，作业 flag=1=未提交/2=已提交
- 考试有时限 limitTime（分钟），作业无时限
- 考试有剩余次数 faStudentExamRemainCount，作业用 backNum（重做次数）
- 考试有学生开考/结束时间 studentStartTime/EndTime，作业无
- rt 结构不同：考试为数组，作业为 {result, next, studentHomeworkList}

字段容错（2026-12-19 实测修复）：
平台对"已交卷且无时限"的考试返回 limitTime=null、progressType=null、
faStudentExamRemainCount=null，而 limit_time 之前声明为必填 int，
pydantic 校验失败后整条考试被静默丢弃——一次扫描 12 条只活下来 1 条，
统计数字与待处理列表全都不准。现在所有字段都有默认值，单条数据异常
不会再让整门课的考试列表消失。
"""

from typing import Any

from pydantic import BaseModel, Field


def _opt_str(value: Any) -> str | None:
    """把空串 / None 统一成 None（平台用空串表示"没有值"）。"""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class ExamInfo(BaseModel):
    """知到考试信息（来自 getStudentFinalExam 的 rt 数组元素）

    对应 API 字段（驼峰命名）：
    - id → id（学生考试记录 ID，即 stuExamId）
    - examId → exam_id
    - courseId → course_id
    - faStudentExamRemainCount → fa_student_exam_remain_count（剩余考试次数）
    - limitTime → limit_time（考试时限，分钟；平台可能返回 null）
    """

    id: str = Field(default="", description="学生考试记录 ID（即 stuExamId）")
    state: int = Field(default=0, description="考试状态：1=未开考，2=已开考未提交，4=已提交")
    score: str | None = Field(default=None, description="得分（未提交时为 None）")
    achieve_count: int = Field(default=0, description="已答次数")
    achieve: int = Field(default=0, description="达标分数")
    fa_student_exam_remain_count: int = Field(default=0, description="剩余考试次数（考试特有，作业无此字段）")
    course_id: int = Field(default=0, description="课程 ID")
    course_name: str = Field(default="", description="课程名称")
    exam_id: str = Field(default="", description="考试 ID")
    exam_name: str = Field(default="", description="考试名称")
    problem_num: int = Field(default=0, description="题目数量")
    total_score: str | None = Field(default=None, description="总分")
    limit_time: int | None = Field(default=None, description="考试时限（分钟）；平台对无时限的考试返回 null")
    start_time: str = Field(default="", description="考试开放开始时间")
    end_date: str = Field(default="", description="考试截止时间")
    student_start_time: str | None = Field(default=None, description="学生开考时间（None=尚未开考）")
    student_end_time: str | None = Field(default=None, description="学生结束时间（None=尚未结束）")
    submit_time: str | None = Field(default=None, description="提交时间（None=尚未提交）")
    progress_type: int = Field(default=0, description="进度类型：0=未开考，2=已开考未提交")

    model_config = {"populate_by_name": True}

    @property
    def is_submitted(self) -> bool:
        """是否已交卷（state=4 或 submitTime 非空）"""
        return self.state == 4 or self.submit_time is not None

    @property
    def is_started(self) -> bool:
        """是否已开考（state=2 或 progressType=2 或 studentStartTime 非空）

        与 is_in_progress 共用同一组判据——之前两套判据不一致，平台标记
        progressType=2（已开考未提交）时会被 is_started 判成"未开启"。
        """
        return self.state == 2 or self.progress_type == 2 or self.student_start_time is not None

    @property
    def is_in_progress(self) -> bool:
        """已开考且未交卷"""
        return self.is_started and not self.is_submitted

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "ExamInfo":
        """从 API 响应数据构造（驼峰转蛇形）

        Args:
            data: getStudentFinalExam 响应的 rt 数组元素

        Note:
            API 可能返回 achieveCount=null（未答题时）、limitTime=null（无时限）、
            progressType=null；空串表示"无值"，统一按缺失处理。
        """
        limit_time = data.get("limitTime")
        problem_num = data.get("problemNum")
        achieve_count = data.get("achieveCount")
        return cls(
            id=str(data.get("id") or ""),
            state=int(data.get("state") or 0),
            score=_opt_str(data.get("score")),
            achieve_count=int(achieve_count or 0),
            achieve=int(data.get("achieve") or 0),
            fa_student_exam_remain_count=int(data.get("faStudentExamRemainCount") or 0),
            course_id=int(data.get("courseId") or 0),
            course_name=str(data.get("courseName") or ""),
            exam_id=str(data.get("examId") or ""),
            exam_name=str(data.get("examName") or ""),
            problem_num=int(problem_num or 0),
            total_score=_opt_str(data.get("totalScore")),
            limit_time=int(limit_time) if limit_time is not None else None,
            start_time=str(data.get("startTime") or ""),
            end_date=str(data.get("endDate") or ""),
            student_start_time=_opt_str(data.get("studentStartTime")),
            student_end_time=_opt_str(data.get("studentEndTime")),
            submit_time=_opt_str(data.get("submitTime")),
            progress_type=int(data.get("progressType") or 0),
        )


class ExamListResult(BaseModel):
    """考试列表查询结果

    封装 getStudentFinalExam 两次调用（flag=1 未完成 + flag=0 已完成）的结果。
    平台的 flag 过滤并不可靠（两次调用会返回同一批考试），所以真正的归类
    以每条考试自身的 state / submitTime 为准。
    """

    uncompleted: list[ExamInfo] = Field(default=[], description="未交卷考试列表")
    completed: list[ExamInfo] = Field(default=[], description="已交卷考试列表")

    model_config = {"populate_by_name": True}

    @property
    def all(self) -> list[ExamInfo]:
        """所有考试（未交卷 + 已交卷）"""
        return self.uncompleted + self.completed

    @property
    def pending(self) -> list[ExamInfo]:
        """待处理考试：未交卷，且处于未开考(state=1)或已开考未提交(state=2 / progressType=2)

        注意：不能用 studentEndTime 是否为空来判断。平台在开考之后会把考试
        截止时间写进 studentEndTime，已开考的考试反而会被过滤掉，于是明明
        开过考却显示"无待处理考试"（实测 2026-12-19）。
        """
        return [
            e for e in self.uncompleted if e.state in (1, 2) or e.progress_type == 2 or e.student_start_time is not None
        ]
