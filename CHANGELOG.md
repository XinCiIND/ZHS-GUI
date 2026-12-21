# Changelog

All notable changes to this project will be documented in this file.

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [2.0.0] - 2026-12-21

> **重大版本**：桌面 GUI「知到刷课助手」并入本仓库；运行时数据与程序彻底隔离；考试/作业的题库缓存真正跑通。

### 从最初的程序模板到现在的区别

最初的模板是一个纯命令行脚本（`zhs play` / `zhs homework` / `zhs exam`，只面向终端），本版本把它做成了可双击运行的桌面程序，并补上了模板里没有的一整套东西：

| 维度 | 最初的程序模板 | 现在 |
| :--- | :--- | :--- |
| 形态 | 命令行脚本，靠参数驱动 | Windows 桌面 GUI（Tkinter），单文件 exe 双击即用，参数在界面里填 |
| 界面 | 无 | 课程列表 + 任务进度区 + 运行日志 + 深色 / 浅色双主题，右下角活动浮层实时显示进度与调用栈 |
| 运行时数据 | 与脚本混在同一目录（`.zhs/`） | 全部隔离到 `data/`（`private` 敏感数据 / `logs` 日志 / `cache` 题库），与程序文件互不污染 |
| 题库缓存 | 单个库混存所有课程 | 按课程名分目录，一个课程一个 SQLite 库，`course.json` 记录 course_id 与目录的映射 |
| 答题来源 | 只显示最终答案 | 三级策略逐题可见：先查本地缓存，再查外部题库，最后才调大模型；每题都标明命中与否 |
| 考试 | 会漏掉已开考的考试（扫不到就报「无待处理考试」） | 修复判据后能正确扫到；模型答案即时写回题库缓存，下次同题直接命中 |
| 作业 | 答完即交 | 每题先保存再按需提交，核对对错后写入缓存，错题下次优先复用 |
| 登录 | 账号密码登录 | 扫码登录 / 浏览器登录态导入（cookie 与设备指纹 fp 一起同步），移除已被风控的密码登录 |
| 验证码 | 需要手动过易盾 | 可选接入识图模型自动求解（滑块优先、点选兜底），失败可跳过继续 |
| 工程质量 | 无自动化校验 | ruff + ruff format + mypy strict 全绿，1400+ 测试，CI 覆盖 Python 3.13 / 3.14 |

### 新增

- **gui**: 新增桌面 GUI `zhs_gui` 包（Tkinter，Windows 单文件 exe，双击即用）
  - 课程列表、任务进度区（每个视频/作业独立进度条）、运行日志面板
  - 深色 / 浅色主题一键切换
  - 扫码登录、浏览器登录态导入、登出、当前账号查看
  - 视频 / 作业 / 考试三类任务的启动、停止与参数配置（倍速、时限、随机暂停、验证码重试）
- **data**: 运行时数据与程序隔离，统一落在 `<程序根>/data/`
  - `data/private/`：`config.toml`（含 API Key、fp）、`cookies.json`、二维码、浏览器 profile
  - `data/logs/`：按天滚转的运行日志（敏感字段自动脱敏）
  - `data/cache/`：题库缓存，**按课程名分目录**，每门课一个 SQLite 库
- **cache**: 题库缓存按课程拆库，`course.json` 记录 course_id ↔ 目录映射，支持按 course_id 反查
- **exam**: 考试中由模型作答的答案**即时写入题库缓存**，并在日志标注「已录入题库缓存」
- **homework**: 提交后核对对错写入缓存，日志标注「已录入题库缓存: N 题」
- **logging**: 每题先显示「题库缓存: 命中/未命中」，再显示答案来源（缓存正确 / 缓存排除 / LLM）
- **docs**: 仓库 README 重写（界面截图、功能表、配置表、目录结构、隐私说明）

### 修复

