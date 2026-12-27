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

### 双验证器配对标签审计

```sh
python -m scoregap.paired examples/paired/roster.csv examples/paired/a.csv examples/paired/b.csv \
  --metadata-a examples/paired/metadata-a.json --metadata-b examples/paired/metadata-b.json --by-family
```

在同一份固定组与槽位清单上比较两套二值标签。沿用 `scoregap.groups` 的 CSV 和元数据格式。两份元数据分别绑定各自结果的 SHA-256，同时必须绑定相同清单、run、stage、分母和二值指标类型；指标定义、打分器版本和已知值政策可以不同，报告保留两套声明。哈希只核对声明和文件一致性，不证明运行来源真实。

- 槽位配对表保留所有原始状态：仅双方明确 pass/fail 才属于共同已知；缺行不是失败。
- 槽位区间报告分歧数、A独有通过数、B独有通过数及 B−A；组区间使用“是否同时有通过与失败”为正事件。未知值分别作独立二值补全，端点是可达边界，不是置信区间。
- 全组混合状态分为已确定混合、已确定非混合、未确定；单槽组必非混合，缺标签的组仍可能已确定混合。双方完整组另有配对表，不与全清单混用。
- 同时报告至少一个槽位分歧的组数区间，以及共同已知槽位的同组抵消、跨组抵消，均是描述性计数而非梯度。
- 默认只输出汇总，`--by-family` 增加按清单 family 分组的汇总。

分歧不能证明谁正确，平均分相近也不代表标签相同。不能据此判定实际训练效果或准入。需要独立真值审查时，预先冻结目标和共同样本，再按实际决策选择整组或单槽抽样。参见[公开 OpenR1 标签案例](research/openr1-label-audit/README.zh-CN.md)；其保留槽位不等于原始采样计划。

各 family 的矩阵及区间端点可加总为整体；但汇总抵消和跨组抵消不一定可加总，因为不同 family 的分歧方向也可能相互抵消。退出码 0 仅表示报告有效，不代表质量通过；2 表示输入错误。CLI 内存随名册增大；Python API `PairAudit.add` 可逐组读取已对齐的标签，只保留汇总。

如需复核公开 OpenR1 案例，按[复现说明](research/openr1-label-audit/REPRODUCE.md)准备 39 个精确投影文件，再在仓库根目录执行 `python -m examples.paired.verify_openr1 PROJECTION_DIRECTORY`。它离线校验所有投影哈希并比对三组打分器的汇总计数，不导出逐行数据。

## 部分标注下的首错定位配对审计（v0.6）

首错定位准确率以轨迹为单位，不是逐步准确率。标注失败不能自动等同
于“没有错误”；对两个评估器使用同一份不完整参考标注时，分别计算
准确率区间再相减也可能太宽。

```sh
python -m scoregap.firsterror examples/firsterror/{roster,reference,a,b}.json --by-family
```

四个离线 JSON 文件，无第三方依赖。完整输入、输出见
[例子](examples/firsterror/)。输出都是固定计划轨迹数上的整数上下界，
除以轨迹总数即可得到准确率或差值；不输出原始步骤 ID。

独立提供轨迹清单（`scoregap.firsterror.roster.v1`），每条轨迹具有唯一
`id`、`family` 和非空有序 `steps`。参考、A、B 三份标注文件
（`scoregap.firsterror.labels.v1`）必须绑定清单原始字节 SHA-256、相同
`label_protocol_id` 与 `stage`，并具有各自独立的 `source_id`。
每条标注按轨迹 ID、步骤 ID 绑定，标签只能是整数 -1、0、1 或 null。
清单声明步骤顺序，不能按 ID 字符串或预测文件顺序推断。重复 JSON
键、重复清单 ID、越界数据、无效标签、上下文不匹配均拒绝。

- observed：有可用标注记录，可能仍不完整。
- unresolved：没有已知标签，保留未知。
- failed：评估器显式失败，在固定分母上记零分；若仍包含标签，仅用于
  原始覆盖统计，不能用于首错得分。参考标注不可使用此状态。
- 整条轨迹没有记录时单独统计 absent，未判定并不等于失败。

首负标签所在位置是首错，无负标签才是“无首错”。第一个已知负标签
之前的未知位置、以及该已知负标签本身，都是候选首错；若没有已知
负标签，则所有未知位置以及“无首错”均为候选。对两个评估器，必须
共同选取同一个参考首错位置，再计算可能的配对正确性。逐轨迹取极值
后求和，可以得到准确率、B−A 差值及配对分歧计数的精确上下界，
条件是其余未知标签不受约束且可独立补全。不同统计量的界限不必在同
一次补全中同时达到，也不是置信区间。

例如两个评估器均明确指出同一首错位置，而参考首错未知，它们可能
都正确或都错误，但差值一定为 0。演示的四条合成轨迹中，单独区间
相减得到 B−A 的 [-2,3]，共享参考后收紧为 [-1,2]。这不代表已知绝对
正确率，也不保证训练效果。哈希校验只绑定输入版本，不验证标注真实性。

[真实公开归档的合成缺失实验](examples/firsterror/README.md)：使用
AgentProcessBench 的 20 组已归档评估结果、1,000 条轨迹和 8,509 步
参考标签。按预先明确的周期规则人为遮去 1,744 个参考标签后，在全部
190 对评估结果中，共享参考界限仍可严格确定 72 对的胜负方向；
分别计算两个准确率区间再相减则无法严格确定任何一对。此为人工
构造的缺失情形、固定归档结果及显式失败记零规则，不是原论文的
缺失数据、重新运行模型或官方排名修正。附源文件哈希、复现程序
和聚合结果。
