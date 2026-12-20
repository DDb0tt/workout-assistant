# 健身训练排程 API

从[项目根目录启动](../README.md)。[交互式文档](http://127.0.0.1:8000/docs)内置两组样例，[OpenAPI 定义](http://127.0.0.1:8000/openapi.json)供前端使用。服务默认仅监听本机，允许从 localhost 或 127.0.0.1 的 5173 端口跨域调用。

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | /api/health | 检查服务是否可用 |
| GET | /api/config | 获取动作库、部位、肌群映射和默认参数。这里不显示推荐 |
| POST | /api/plan | 提交[初排输入](../algorithm/examples/selected.json)，生成计划 |
| POST | /api/replan | 在 input 放入更新后的输入，在 previous 放入上次响应 |

## 结果和重排

- 新计划包含 plan 训练详情、sessions 场次、selection.offered 计划后推荐、weekly 周汇总、progress 执行记录、metrics 评价和 parameters 实际参数。
- 采用无状态接口。调用方保留原输入和最新响应，服务端不保存个人记录。重排可以传完整响应，也可仅传 sessions 和 selection 中的 selected、recommendation_seed。服务重新计算训练时长和冲突。
- windows、events 和 history 使用本地时间，精确到分钟，例如 2026-12-21T18:00。fixed 用 weekday、start、end、exercises，每周重复，周一为 1，时刻例如 18:10。
- 临时锁定时，把上一份 sessions 中相应记录放入 input.locked。重排时需在 input.now 标明当前时间，并在 input.history 确认已过去的场次，状态为 completed 或 missed。实际开始时间改变时，用 planned_start 保存原时间。
- 推荐不会自动入库。选择新部位或修改个人动作库后，重新调用 /api/plan。接口不含数据库、账户或前端界面。
- HTTP 200 表示成功生成计划，可能仍有训练缺口。查看 weekly 中的 counts、gaps 和 day_gap 以及[指标说明](../algorithm/docs/数学模型.md)。HTTP 409 表示固定或锁定安排冲突。HTTP 422 表示参数格式或业务条件有误。错误响应包含 code、message、fields。

## 复现临时会议

在项目根目录打开另一个 PowerShell 窗口，保持服务运行。

~~~powershell
$base = 'http://127.0.0.1:8000/api'
$initial = Get-Content -LiteralPath 'algorithm/examples/selected.json' -Raw -Encoding UTF8
$first = Invoke-RestMethod -Method Post -Uri "$base/plan" -ContentType 'application/json; charset=utf-8' -Body $initial
$first.plan | Format-Table start,end,label
$changed = Get-Content -LiteralPath 'algorithm/examples/conflict.json' -Raw -Encoding UTF8 | ConvertFrom-Json
$body = @{input=$changed; previous=$first} | ConvertTo-Json -Depth 30
$updated = Invoke-RestMethod -Method Post -Uri "$base/replan" -ContentType 'application/json; charset=utf-8' -Body $body
$updated.plan | Format-Table start,end,label
~~~

当前样例只移动周一的训练。两份计划均覆盖四个主练部位，预计各 170 分钟。

## 部位搭配覆盖

settings.pairs 为可选布尔映射。将两个中文部位名按字符顺序排序，用竖线连接作为键，例如 {"胸|背": true} 允许本次请求安排胸背同练。未指定的组合沿用默认规则。固定训练仍只对其自身放开搭配限制。

## 跨周训练日期

初排和重排输入可带可选字段 `prior_training_days`，如 ["2026-12-19", "2026-12-20"]。日期必须早于规划起点，服务按日期去重并取最近两天。它们仅为 G 与 B 提供边界信息，不计入本期频次、训练天数或肌群恢复。规划期内的执行记录仍由 history 提供。结果 metrics 和 layers 返回 G、C、R，含义见[数学模型](../algorithm/docs/数学模型.md)。
