<div align="center">

# 知到刷课助手

**智慧树 / 知到（zhihuishu）课程自动化助手 · 桌面 GUI 版**

单文件 Windows 程序，双击即用；视频、作业、考试一站式处理。

[![Python](https://img.shields.io/badge/Python-3.13%20%7C%203.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-GPL--3.0--only-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![CI](https://img.shields.io/badge/CI-passing-4CAF50?logo=githubactions&logoColor=white)](.github/workflows/ci.yml)
[![Changelog](https://img.shields.io/badge/CHANGELOG-2.0.0-ff69b4?logo=git&logoColor=white)](CHANGELOG.md)

> ⚠️ 仅供学习交流使用，请遵守所在学校/平台的课程纪律与相关规定。

</div>

---

## 目录

- [✨ 它能做什么](#features)
- [🖼️ 界面一览](#screenshots)
- [🚀 快速开始](#quick-start)
- [🔑 登录方式](#login)
- [⚙️ 配置项](#config)
- [🗂️ 题库缓存是怎么工作的](#question-bank)
- [🔒 数据与隐私](#privacy)
- [📁 目录结构](#structure)
- [🛠️ 从源码构建](#build)
- [🧪 开发与质量](#dev)
- [📊 与最初模板版本的区别](#diff)
- [⚖️ 许可与致谢](#license)

---

<a name="features"></a>

## 它能做什么

| 能力 | 说明 |
| :--- | :--- |
| 🎬 **视频刷课** | 按倍速播放、累计学习时长上报、弹窗题目自动作答，随机暂停模拟真人节奏 |
| 📝 **作业自动作答** | 调用大模型逐题作答，**每题保存**后按需提交；自动检查对错、错题进缓存、下次优先复用 |
| 📋 **考试自动作答** | 拉取试卷、逐题作答并保存答案，模型答案即时写入题库缓存，下次同题直接命中 |
| 🧠 **题库缓存** | 三级策略：**本地缓存命中 → 外部题库参考 → 大模型作答**；每题都告诉你命中了没有 |
| 🔐 **验证码自动求解** | 易盾滑块 / 点选自动求解（可选，需配置识图模型） |
| 🧭 **风控友好** | 随机暂停、请求节奏控制、失败即跳过，避免触发风控 |
| 🎨 **双主题界面** | 深色 / 浅色一键切换，任务进度区原地更新不刷屏 |
| 🔐 **登录态管理** | 扫码登录、浏览器登录态导入、随时登出；敏感数据集中隔离存放 |

---

<a name="screenshots"></a>

## 界面一览

### 浅色主题

![浅色主题主界面](docs/images/02-main-light.png)

### 深色主题

![深色主题主界面](docs/images/01-main-dark.png)

### 课程列表

课程、作业状态、视频预计时间一目了然。

![课程列表](docs/images/03-course-list.png)

### 任务进度区

每个视频 / 作业一条独立进度条，状态、百分比、预计剩余时间实时刷新；下方运行日志同步输出答案来源。

![任务进度区](docs/images/04-task-area.png)


### 弹窗

右下角活动浮层：按下按钮到任务真正跑起来这段"黑箱期"有交代。标题是全大写状态标签（`RUNNING` / `STOPPING` / `DONE`），下面是中文状态、进度条和实时调用栈。**点标题可折叠 / 展开，按住标题可拖动面板**。

![右下角活动浮层](docs/images/05-popup-overlay.png)

> 界面截图为示例数据。
---

<a name="quick-start"></a>

## 快速开始

### 方式一：直接运行 exe（推荐）

1. 下载或自行打包 `知到刷课助手.exe`（Windows x64，Python 3.13+ 构建）
2. 双击运行 → **登录**（二选一，见下）
3. 点「刷新课程」拉取课程列表
4. 选择课程 → 点「开始刷视频 / 开始做作业 / 开始做考试」

**登录二选一：**

| 方式 | 操作 | 说明 |
| :--- | :--- | :--- |
| 📱 **扫码登录** | 点「扫码登录」→ 弹窗出二维码 → 手机智慧树 App 扫码确认 | 最省心，推荐 |
| 🌐 **浏览器登录态导入** | 在浏览器里登录一次智慧树 → 回到程序点「导入登录态」 | 自动抓取 cookie **并同步该浏览器的设备指纹 fp**（fp 必须与登录态匹配，否则会被判风控） |

> 也可用「登录浏览器」打开一个独立 Edge 窗口手动登录，登录完再「导入登录态」。
> 早期版本支持「账号密码登录」，因服务端风控（按账号绑定 fp 比对）已移除该路径。

> ⚠️ **考试需先手动开考**：平台的考试必须先在智慧树网页端点「开始考试」进入考试状态，程序才能扫到并作答。程序只负责"开考之后"的自动答题，不会替你点开始考试。

### 方式二：从源码运行

```bash
# Python 3.13 ~ 3.14
pip install -e ".[dev]"

# 运行桌面 GUI
python zhs_gui/entry.py

# 或使用命令行
python -m zhs --help
```

---

<a name="login"></a>

## 登录方式

| 方式 | 说明 |
| :--- | :--- |
| 📱 **扫码登录** | 终端 / GUI 显示二维码，手机智慧树 App 扫码确认，最省心 |
| 🌐 **浏览器登录态导入** | 在浏览器里登录一次，点「导入登录态」：自动抓取 cookie 并**同步该浏览器设备指纹 fp**（与登录态匹配） |
| 🚪 **登出** | 清除本地 cookie 与内存会话 |

> 早期版本支持「账号密码登录」，因服务端风控（按账号绑定 fp 比对）已移除该路径，保留扫码与浏览器导入两种。

---

<a name="config"></a>

## 配置项

配置文件位于 `<程序根>/data/private/config.toml`，首次运行自动生成。

| 分组 | 键 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| **通用** | `倍速` | `1.5` | 视频播放倍速 |
| | `时长上限(分钟)` | `0` | 单次刷课的总时长上限，`0` 表示不限 |
| | `随机暂停(秒)` | `5` | 随机暂停时长，`0` 关闭 |
| | `验证码重试间隔(秒)` | `60` | 易盾按频率限流，重试间隔建议 ≥ 60 |
| **作业** | `考试答题后提交` | 开 | 答完自动提交，否则只保存答案 |
| | `允许重做未达标作业` | 开 | 得分率低于阈值时自动重做 |
| | `验证码失败时跳过该任务继续` | 开 | 跳过而不是整门课中止 |
| **AI** | `enabled` / `api_key` / `base_url` / `model` | — | 任意 OpenAI 兼容接口 |
| **题库** | `enabled` / `token` | 关 | [enncy.cn](https://tk.enncy.cn) 个人中心获取 token；启用后作为大模型的**参考来源** |
| **验证码** | `enabled` / `api_key` / `model` | 关 | 识图模型，用于滑块 / 点选求解 |

---

<a name="question-bank"></a>

## 题库缓存是怎么工作的

每道题的作答都走**三级策略**，日志会明确告诉你走到哪一级：

```text
题库缓存: 命中,   来源: 缓存正确, 答案: B     ← 本地缓存里已有这道题的正确答案
题库缓存: 未命中, 来源: LLM,     答案: C     ← 本地没有，交给大模型
    已录入题库缓存（下次同题直接命中）          ← 模型答完立刻写回缓存
```

| 层级 | 命中条件 | 说明 |
| :--- | :--- | :--- |
| 1️⃣ 本地题库缓存 | 该场考试的该题已有答案记录 | 提交后核对对错写入；考试中模型答案也会写入 |
| 2️⃣ 外部题库参考 | `question_bank.enabled = true` 且查询命中 | 作为提示注入大模型（不直接决定答案） |
| 3️⃣ 大模型作答 | 以上都没有 | OpenAI 兼容接口逐题作答 |

**缓存按课程存放**：

```text
data/cache/
├── 数控机床加工工艺与编程/
│   ├── course.json          # course_id ↔ 目录 映射
│   └── questions_bank.db    # 该课程的题目 / 答案 / 对错记录
└── 液压与气动技术/
    ├── course.json
    └── questions_bank.db
```

> 缓存键为 `(course_id, exam_id, 题目键)`：同一场考试重做时才会命中，其它考试不串味。

---

<a name="privacy"></a>

## 数据与隐私

**所有运行时数据都在 `data/` 下，与程序文件完全隔离**（仓库里不含任何运行数据）：

```text
data/
├── private/     ← 敏感数据：config.toml（API Key / fp）、cookies.json、二维码、浏览器 profile
├── logs/        ← 运行日志（token / password / Bearer 等字段自动脱敏）
└── cache/       ← 题库缓存（按课程分目录）
```

- `data/` 已加入 `.gitignore`，**不会被提交进仓库**
- 日志中的 `token=`、`password=`、`apiKey=`、`Bearer` 等字段自动替换为 `***`

---

<a name="structure"></a>

## 目录结构

```text
.
├── zhs_gui/                 # 桌面 GUI（Tkinter）
│   ├── common.py            #   启动准备 + 共享常量
│   ├── utils.py             #   文本 / 像素工具
│   ├── widgets.py           #   任务行、日志泵、活动浮层
│   ├── theme.py             #   深色 / 浅色主题
│   ├── app.py               #   主窗口
│   └── entry.py             #   程序入口
├── src/zhs/                 # 核心库
│   ├── api/                 #   接口层（加密、SSO、考试）
│   ├── ai/                  #   大模型答题
│   ├── cache/               #   题库缓存（按课程分库）
│   ├── captcha/             #   易盾验证码
│   ├── cli/                 #   命令行入口
│   ├── question_bank/       #   外部题库客户端
│   └── zhidao/              #   知到业务（视频 / 作业 / 考试）
├── tests/                   # 1400 个测试
├── docs/images/             # README 配图
├── data/                    # 运行时数据（不入库）
└── pyproject.toml
```

---

<a name="build"></a>

## 从源码构建

```bash
pip install -e ".[dev]"

# 打包单文件 exe（Windows）
python -m PyInstaller --noconfirm --onefile --windowed \
  --name "知到刷课助手" \
  --paths . --paths src \
  --hidden-import zhs --collect-submodules zhs \
  --hidden-import websocket --hidden-import cv2 --hidden-import numpy \
  --collect-all cv2 \
  zhs_gui/entry.py
```

产物：`dist/知到刷课助手.exe`

---

<a name="dev"></a>

## 开发与质量

```bash
pytest tests -q          # 1400 passed
ruff check src tests zhs_gui
ruff format --check src tests zhs_gui
mypy src/ tests/ zhs_gui/
```

CI（[`.github/workflows/ci.yml`](.github/workflows/ci.yml)）在 Python 3.13 / 3.14 上跑 lint、格式、严格类型检查与双版本测试矩阵，并验证「从 PyPI 全新解析安装 + CLI 冒烟」的用户路径。

---

<a name="diff"></a>

## 与最初模板版本的区别

最初的程序模板是一个纯命令行脚本（`zhs play` / `zhs homework` / `zhs exam`），本项目把它做成了可双击运行的桌面程序，并补上了模板里没有的一整套东西：

| 维度 | 最初的程序模板 | 现在 |
| :--- | :--- | :--- |
| 形态 | 命令行脚本，靠参数驱动 | Windows 桌面 GUI（Tkinter），单文件 exe 双击即用 |
| 界面 | 无 | 课程列表 + 任务进度区 + 运行日志 + 深色 / 浅色双主题，右下角活动浮层显示进度与调用栈 |
| 运行时数据 | 与脚本混在同一目录（`.zhs/`） | 全部隔离到 `data/`（`private` / `logs` / `cache`），与程序文件互不污染 |
| 题库缓存 | 单个库混存所有课程 | 按课程名分目录，一个课程一个 SQLite 库 |
| 答题来源 | 只显示最终答案 | 本地缓存 → 外部题库 → 大模型，逐题标明命中与否 |
| 考试 | 会漏掉已开考的考试 | 修复判据；模型答案即时写回缓存，下次同题直接命中 |
| 作业 | 答完即交 | 每题先保存再按需提交，对错写回缓存 |
| 登录 | 账号密码登录 | 扫码 / 浏览器登录态导入（cookie 与 fp 一起同步） |
| 验证码 | 需手动过易盾 | 可选接入识图模型自动求解，失败可跳过 |
| 工程质量 | 无自动化校验 | ruff + mypy strict 全绿，1400+ 测试，CI 覆盖 3.13 / 3.14 |

---

<a name="license"></a>

## 许可与致谢

本项目基于 **[pjm314159/zhs](https://github.com/pjm314159/zhs)**（原作者 pjm314159）开发，遵循 **GPL-3.0-only**。

- 上游仓库：<https://github.com/pjm314159/zhs>
- 原作者：pjm314159
- 本仓库为桌面 GUI 改版，详见 [NOTICE.md](NOTICE.md) 与 [CHANGELOG.md](CHANGELOG.md)

> GPL-3.0 传染性许可：衍生作品同样以 GPL-3.0-only 发布。
