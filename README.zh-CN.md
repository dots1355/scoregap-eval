# Scoregap：榜单漏题时，谁还领先？

**获取源码：** 克隆本仓库（`git clone https://github.com/dots1355/scoregap-eval.git`），或下载当前分支的源码 ZIP。历史 v0.2.0 版本请使用[可运行的独立 ZIP](https://github.com/dots1355/scoregap-eval/releases/download/v0.2.0/scoregap-v0.2.0.zip)，该标签自动生成的源码包只含说明文档。
给工具两份 CSV：官方题目名册、逐题成败记录。它会检查重复和名册外的题，列出有效覆盖率，并标出哪些表面领先在缺失结果补齐后可能翻盘。明确失败和未知结果不会混算。

克隆或解压后在项目目录运行：
```sh
python -m scoregap examples/roster.csv examples/results.csv --html scoregap.html
```

在浏览器打开报告即可，不联网、不上传数据。不想运行代码可直接打开随包的 `examples/report.html`。Python 3.10 起，无第三方依赖。项目由 **gagezhang** 发起。

## v0.2：发布榜单前先审计
```sh
python -m scoregap.audit examples/audit/roster.csv examples/audit/results.csv \
  --claims examples/audit/claims.csv > audit.json
```
演示的汇总数全部对得上，程序仍会因名册外记录返回 1。JSON 会分别列出缺记录、名册外、重复、未评分错误、明确排除和未知状态。加 `--require-complete` 时，未评分也会使检查失败。旧版榜单命令不变；输入逐题原始状态，不要从汇总分反推。

## 前 k 名：缺失结果与排名变化

```sh
python -m scoregap.topk examples/topk/roster.csv examples/topk/results.csv \
  --runs examples/topk/runs.csv --k 2 --tie shared
```

`--runs` 是只有一列 `run` 的计划参评名单，包括完全没有导出记录的参评者。
不提供该文件时，只比较结果表中出现过的参评者。三个并列规则：
`shared` 仅统计得分严格高于目标者的名次；
`conservative` 将并列者也计为领先；
`fixed` 按计划名单顺序打破并列，必须提供名单。
输出最优和最差名次（中间名次不保证均可达到）及跌出前 k 名所需的最少新增通过项和任务 ID。
未列出的未知项仅在这个假设组合中视为失败，不代表真实结果。
若组合为 null，说明在这些假设下不可能跌出前 k 名。

## 二元奖励组审计

平均奖励 0.5 不代表每个 rollout 组都有有效的奖励对比。此命令只接受同一次运行、同一评分阶段的**最终二元任务指标**，按冻结的计划组与槽位清单核算：

```sh
python -m scoregap.groups examples/groups/roster.csv examples/groups/results.csv \
  --metadata examples/groups/metadata.json
python -m scoregap.groups examples/groups/roster.csv examples/groups/results.csv \
  --metadata examples/groups/metadata.json --exact-total examples/groups/exact-total.json
```

清单列为 `group_id,slot_id,family`，结果列为 `group_id,slot_id,outcome`。
仅 `pass/fail` 为已知二元值；未返回、未知、错误、无效、未运行、已计划但排除、必要评分器缺失等状态分别计数，不自动视为失败。
确实不适用的槽位应在冻结计划前排除。拒绝重复、表外槽位、字段首尾空白和非二元结果，不对 0.5 取整，不从多奖励头合成分数。

元数据见 [metadata.json](examples/groups/metadata.json)，需记录运行、指标定义、评分器版本、阶段及已知值政策，并绑定两份 CSV 原始字节的 SHA-256。可选的 [exact-total.json](examples/groups/exact-total.json) 必须包含相同上下文、计划槽位数和可信的精确通过整数总数；不得用四舍五入的均值或其他阶段总数代替。字段和哈希一致不代表评分正确或来源真实。

合成示例：两组各四个槽位，每组已知一个失败，其余未知。不加总数约束，混合组数为 0–2；若同一计划的精确通过总数为 4，则两组都必然混合。总数约束仅用于总体区间，各任务族仍报告无条件区间。端点在假设下可达到，中间值未必可达到。这不是置信区间，也不证明训练有效、奖励正确或组内起始状态一致。无效输入或精确约束超出计算上限返回 2，可省略精确总数继续无约束审计。大规模清单可使用 `--summary-only` 省略逐组明细，保留总体和任务族报告。