- **exam**: 修复「明明开启了考试，却提示无待处理考试」
  - `limitTime=null` 让 pydantic 拒绝整条考试并被静默丢弃（一次扫描 12 条只剩 1 条）
  - `pending` 过滤误用 `studentEndTime`——平台开考后会写入该字段，导致**已开考的考试被剔除**
  - `is_started` 漏判 `progressType=2`，与 `is_in_progress` 判据统一
  - 平台 `flag=1/0` 过滤不可靠（两次调用返回同一批）→ 改为按考试自身 state/submitTime 归类并按 id 去重
- **worker**: 修复保存答案的闭包晚绑定——`_with_captcha` 重试时可能用到错误的候选 stuExamId
- **gui**: 浏览器登录态导入 / 登出清理 / Edge profile 改用 `data/private/` 路径（此前写到 `data/`，程序读不到，导致「导入成功但登录态已过期」）
- **lint**: 修复 ruff 12 项错误与 9 个文件格式不合规
- **types**: mypy strict 全量通过（181 个源文件）
- **test**: 测试期间拦截线上题库域名，不再消耗用户的线上查询额度

### 变更

- **layout**: `zhs_gui.py`（5721 行单文件）拆分为 `zhs_gui/` 包：`common` / `utils` / `widgets` / `theme` / `app` / `entry`
- **paths**: 运行时数据目录 `.zhs/` → `data/`（旧数据自动迁移，敏感数据集中在 `data/private/`）
- **project**: 本地工作版本与仓库上传版本统一——**使用版本 == 上传版本 == 程序本体**

### 依赖

- Python >= 3.13, < 3.15
## [0.2.0] - 2026-11-25

### Features

- **captcha**: 添加易盾加密原语 codec
- **captcha**: 实现易盾协议层 getconf/get/check
- **captcha**: 添加验证码数据模型
- **captcha**: 添加 fp 格式校验
- **captcha**: 实现滑块缺口识别与 data 编码
- **captcha**: 添加点选识图客户端
- **captcha**: 实现点选 data 编码与坐标换算
- **captcha**: 添加 captcha 配置项与可选依赖
- **captcha**: 实现求解编排 CaptchaService
- **captcha**: 异常携带请求上下文
- **captcha**: 视频遇到 -12 时自动过码并重试
- **captcha**: 启动时校验 fp 与识图配置
- **config**: 增加账户密码登录配置段与登录密钥
- **login**: 新增账户密码登录 API 封装
- **login**: 支持账户密码登录并抽取共用换票逻辑
- **cli**: Login 支持 --method password 与 -u/-p
- **login**: Cookie 失效时支持按配置自动登录

### Bug Fixes

- **captcha**: 移除网关不支持的 json_schema 输出约束
- **config**: 支持 fp 直接粘贴并自动处理反斜杠
- **zhidao**: 验证码 ev 改为 5 个 ID 重编码
- **homework**: 识别 code=-12 验证码并按课程级中止
- **login**: 登录页滑块按 452px 宽度提交验证码

### Documentation

- **api**: 补充易盾验证码与 validateSlideToken 接口
- **api**: 修正验证码 ev 与 referer 说明
- **api**: 补充知到作业验证码接口与 -12 响应说明
- **api**: 补充扫码迁移与账户密码登录接口
- 补充账号密码登录与自动登录说明
- **api**: 补充易盾滑块宽度 452 的说明
- **spec**: 补充验证码求解功能规格
- **design**: 补充 captcha 模块设计
- **tutorial**: 补充验证码 fp 采集教程并更新 Q11
- **readme**: 补充验证码自动求解与考试高分说明

### Refactor

- **login**: 扫码登录接口迁移至 user.zhihuishu.com/zhsuser

### Testing

- **captcha**: 添加验证码模块单测
- **cli**: 锁定密码登录凭据来源规则

### Miscellaneous

- **deps**: 同步 captcha 可选依赖
- **captcha**: 输出验证码上下文的诊断日志
- **privacy**: 匿名化测试与文档中的真实个人标识

## [0.1.6] - 2026-11-22

### Features

