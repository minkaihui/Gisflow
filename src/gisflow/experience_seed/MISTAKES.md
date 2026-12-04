# MISTAKES.md — 失败模式与规避规则（阶段一固化真源）

> **append-only**：踩过的坑只追加，永不删改历史行。
> 每行一条紧凑 JSON，字段：`schema, mistake_id, code, symptom, gate, fix, evidence, discovered`。
> 三条硬规矩（ADR-11）：
> 1. `gate` 必须是指向 `gisflow.*` 可调用对象的源码锚点，由 `load_gate()` 在加载期解析；
>    解析不了就不许写进账本——**只写「注意坐标系」= 又一个空转键**（3.1 修掉的 B2 教训）。
> 2. `code` 必须是失败分流的真实退出码 3 / 4 / 5，与 `errors.py` 一致。
> 3. `evidence` 必须指向真实存在的测试节点或 ADR，不许写「以后补」。
> 以下 4 条来自 v3.1 深度分析的真实实测反例，每条都绑定一个当前仍在生效的执行前门禁。

- {"schema": "1.0", "mistake_id": "M01", "code": 3, "symptom": "A/B 坐标系不一致却直接拿裸坐标做布尔运算，成果看似正常、实际全错，旧版仍打印 ASSERT PASS", "gate": "gisflow.engine._preflight_semantics", "fix": "执行前比对 same_crs(A,B)，不一致抛 ContractError（退出码 3），不产出成果；--target-crs 只供 reproject 算子消费，绝不自动重投影", "evidence": "tests/test_semantic_bugs.py::test_b1_ab_crs_mismatch_blocked_even_without_contract", "discovered": "2026-12-04"}
- {"schema": "1.0", "mistake_id": "M02", "code": 3, "symptom": "经纬度坐标系 EPSG:4326 下把 500 米当成 500 度，buffer 产出约 79 万平方度的荒谬成果", "gate": "gisflow.crs.check_buffer_distance", "fix": "地理 CRS 下距离 > 1 度即拦截并给可读提示；投影坐标系的 500 米与地理坐标系的 0.5 度照常执行", "evidence": "tests/test_semantic_bugs.py::test_b5_geographic_buffer_large_distance_blocked", "discovered": "2026-12-04"}
- {"schema": "1.0", "mistake_id": "M03", "code": 5, "symptom": "同目录两次运行都写固定名 manifest.json，历史回执被覆盖，ADR-3 的逐次留档失效", "gate": "gisflow.evidence._unique_manifest_path", "fix": "回执名带输出名 + run_id，同名自动加 _02 递增；顺带记录成果 sha256 指纹", "evidence": "tests/test_semantic_bugs.py::test_b3_repeated_runs_keep_every_manifest", "discovered": "2026-12-04"}
- {"schema": "1.0", "mistake_id": "M04", "code": 3, "symptom": "契约写了 expected_crs 白名单却只 WARN 不拦截，还假承诺『自动临时重投影』（该变换从未实现）", "gate": "gisflow.crs.same_crs", "fix": "删除假承诺，白名单不符一律 ContractError；same_crs 只归一写法差异、不合并不同坐标系", "evidence": "tests/test_semantic_bugs.py::test_b1_contract_crs_whitelist_violation_is_blocked", "discovered": "2026-12-04"}
