# Scoregap：榜单漏题时，谁还领先？

**[下载可运行的 v0.2.0 源码压缩包](https://github.com/dots1355/scoregap-eval/releases/download/v0.2.0/scoregap-v0.2.0.zip)。** 解压后再运行下方命令。v0.2.0 标签和 GitHub 自动生成的源码压缩包只包含说明文档。
给工具两份 CSV：官方题目名册、逐题成败记录。它会检查重复和名册外的题，列出有效覆盖率，并标出哪些表面领先在缺失结果补齐后可能翻盘。明确失败和未知结果不会混算。

解压后在项目目录运行：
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