- **cli**: -l 改为按视频时长计，配额用完即停课 (**BREAKING**)

### Bug Fixes

- **ci**: Setup-uv 等 action 改用具体版本号
- **video**: 修复经典课程心跳累计与暂停回滚
- **video**: 心跳按累计学习时长推进并支持位置回绕

### Documentation

- **api**: 引入 OpenAPI 文档构建工具与首批接口描述
- **api**: 版本跟随 pyproject，示例数据脱敏
- **api**: 补充 30 个接口描述并统一示例占位符
- **api**: 补全知到视频弹窗与断点接口字段
- **api**: 补充登录、AI 课程与 Hike 接口
- **api**: 重写 README 为标准项目文档
- **pr**: 提示新增接口需同步 docs/api
- **api**: 补充两种视频心跳的 sdsew 字段布局
- **api**: 同步两种视频心跳的 sdsew 字段顺序

### Miscellaneous

- **api**: 用 GitHub Actions 自动构建 API 文档
- **api**: 加 Redocly lint 与 OpenAPI 3.1 兼容修复
- **api**: 升级 action 到支持 Node 24 的版本
- **api**: 部署 API 文档到 GitHub Pages

## [0.1.5] - 2026-11-04

### Features

- **ai**: KnowledgePoint 解析 freeExam 免考标记
- **homework**: 可配置是否跳过免考知识点
- **ai**: 流式总超时与空闲超时可配置并校验大小关系

### Bug Fixes

- **ai**: 归一化非文件类资源的 resourcesFileId 空值
- **ai**: FreeExam 空值归一为 0
- **session**: 探活前用 CAS 换票建立 onlineservice 会话

### Documentation

- **design**: 修复 Prompt 模板 Mermaid 图节点标签反引号渲染错误
- 补充免考跳过与作业配置项说明
- 更新 Cookie 恢复与登录态校验说明
- 同步 CAS 换票的会话校验流程
- 同步超时配置与登录态判定说明
- 新增 GIT.md 并清理过时与失效的文档描述
- 重组 design 章节并移除 linter 中的 Git 规范正文
- 将 GIT.md 移入 docs 并修正引用路径

### Refactor

- **cache**: 移除已弃用的 BaseQuestionCache JSON 缓存基类
- **ai**: 统一知识点遍历并修复直接模式主题缺失
- **cli**: 拆分 Cookie 恢复与会话校验

### Testing

- **cli**: 覆盖会话校验三态与本地 Cookie 恢复

### Miscellaneous

- 修正发布工作流注释中的 Git 规范引用

## [0.1.4.3] - 2026-10-14

### Bug Fixes

- **zhidao**: 原样发送弹窗题 questionIds，修复 lessonPopupExam 返回 -1
- **ci**: Pin Python version range so lxml stops building from source
- **zhidao**: 修复进度条 answering 不可达，补弹窗题调试日志
- **zhidao**: 停机原因写入日志文件，不再只打 stdout
- 补齐 Hike/CLI 的停机与失败日志

### Documentation

- Add GitHub project links to package metadata and a star request to READMEs
- Add package project links, README star request, and tidy pyproject comments
- Add project links and star request
- **zhidao**: 同步弹窗题 questionIds 的真实类型
- 记录 -12 停机日志可观测性与真机实测，教程补验证码恢复路径（Q11）

### Styling

- 删掉复述代码的注释

### Miscellaneous

- 新增 tests-gate 聚合门禁，固定 Tests & Coverage 检查名以匹配分支规则集

### Reverted

- Remove project urls and README star request

## [0.1.4.2] - 2026-09-23

### Features

- **cli**: Add zhs --version / -v backed by package metadata
- **cli**: Add zhs --version / -v and sync dev after release

### Testing

- **cli**: Strip ANSI codes when asserting --version appears in help
- **cli**: Make --version help assertion robust to ANSI colors

### Miscellaneous

- **release**: Fast-forward dev after publish and keep uv.lock version in sync

## [0.1.4.1] - 2026-09-23

