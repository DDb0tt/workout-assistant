# 健身训练排程

## 排程算法

当前实现可以脱离网站执行初排和重排。使用 OR-Tools CP-SAT 按部位组合安排训练，内置 44 个动作和 8 个部位，支持自定义动作。示例固定推荐种子 2055，所有日期、课程、训练时长和恢复参数均用于模拟。

[数学模型](docs/数学模型.md)给出变量、硬约束及两阶段目标。参阅[权重校准](docs/两阶段排程权重校准_28题结论.md)和[新旧算法对照](docs/新旧排程算法对照实验.md)。

## 两阶段排程

在项目根目录运行以下命令，可查看[两周复现样例](examples/two_week_calibration.json)。样例从 2026 年 12 月 22 日开始规划，以周一、五、六、日为可用日期，选择胸、背、肩、二头、三头，使用默认训练设置。仅录入可用时间，未包含课表、个人历史、固定或锁定训练。

~~~powershell
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/two_week_calibration.json
~~~

命令行、网站和 Python 的 `plan`、`replan` 默认都使用 `weighted`。需要比较时，命令行加 `--strategy legacy`，或对 Python 函数传入 `strategy="legacy"`。命令行显示正式训练时间，完整 JSON 中的 `occupied_start` 和 `end` 分别为出发和返回时刻。

### 如何读结果

保留原有硬约束。CP-SAT 在两阶段共用 10 秒搜索时间。第一阶段求得最小覆盖缺口后，只固定该数值，第二阶段可以重新选择所有可调场次。若第一阶段超时且正缺口尚未证明最优，就返回已找到的可行计划。查看 `layers` 可区分各阶段状态，其中的目标值经过整数缩放。日常比较用 `scoring`，各项成本越低越好。

- `scoring.coverage` 为第一阶段目标。每个未结束周按目标次数计算加权缺口。若某部位本周有候选却一次也没练，再加该部位权重乘以相对逾期量，附加系数上限为 2。相对逾期量取本周该部位最后一个候选日距上次训练的天数除以理想间隔，再减 1，最低为 0。无已知上次训练时不加。全部覆盖时成本恒为 0。
- 例如理想间隔为 7 天，臀腿上次在 16 天前，胸和三头均在 7 天前。若最后只能选一场，漏掉臀腿的成本约为 2.286，漏掉胸和三头共 2。最后候选日仅反映已知可行机会，未预测规划期后的空档。
- `scoring.quality` 等于 `scoring.components` 各项之和。采用[28 题校准表](docs/两阶段排程权重校准_28题结论.md)的系数。训练间隔 G 按周天数上限的平方归一化，近期负荷 B 按 10 分钟计。旧版 E、F 只供对照。单练肩、腹、二头或三头每场成本 2，当天有同部位组合候选时再加 3。固定和锁定场次免计单练成本。组合候选反映局部机会，不保证整套计划可以直接替换。
- 逾期 H 每晚计算各部位相对逾期量的平方，训练当日归零，跨周连续。历史未知时从当前日期前一天以 0 初始化，部位列在 `scoring.unknown_history`。理想频次最高按每天一次，极端历史的相对逾期量按 365 封顶。每个部位每天保留四位小数后累加。
- 周日到下周一的连练也计入 C。胸配三头、背配二头每周首次奖励 3，第二次奖励 1，普通搭配只在首次奖励 1。综合成本相同时，先选同日额外出行更少的方案，再优先在紧接日程的窗口留出 10 至 20 分钟缓冲，去程另计。没有总时长惩罚。
- 每日最多一次时，对同日同组合只保留最优开始时间，按时段偏好、保留旧场次、缓冲和开始时间排序。时段和重排代价合并比较，当前备选成本 3.7 高于移动一场的成本 2。每日可练多次时保留不同时间供求解器选择。

### 临时会议案例

假设用户选了平板卧推、上斜卧推、夹胸、坐姿高位下拉、三头下压和杠铃深蹲。用户每周最多练 3 天，周一、三、五每天 18:00 至 19:30 有空。现在周一临时开会，并开放周六 15:00 至 16:30 作为备选。能否只移动受影响的训练？

在保存的[初排结果](results/selected.json)中，周一 18:10 练胸＋三头，周三练臀腿，周五练背。[重排结果](results/conflict.json)将周一这场移到周六 15:10，其他两场保留。两份结果均为零缺口。重排用了一个备选时段，移出和加入各计一次，因此 P=1、M=2。正式训练合计 170 分钟，含三次往返共占用 230 分钟。同分时可能返回不同安排。

动作清单是备忘。三头下压已选，二头未选，因此二头动作仅在计划生成后的 selection.offered 中出现。详见[默认参数](data/defaults.json)和[产品流程](docs/新版训练规划需求与模型建议.md)。

### 运行示例

在仓库根目录使用 PowerShell。若只运行算法，创建 Python 3.12 虚拟环境后执行 `.\.venv\Scripts\python.exe -m pip install -r algorithm/requirements.txt`。已按[根目录说明](../README.md)安装后端依赖的用户可直接运行。

~~~powershell
$initial = Join-Path $env:TEMP 'workout-assistant-initial.json'
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/selected.json --output $initial
.\.venv\Scripts\python.exe -m algorithm algorithm/examples/conflict.json --reference $initial
~~~

初排结果写入系统临时目录，重排结果显示在终端。仓库内的演示文件保持不变。

### 从代码调用

```python
import json
from pathlib import Path
from algorithm import plan, replan

def read(name):
    return json.loads(Path(name).read_text(encoding="utf-8"))

first = plan(read("algorithm/examples/selected.json"))
updated = replan(read("algorithm/examples/conflict.json"), first)
print(updated["scoring"])
```

| 文件 | 主要用途 |
|---|---|
| [service.py](service.py) | 公开入口 config、plan、replan，检查日程、历史及锁定 |
| [catalog.py](catalog.py) 与 [data](data/) | 动作归类、推荐、搭配和组合时长 |
| [frequency.py](frequency.py) | 计算覆盖已选部位所需的最少场次和频次参考区间 |
| [domain.py](domain.py) | 可行候选、时间冲突和求解后指标计算 |
| [weighted.py](weighted.py) | 两阶段目标、逾期和候选筛选 |
| [models.py](models.py) 与 [constraints.py](constraints.py) | 决策变量、计数表达式和硬约束 |
| [rhythm.py](rhythm.py) | 训练日间隔、自然日连练、跨周规律性及求解后复核 |
| [objectives.py](objectives.py) 与 [solver.py](solver.py) | 求解流程、旧版分层目标和贪心对照 |
| [progress.py](progress.py) 与 [planning.py](planning.py) | 执行记录、逐周汇总和动作清单 |
| [validate.py](validate.py) 与 [tests](tests/) | 独立核验、穷举对照和回归测试 |

### 当前边界

训练时长和恢复天数是排程默认值，可在设置中修改。

[后端接口](../backend/README.md)复用本目录的公开入口。
