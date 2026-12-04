# FLOWS.md — 可复用流程（阶段一固化真源）

> **append-only**：只追加、不覆盖、不删行。每行一条紧凑 JSON，前缀 `- ` 使其同时是合法 Markdown 列表。
> 字段：`schema, flow_id, op, alg, params, crs, count, assert, evidence, source_run_id, transcript_sha256_16`。
> `params` 里 `input_a / input_b / output` 一律写成 `<A> / <B> / <OUT>` 占位符——**流程是常量，路径是变量**（ADR-2）。
> `flow_id` 只由 op + alg + 归一化参数决定，换一批数据重跑不会产生重复条目。
> 事实只来自 `manifest*.json`；AI 不写、也不许改写本文件。执行 `python -m gisflow capture --dir data/output` 追加。
> 空账是合法初始状态：没有真实跑过的流程，就不许凭空写一条。