### Bug Fixes

- **release**: Keep single blank line when inserting changelog section
- **release**: Accept 3- or 4-segment versions when preparing a release

### Documentation

- Highlight pip install zhs as the quickest start and document new release flow

### Miscellaneous

- **release**: Generate changelog before tagging via prepare-release workflow

## [0.1.4] - 2026-09-22

### Features

- **question_bank**: External question bank integration as LLM hint source
- **cli**: Accept only courseId for -c and resolve zhidao ids in one lookup (**BREAKING**)
- **video**: Precheck heartbeat before playback to surface captcha and time limit
- **config**: Rename use_zhidao_ai to use_builtin_ai and surface the effective AI provider (**BREAKING**)

### Bug Fixes

- Fix the zhidao progress bar and print chapter problems
- Try to add some anti-detection to prevent detection
- **config**: Remove duplicate QuestionBankConfig introduced by merge
- **homework**: Label degraded random answers and limit LLM retries to retryable status codes
- **llm**: Stop reader and close stream after early termination

### Documentation

- Add pull request and issue templates
- Update -c/--url parameter semantics

### Refactor

- SQLite 缓存重构 + CLI 命令式接口 + BeautifulSoup HTML 清洗

### Testing

- **cli**: Cover courseId-only -c and single-lookup resolution

### Miscellaneous

- **release**: Publish only latest changelog to release notes
- Bump version to 0.1.4
- **release**: Publish to PyPI first and write changelog back to dev
- **release**: Publish to PyPI before changelog sync

### Release

- V0.1.4（-c 参数语义、开播验证码预检、AI 答题失败可见性、LLM 流关闭）

## [0.1.3] - 2026-09-16

### Features

- **video**: Randomize playback speed and report interval to evade risk control

### Bug Fixes

- **video**: Repair corrupted import line in video.py

### Miscellaneous

- Bump version to 0.1.3

## [0.1.2.2] - 2026-09-02

### Bug Fixes

- Resolve mypy type errors in test files
- Correct mock URL in test and add empty course check in try_restore_cookies
- Avoid infinite redo loop by consuming attempt quota in homework worker

### Documentation

- Translate README to English and add Chinese version

### Miscellaneous

- Bump version to 0.1.2.2

## [0.1.2.1] - 2026-06-24

### Features

- Initial project setup
- **homework**: Add zhidao homework feature
- **homework**: AI homework sync refactor, python-pptx, fix all tests
- **homework**: Add AI course exam function
- **homework**: AI play/homework decouple + schedule/threshold progress control
- **release**: Add git-cliff changelog automation, bump version to 0.1.1

### Bug Fixes

- **homework**: Update config and fix print format
- Resolve ruff lint errors in test file
- Update tests for new nested config structure
- **video**: Squash merge refactor/performance - video progress regression fix + P0 cleanup
- **deps**: Fix develop dependency
- **ci**: CI compatibility - mypy cross-platform, uv.lock dev deps, dependency-groups
- Ppt workflow fix
- 统一缓存key格式、滑块验证立即停止、AI play资源进度条
- Hike API 测试字段名修正 (status → code)
- Fix the version
- Fix the version
- Fix the version

### Documentation

- Update README with pip install and custom AI recommendation

### Refactor

- **cli**: Merge from refactor/cli branch
- Restructure project layout

### Styling

- Format homework_service.py
- Format homework_service.py

### Testing

- Add more tests

### Miscellaneous

- Update .gitignore

## [0.1.2] - 2026-06-24

### Bug Fixes

- 统一缓存key格式、滑块验证立即停止、AI play资源进度条

### Documentation

- Update README with pip install and custom AI recommendation

### Styling

- Format homework_service.py

### Miscellaneous

- Bump version to 0.1.2
- Bump version to 0.1.2

## [0.1.1] - 2026-06-23

### Features

- Initial project setup
- **release**: Add git-cliff changelog automation, bump version to 0.1.1

<!-- generated by git-cliff -->
