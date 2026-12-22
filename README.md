# 练序 · Workout Assistant

练序根据日程、可用时间和个人动作库生成连续两周的健身计划。排程时会避开课程和事务，检查肌群恢复间隔，并尽量让每周训练日保持规律。遇到临时冲突，可以锁定想保留的场次，再重新规划。

[数学模型](algorithm/docs/数学模型.md) · [28 题校准结论](algorithm/docs/两阶段排程权重校准_28题结论.md) · [11 组对照实验](algorithm/docs/新旧排程算法对照实验.md)

## 快速开始

以下命令适用于 Windows PowerShell。请先安装 Git、Python 3.12 和 Node.js 24（含 npm）。项目在本机运行，无需数据库或 API 密钥。

### 1. 首次安装

~~~powershell
git clone https://github.com/DDb0tt/workout-assistant.git
Set-Location workout-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
~~~

已有项目副本时，从仓库根目录执行最后三行即可。后端依赖已包含排程算法所需的包。前端会读取 `algorithm/data` 中的动作和默认参数，请保留完整仓库。

### 2. 启动后端

在仓库根目录执行以下命令，保持终端运行。

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
~~~

[健康检查](http://127.0.0.1:8000/api/health)应返回 `{"status":"ok"}`。[接口文档](http://127.0.0.1:8000/docs)提供初排和重排示例。

### 3. 启动前端

在仓库根目录打开第二个终端。

~~~powershell
npm.cmd --prefix frontend run dev
~~~

打开[练序日程表](http://127.0.0.1:5173/)。日程、动作库和计划保存在当前浏览器中，`127.0.0.1` 和 `localhost` 的记录相互独立。

下次使用只需重复第 2、3 步。停止服务时，在两个终端分别按 Ctrl+C。

## 试排一份计划

1. 切到下一个完整周，点击「制定计划」，保留示例日程。
2. 在「可用时间」中为周一、周五、周六、周日各添加一个 110 分钟的时段（含往返 20 分钟），选择每周重复。
3. 跳过固定训练，选择平板卧推、坐姿高位下拉和杠铃深蹲。
4. 保留每周最多 3 天、每次最多 90 分钟，点击「生成两周计划」。点击「下周计划」查看另一周。

网站使用[两阶段排程](algorithm/README.md)，先保障训练覆盖，再综合考虑逾期、搭配、时段偏好和训练间隔。升级后已保存的计划不会自动改变。点击「重新规划」可保留锁定场次并按新算法调整其他场次。修改动作库后，使用「制定计划」重新生成，替换未来安排并清除对应的临时锁定。

## 在终端复现

在仓库根目录执行，使用本地示例数据，不会更改网页中的计划。

~~~powershell
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/two_week_calibration.json
.\.venv\Scripts\python.exe -m algorithm.compare
~~~

第一条命令展示两周训练。第二条命令比较 11 个场景中两种算法的差异，并列出部分方案的分项成本。命令行、Python 函数和网站默认使用同一套两阶段模型。网站默认生成两周，直接调用接口时可指定 1 至 8 周。

## 项目结构

| 模块 | 技术与说明 |
|---|---|
| [排程算法](algorithm/README.md) | Python、OR-Tools CP-SAT、[数学模型](algorithm/docs/数学模型.md)、[初排](algorithm/results/selected.json)与[重排](algorithm/results/conflict.json)示例 |
| [后端接口](backend/README.md) | FastAPI、Pydantic、Uvicorn，含临时会议重排示例 |
| [前端界面](frontend/README.md) | React、TypeScript、Vite、Tailwind CSS，含日程编辑和训练记录说明 |

## 开发与测试

开发依赖包含运行依赖和测试工具。在仓库根目录执行以下命令，无需启动前后端服务。

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
~~~
