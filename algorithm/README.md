# 健身训练排程

## 第一阶段验收

当前实现可以脱离网站执行初排和重排。使用 OR-Tools CP-SAT 按部位组合安排训练，保留 44 个动作与 9 个训练部位。示例固定推荐种子 2055，所有日期、课程、训练时长和恢复参数均用于模拟。

**先看 [数学模型](docs/数学模型.md)，再对比 [初排结果](results/selected.json) 和 [重排结果](results/conflict.json)。**

### 这次验证的问题

假设用户选了平板卧推、上斜卧推、夹胸、坐姿高位下拉、三头下压和杠铃深蹲。用户每周最多练 3 天，周一、三、五每天 18:00 至 19:30 有空。现在周一临时开会，并开放周六 15:00 至 16:30 作为备选。能否只移动受影响的训练？

| 日期 | 初排 | 临时会议后 |
|---|---|---|
| 12 月 21 日 周一 | 18:00–19:10 胸＋臂（三头） | 临时会议 |
| 12 月 23 日 周三 | 18:30–19:20 腿 | 保持原安排 |
| 12 月 25 日 周五 | 18:00–18:50 背 | 保持原安排 |
| 12 月 26 日 周六 | 未开放 | 15:00–16:10 胸＋臂（三头） |

六个动作对应四个主练部位，最少需要三场。每周容量为三场，每个部位参考一次。两份样例均生成 30 个候选，达到 OPTIMAL，覆盖、天数和频次缺口均为零。每周预计占用 170 分钟。重排只挪动周一一场，P 为 1，M 为 2。间隔偏差 G 从 6 变为 42，周内连练 C 从 0 变为 1，近期负荷惩罚 B 从 100 变为 260，因为原计划的稳定性优先于负荷分布。等价最优解可能有其他顺序。

动作清单是备忘。三头下压已选，二头未选，因此二头动作仅在计划生成后的 selection.offered 中出现。详见[默认参数](data/defaults.json)和[产品流程](docs/新版训练规划需求与模型建议.md)。

### 本机复跑

在项目根目录 team project 的 PowerShell 中依次运行。现有独立环境已安装依赖。

```powershell
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/selected.json --output algorithm/results/selected.json
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/conflict.json --reference algorithm/results/selected.json --output algorithm/results/conflict.json
.\.venv\Scripts\python.exe -m pytest -q algorithm/tests
```

去掉 `--output` 可只看终端结果。其他电脑可用 Python 3.12 执行 `python -m venv .venv`，再运行 `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`。

### 从代码调用

```python
import json
from pathlib import Path
from algorithm import plan, replan

def read(name):
    return json.loads(Path(name).read_text(encoding="utf-8"))

first = plan(read("algorithm/examples/selected.json"))
updated = replan(read("algorithm/examples/conflict.json"), first)
print(updated["metrics"])
```

| 文件 | 主要用途 |
|---|---|
| [service.py](service.py) | 公开入口 config、plan、replan，检查日程、历史及锁定 |
| [catalog.py](catalog.py) 与 [data](data/) | 动作归类、推荐、搭配和组合时长 |
| [frequency.py](frequency.py) | 计算覆盖已选部位所需的最少场次和频次参考区间 |
| [domain.py](domain.py) | 可行候选、时间冲突和求解后指标计算 |
| [models.py](models.py) 与 [constraints.py](constraints.py) | 决策变量、计数表达式和硬约束 |
| [rhythm.py](rhythm.py) | 训练日间隔、周内连练、跨周规律性及求解后复核 |
| [objectives.py](objectives.py) 与 [solver.py](solver.py) | 目标优先级、分层求解和贪心对照 |
| [progress.py](progress.py) 与 [planning.py](planning.py) | 执行记录、逐周汇总和动作清单 |
| [validate.py](validate.py) 与 [tests](tests/) | 独立核验、穷举对照和回归测试 |

### 当前边界

算法测试包含 9 个部位全部 512 种子集的最少场次对照、固定训练、跨周恢复和日程冲突重排。这些是模拟排程测试，训练时长和恢复参数仍需实际数据校准。

[后端接口](../backend/README.md)复用本目录的公开入口。旧版网站保留在原项目目录。
