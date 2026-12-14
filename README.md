# 知到刷课助手（桌面版）

基于开源项目 zhs (https://github.com/pjm314159/zhs, GPL-3.0) 核心库封装的 Windows 桌面图形界面，
用 PyInstaller 打包成单个 exe，双击即用，不需要命令行、不需要 Python 环境。

> 仅供学习交流使用，请遵守所在学校/平台的课程纪律与相关规定。

## 一、它能做什么

- 视频刷课：按倍速播放、累计学习时长上报、弹窗题目自动作答，随机暂停模拟真人行为
- 作业自动作答：调用大模型作答，逐题保存并提交，自动检查对错、错题进缓存、下次优先复用
- 考试自动作答：同上（可手动选择是否自动提交）
- 验证码自动过：易盾点选/滑块自动求解并上报 validateSlideToken，失败只影响当前任务
- 课程剩余时间预估：按当前倍速本地推算整门课还要多久，每秒递减
- 登录态导入：用真实浏览器登录一次，导入 cookie 与设备指纹，程序即等于那个浏览器

## 二、界面

- 顶栏：刷新课程 / 停止任务 / 扫码登录 / 自动过码 / 登录浏览器 / 导入登录态 / 登出 / 当前账号 / 浅色
- 课程列表：五列（课程名称 / courseId / recruitId / 作业状态 / 视频预计时间），
  列宽可直接拖拽分隔线调整；课程名过长自动滚动显示；
  视频预计时间是本地推算的预计值，刷课中每秒递减，停止后冻结。
- 任务进度：一行一个视频或作业。视频行显示剩余内容时间（随倍速递减），
  作业与考试行显示 --（答题耗时不可预测，不做预估）。
  标题区与进度条之间有可拖拽分隔条，可自行调整名称显示长度。
- 右下角活动提示：按下按钮到任务真正跑起来之间是黑箱期，这里显示当前动作与
  实时调用栈（能看到程序卡在哪一行）；可量化时显示进度条；完成后 2 秒自动关闭，
  也可点右上角关闭按钮手动关。

## 三、运行与打包

### 从源码运行（开发）

    git clone <this-repo>
    cd zhs-gui
    python -m venv .venv
    # Windows 下执行 .venv\Scripts\activate
    pip install -e .
    python zhs_gui.py

### 打包成单个 exe

    pip install pyinstaller
    pyinstaller --noconfirm --onefile --windowed --name 知到刷课助手 --paths src
      --hidden-import zhs --collect-submodules zhs --hidden-import websocket
      --hidden-import cv2 --hidden-import numpy --collect-all cv2
      --exclude-module pytest --exclude-module respx --exclude-module freezegun zhs_gui.py

产物在 dist 目录下的 知到刷课助手.exe（约 94 MB，含 OpenCV 与模型依赖）。

## 四、配置

首次运行会在程序目录生成 .zhs/config.toml（参考 config.toml.example）。
该文件含你的登录 Cookie、API Key 与设备指纹，属于隐私数据，请勿提交到 Git
（.gitignore 已默认忽略 .zhs/）。

常用配置项：

- ai 段：api_key / base_url / model，作业与考试作答用的大模型（OpenAI 兼容接口）
- captcha 段：enabled 开关与 fp 设备指纹（浏览器 cookie gdxidpyhxdE）
- video 段：zhidao_speed 视频倍速
- homework 段：threshold 作业达标分数

## 五、登录方式（重要）

推荐：扫码登录 / 导入浏览器登录态。

之所以不提供账号密码登录，是因为智慧树登录页的易盾 token 里内嵌了设备指纹 fp
（token 形如 zoneId_aes(raw + :: + fp)_v_i_1 ），服务端会拿它与账号绑定的 fp 比对。
程序用的 fp 与浏览器里的 fp 不同，即使滑块解对了也会被服务端判 token 无效。

导入浏览器登录态会把浏览器的 cookie 与 fp 一起导入，程序等于变成那个浏览器，
指纹一致，登录态自然可用。操作步骤：

1. 点「登录浏览器」，在弹出的 Edge 里手动登录智慧树（验证码自己过）；
2. 点「导入登录态」，程序读取该浏览器的 cookie 与 fp 并保存；
3. 之后点「扫码登录」或直接刷新课程列表即可。

## 六、验证码自动过

- 覆盖易盾点选（视频页与作业页）与滑块（登录页）两类；
- 纯 HTTP 实现（OpenCV 缺口检测 + 视觉模型），不需要 Playwright 或 Selenium；
- 求解成功会向服务端上报 validateSlideToken 换取 pass 后重试当前请求；
- 易盾算法会升级，不保证长期可用，失效时降级为停下并提示手动处理。

## 七、目录结构

    zhs_gui.py        桌面界面（单文件，Tkinter）
    src/zhs/          核心库（来自上游 zhs，含本项目新增的 ETA 与完成信号等改动）
    tests/            1384 项测试
    scripts/          上游开发期调试脚本
    docs/             接口 OpenAPI 规范、教程、设计文档
    docs/upstream/    上游 zhs 的 README
    pyproject.toml
    LICENSE           GPL-3.0

## 八、隐私与开源说明

本仓库不包含任何运行期数据：

- 不含 .zhs/（登录 Cookie、本地 config、API Key、设备指纹、日志、题库缓存）
- 不含 dist 与 build 目录及 *.spec（打包产物）
- 不含 __pycache__、.venv、个人调试脚本与开发笔记

请自行在本地生成 .zhs/config.toml 并填写自己的 API Key。

## 九、测试

    pytest tests -q        # 1384 passed

## 十、许可与致谢

- **改版前的原仓库**：https://github.com/pjm314159/zhs （作者：pjm314159，许可 GPL-3.0-only）
- 本项目沿用上游 zhs 的许可：GPL-3.0-only；
- 界面与交互为本项目新增，同样以 GPL-3.0 发布；
- 感谢上游作者对知到接口与加密流程的逆向整理。

## 十一、已知限制

- 仅 Windows（用到 DWM 深色标题栏、Edge CDP 等 Windows 专有能力）；
- 考试受平台锁卷与位置验证限制，可能需要手动处理；
- 视频预计时间是本地推算的预计值，与实际会有偏差（倍速、暂停、弹窗、网络都会影响）；
- 作业与考试的大模型作答质量取决于所配置的模型。
