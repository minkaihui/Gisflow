# INDEX.md — 每次对话只附带这一张

**项目**：gisflow 3.5.0 — 把一次成功的 GIS 处理固化成参数化 CLI，跨对话、跨 AI、换数据可复现
**安装**：`pip install "git+https://github.com/minkaihui/Gisflow.git"`
**自检**：`python -m gisflow doctor` → 必须 `READY BLOCK=0`
**算子（常量，禁止改）**：erase / clip / intersect / join-location / buffer / reproject / dissolve / centroids

**① 先探查（不落盘）**

```
python -m gisflow run --op erase --input-a <A> --input-b <B> --output <成果> --contract <契约> --baseline <基线> --dry-run
```

**② 正式执行 —— 换数据只改 `<A>` `<B>` `<成果>` 三个值，其余一律不动**

```
python -m gisflow run --op erase --input-a <A> --input-b <B> --output <成果> --contract <契约> --baseline <基线>
```

**③ 审计**：`python -m gisflow run-log --dir data/output`
**④ 阶段一固化（人显式触发，AI 不得自动跑）**：`python -m gisflow capture --dir data/output` → 只写 `experience/FLOWS.md`（可复用流程）；坑与经验用 `lesson` 子命令绑证据人工写；`capture --list` 打印三本账统计。**经验账 append-only，老经验永远可读；规避规则必须绑定真实门禁，不许写「注意坐标系」这类空话；事实只认 manifest，不认 AI 对对话的总结。**

尖括号必须换成真实路径，未替换会被占位符门禁拦下。

**硬纪律**：流程只读；失败只诊断、不静默重试；不信 `success`，只信 `PROBE / VERIFY / ASSERT / MANIFEST`；退出码 3=输入或环境（含 CRS/单位/谓词语义门禁拦截）、4=通道故障（禁止重试）、5=结果或断言；成果禁止覆盖，除非显式 `--overwrite`。**被门禁拦下时禁止调参绕过，只把原话报给用户。**

**完整口径**：`AGENTS.md`（项目型 AI 自动读）；**安装与插件配置**：`README.md`；**纯对话 AI**：直接粘贴本卡。
