# 健身训练排程

当前完成算法、本地后端和日程编辑。算法和后端使用 Python 3.12，共用根目录的 .venv。

| 目录 | 内容 |
|---|---|
| [algorithm](algorithm/README.md) | 数学模型、求解器、动作数据、输入示例、结果和算法测试 |
| [backend](backend/README.md) | FastAPI 服务、Pydantic 数据模型和接口测试 |
| [frontend](frontend/README.md) | 日程编辑、动作库、制定计划和重排，按周本地保存 |

## 日程编辑

在项目根目录执行 `npm.cmd --prefix frontend run dev`，打开 [本机日程表](http://127.0.0.1:5173/)。首次安装依赖时先执行 `npm.cmd --prefix frontend ci`。浏览与编辑可独立运行，实际生成和重排需同时启动下方 FastAPI 服务。

## 后端启动

在 team project 根目录的 PowerShell 中运行。已有虚拟环境时直接执行下面的命令。

~~~powershell
.\.venv\Scripts\python.exe -B -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
~~~

打开 [接口文档](http://127.0.0.1:8000/docs)，展开 POST /api/plan，点击 Try it out，再点 Execute。接着用 POST /api/replan 的内置示例查看周一临时开会后的调整。前台运行时按 Ctrl+C 停止。

## 环境与测试

换电脑时先用 Python 3.12 创建环境并安装开发依赖。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
~~~

运行算法和后端测试。

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
~~~

只运行一部分时在命令末尾加 algorithm/tests 或 backend/tests。仅部署后端可安装 backend/requirements.txt。
