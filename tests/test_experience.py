# -*- coding: utf-8 -*-
"""经验层最小闭环（模块 1）RED 回归断言。

来源：/workspace/gisflow-经验闭环架构方案.md 4.1/4.2 + ADR-10/11。
解决的是「阶段一固化为零」：3.1 只有 run_log/manifest（记这次跑了什么），
没有把成功流程、踩过的坑、规避规则变成下次可读、可复用的账本。

纪律：本文件先于 src/gisflow/experience.py 写成，修复前必须逐条 FAIL
（失败原因必须是「功能缺失」，不是拼写/环境）；另有 CONTROL 组不依赖新模块，
RED 阶段就应 PASS，用来证明不是测试环境坏了或笔误。
"""
import hashlib
import importlib
import json
import os

import pytest

from gisflow.engine import FlowArgs, run_flow
from gisflow.errors import InputError

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(REPO, "examples")
A = os.path.join(EX, "a.geojson")
B = os.path.join(EX, "b.geojson")
CONTRACT = os.path.join(EX, "contract.json")
BASELINE = os.path.join(EX, "baseline.json")
SEED = os.path.join(REPO, "src", "gisflow", "experience_seed")
ROOT_LEDGER = os.path.join(REPO, "experience")

# 模块缺失哨兵：让 RED 阶段干净地 FAIL（而非 collection error）。
try:
    from gisflow import experience as exp
except ImportError:
    exp = None


def _need():
    assert exp is not None, "gisflow.experience 尚未实现（RED 预期失败：功能缺失）"
    return exp


def _args(tmp_path, **kw):
    d = dict(op="erase", input_a=A, input_b=B,
             output=str(tmp_path / "out" / "r.geojson"),
             contract=CONTRACT, baseline=BASELINE)
    d.update(kw)
    return FlowArgs(**d)


def _real_manifest(tmp_path):
    """真跑一次固定流程，返回 (manifest dict, 文件名, 输出目录)。"""
    r = run_flow(_args(tmp_path))
    folder = os.path.dirname(r.outputs[0])
    import glob
    p = sorted(glob.glob(os.path.join(folder, "manifest*.json")))[0]
    return json.load(open(p, encoding="utf-8")), os.path.basename(p), folder


# ============================================================= CONTROL 对照组
# 这些不依赖 experience 模块，RED 阶段就应 PASS：证明环境正常、现有能力未被破坏。
def test_CONTROL_run_flow_still_produces_manifest(tmp_path):
    m, name, _ = _real_manifest(tmp_path)
    assert m["assert"] == "PASS" and m["op"] == "erase"
    assert name.startswith("manifest") and name.endswith(".json")


def test_CONTROL_manifest_has_fields_capture_depends_on(tmp_path):
    m, _, _ = _real_manifest(tmp_path)
    for key in ("run_id", "op", "alg", "params", "verify", "assert",
                "input_a", "output", "target_crs", "output_sha256_16"):
        assert key in m, "capture 依赖的 manifest 字段缺失: %s" % key


def test_CONTROL_existing_gates_still_fire(tmp_path):
    """B1/B5 门禁仍在（后面 gate 编译测试要复用它们）。"""
    from gisflow.errors import ContractError
    with pytest.raises(ContractError, match="CRS"):
        bad = tmp_path / "b3857.geojson"
        d = json.load(open(B, encoding="utf-8"))
        d["crs"] = {"type": "name", "properties": {"name": "EPSG:3857"}}
        bad.write_text(json.dumps(d), encoding="utf-8")
        run_flow(_args(tmp_path, input_b=str(bad), contract="", baseline=""))
    with pytest.raises(InputError, match="度"):
        run_flow(_args(tmp_path, op="buffer", input_b=None, distance=500.0))


def test_CONTROL_manifest_not_overwritten(tmp_path):
    run_flow(_args(tmp_path))
    # buffer 会扩大 bbox，故这一批不挂含 bbox_within_a 的基线（否则是测试自己写错）。
    run_flow(_args(tmp_path, op="buffer", input_b=None, distance=0.5,
                   baseline="", output=str(tmp_path / "out" / "b.geojson")))
    import glob
    assert len(glob.glob(str(tmp_path / "out" / "manifest*.json"))) == 2


def test_CONTROL_doctor_ready(tmp_path):
    from gisflow.doctor import Doctor
    assert Doctor(str(tmp_path)).examine().verdict == "READY"


# ===================================================== R1 模块与公开接口存在
def test_r1_public_api_exists():
    e = _need()
    for name in ("SCHEMA_VERSION", "LESSON_COLUMNS", "KINDS",
                 "collect_manifests", "extract_flow_fact", "verify_evidence",
                 "load_gate", "Ledger", "capture"):
        assert hasattr(e, name), "缺公开接口 %s" % name
    assert e.SCHEMA_VERSION == "1.0"
    assert e.KINDS == ("flows", "mistakes", "lessons")
    assert len(e.LESSON_COLUMNS) == 9


# =========================================== R2 collect_manifests 扫描与容错
def test_r2_collect_manifests_sorted_and_skips_corrupt(tmp_path):
    e = _need()
    folder = tmp_path / "mans"
    folder.mkdir()
    for rid in ("20260101_erase", "20260103_erase", "20260102_erase"):
        (folder / ("manifest_%s.json" % rid)).write_text(
            json.dumps({"run_id": rid, "assert": "PASS", "op": "erase"}),
            encoding="utf-8")
    (folder / "manifest_broken.json").write_text("{NOT JSON", encoding="utf-8")
    (folder / "readme.txt").write_text("ignore me", encoding="utf-8")
    got = e.collect_manifests(str(folder))
    assert [m["run_id"] for m in got] == [
        "20260101_erase", "20260102_erase", "20260103_erase"]


def test_r2_collect_manifests_empty_dir_is_ok(tmp_path):
    e = _need()
    assert e.collect_manifests(str(tmp_path)) == []


# =============================================== R3/R4/R5 事实抽取与参数化
def test_r3_extract_flow_fact_matches_manifest_fields(tmp_path):
    e = _need()
    m, name, _ = _real_manifest(tmp_path)
    f = e.extract_flow_fact(m, name)
    assert f["schema"] == "1.0"
    assert f["op"] == m["op"] and f["alg"] == m["alg"]
    assert f["crs"] == m["verify"]["crs"]
    assert f["count"] == m["verify"]["count"]
    assert f["assert"] == m["assert"]
    assert f["source_run_id"] == m["run_id"]
    assert f["evidence"] == name


def test_r4_paths_are_parameterized_no_absolute_paths(tmp_path):
    e = _need()
    m, name, _ = _real_manifest(tmp_path)
    f = e.extract_flow_fact(m, name)
    blob = json.dumps(f, ensure_ascii=False)
    assert "/workspace" not in blob and tmp_path.name not in blob
    assert "/root" not in blob and ".geojson" not in blob
    for key in ("input_a", "input_b", "output"):
        assert f["params"].get(key) in ("<A>", "<B>", "<OUT>"), key
    assert m["input_a"] not in blob, "原始绝对路径不许进入账本"


def test_r5_flow_id_stable_across_paths_but_changes_across_op(tmp_path):
    e = _need()
    m, name, _ = _real_manifest(tmp_path)
    f1 = e.extract_flow_fact(m, name)
    m2 = dict(m)
    m2["input_a"] = "/some/other/place/a.geojson"
    m2["output"] = "/some/other/place/out.geojson"
    m2["run_id"] = "totally_different_run"
    f2 = e.extract_flow_fact(m2, "manifest_other.json")
    assert f1["flow_id"] == f2["flow_id"], "换数据/换 run 不应产生新流程 id"
    m3 = dict(m)
    m3["op"] = "buffer"
    m3["alg"] = "native:buffer"
    assert e.extract_flow_fact(m3, name)["flow_id"] != f1["flow_id"]


def test_r5_flow_id_is_deterministic_12_hex():
    e = _need()
    import re
    f = e.extract_flow_fact(_sample_manifest(), "manifest_x.json")
    assert re.fullmatch(r"[0-9a-f]{12}", f["flow_id"])


def _sample_manifest():
    return {"run_id": "r1", "op": "erase", "alg": "native:difference",
            "params": {"distance": "500.0", "predicate": "intersects",
                       "join_fields": "[]", "field_prefix": "b_", "target_crs": ""},
            "input_a": "/workspace/examples/a.geojson",
            "input_b": "/workspace/examples/b.geojson",
            "output": "/workspace/out/r.geojson",
            "target_crs": "EPSG:4326", "assert": "PASS",
            "verify": {"count": 3, "crs": "EPSG:4326", "fields": ["gb"],
                       "empty_geom_count": 0}}


# ================================================= R6/R7/R8 加载期证据校验
def test_r6_verify_flow_rejects_bad_entries():
    e = _need()
    good = e.extract_flow_fact(_sample_manifest(), "manifest_x.json")
    assert e.verify_evidence(good, "flows") == []
    bad = dict(good)
    bad["flow_id"] = ""
    assert e.verify_evidence(bad, "flows"), "缺 flow_id 必须报违规"
    leak = dict(good)
    leak["params"] = {"input_a": "/workspace/examples/a.geojson"}
    assert e.verify_evidence(leak, "flows"), "绝对路径必须报违规"


def test_r7_verify_mistake_requires_code_gate_evidence():
    e = _need()
    good = {"schema": "1.0", "mistake_id": "M01", "code": 3,
            "symptom": "x", "gate": "gisflow.crs.check_buffer_distance",
            "fix": "拦截", "evidence": "tests/test_semantic_bugs.py::test_b5",
            "discovered": "2026-12-04"}
    assert e.verify_evidence(good, "mistakes") == []
    for key, val in (("code", 9), ("evidence", ""), ("gate", "gisflow.nope.nope"),
                     ("gate", ""), ("fix", "")):
        bad = dict(good)
        bad[key] = val
        assert e.verify_evidence(bad, "mistakes"), "%s=%r 必须报违规" % (key, val)


def test_r8_verify_lesson_status_strict_ratchet_and_note():
    e = _need()
    good = dict(zip(e.LESSON_COLUMNS,
                    ["2026-12-04T00:00", "base", "gisflow", "-", "76.6",
                     "baseline", "整体架构", "方案文档第五节", "dry_run"]))
    assert e.verify_evidence(good, "lessons") == []
    bad = dict(good)
    bad["status"] = "maybe"
    assert e.verify_evidence(bad, "lessons"), "非法 status 必须报违规"
    bad = dict(good)
    bad["note"] = ""
    assert e.verify_evidence(bad, "lessons"), "note（证据栏）为空必须报违规"
    bad = dict(good)
    bad["status"] = "keep"
    bad["old_score"] = "76.6"
    bad["new_score"] = "70.0"          # keep 却没变好：显式给出可比基线
    assert e.verify_evidence(bad, "lessons"), "keep 必须严格优于基线"
    bad = dict(good)
    bad["status"] = "keep"
    bad["old_score"] = "76.6"
    bad["new_score"] = "80.0"
    assert e.verify_evidence(bad, "lessons") == []
    bad = dict(good)
    bad["eval_mode"] = "guess"
    assert e.verify_evidence(bad, "lessons"), "非法 eval_mode 必须报违规"


def test_r8_verify_unknown_kind_rejected():
    e = _need()
    with pytest.raises((ValueError, InputError)):
        e.verify_evidence({}, "not_a_kind")


# ================================================ R9/R10/R11 规避规则编译成门禁
def test_r9_load_gate_resolves_real_gates():
    e = _need()
    for dot in ("gisflow.crs.check_buffer_distance",
                "gisflow.crs.same_crs",
                "gisflow.engine._preflight_semantics",
                "gisflow.evidence._unique_manifest_path"):
        assert callable(e.load_gate(dot)), dot


def test_r10_load_gate_rejects_missing_anchor():
    e = _need()
    with pytest.raises(InputError):
        e.load_gate("gisflow.nonexistent_module.nope")
    with pytest.raises(InputError):
        e.load_gate("gisflow.crs.no_such_function")


def test_r11_every_seed_mistake_gate_is_real_and_fires(tmp_path):
    """ADR-11 核心：规避规则不是一句注意事项，而是编译成真实门禁 + 真会拦。"""
    e = _need()
    led = e.Ledger(SEED)
    rows = led.read_all("mistakes")
    assert len(rows) >= 3, "seed 至少要有 3 条真实坑"
    probes = {
        "gisflow.crs.check_buffer_distance":
            lambda g: g("EPSG:4326", 500.0),                 # B5 米当度
        "gisflow.crs.same_crs":
            lambda g: (False if g("EPSG:4326", "EPSG:3857") else _raise_ok()),
        "gisflow.engine._preflight_semantics":
            lambda g: g({"needs_b": True}, {"crs": "EPSG:4326"},
                        {"crs": "EPSG:3857"},
                        type("A", (), {"op": "erase", "predicate": "intersects",
                                       "distance": 500.0})()),
        "gisflow.evidence._unique_manifest_path":
            lambda g: _check_unique(g, tmp_path),
    }
    for row in rows:
        assert row["gate"] in probes, "坑 %s 的 gate 未编译进回归探针: %s" % (
            row["mistake_id"], row["gate"])
        assert callable(e.load_gate(row["gate"]))
        # 收紧断言：必须抛 InputError 或其业务子类，不能用 Exception 兜底
        # （InputError ⊂ Exception，raises(Exception) 是假阳性）。
        with pytest.raises(InputError):
            probes[row["gate"]](e.load_gate(row["gate"]))
    # 每条 evidence 必须指向真实存在的测试文件（不许写「以后补」）
    for row in rows:
        rel = row["evidence"].split("::")[0]
        assert os.path.exists(os.path.join(REPO, rel)), \
            "坑 %s 的证据文件不存在: %s" % (row["mistake_id"], rel)


def _raise_ok():
    raise InputError("same_crs 正确识别了不同 CRS")


def _check_unique(fn, tmp_path):
    p = tmp_path / "manifest.json"
    p.write_text("{}", encoding="utf-8")
    q = fn(str(tmp_path), "manifest.json")
    assert q != str(p), "同名回执必须换名而不是覆盖"
    raise InputError("_unique_manifest_path 正确避免了覆盖")


# ======================================= R12/R13/R14 append-only 与可检索
def test_r12_ledger_append_only_keeps_old_rows(tmp_path):
    e = _need()
    led = e.Ledger(str(tmp_path / "exp"))
    led.ensure()
    f1 = e.extract_flow_fact(_sample_manifest(), "manifest_1.json")
    f2 = e.extract_flow_fact(_sample_manifest(), "manifest_1.json")
    f2["flow_id"] = "aaaaaaaaaaaa"
    f2["source_run_id"] = "r2"
    assert led.append("flows", f1) is True
    assert led.append("flows", f2) is True
    rows = led.read_all("flows")
    assert [r["flow_id"] for r in rows] == [f1["flow_id"], "aaaaaaaaaaaa"]
    assert rows[0]["source_run_id"] == "r1", "老行不许被改写"


def test_r13_append_deduplicates_by_stable_key(tmp_path):
    e = _need()
    led = e.Ledger(str(tmp_path / "exp"))
    led.ensure()
    f = e.extract_flow_fact(_sample_manifest(), "manifest_1.json")
    assert led.append("flows", f) is True
    assert led.append("flows", f) is False, "同一流程重复 capture 不许追加"
    assert len(led.read_all("flows")) == 1


def test_r14_dropped_lesson_still_readable(tmp_path):
    """Voyager 坑：磁盘上版本化了、检索上却覆盖式失效。drop 也要可读。"""
    e = _need()
    led = e.Ledger(str(tmp_path / "exp"))
    led.ensure()
    base = dict(zip(e.LESSON_COLUMNS,
                    ["2026-12-04T00:00", "c1", "gisflow", "76.6", "70.0",
                     "drop", "实测表现", "pytest 全套回归", "full_test"]))
    assert led.append("lessons", base) is True
    rows = led.read_all("lessons")
    assert any(r["status"] == "drop" for r in rows), "drop 行必须仍可检索"
    assert any(r["status"] == "baseline" or r["status"] == "keep"
               for r in rows), "seed 基线行不许被覆盖丢失"


def test_r14_stats_reflects_all_three_books(tmp_path):
    e = _need()
    led = e.Ledger(str(tmp_path / "exp"))
    led.ensure()
    s = led.stats()
    assert set(("flows", "mistakes", "lessons", "root")) <= set(s)
    assert s["mistakes"] >= 3 and s["lessons"] >= 1


# ======================================== R15/R16 seed 合法性与双份一致性
def test_r15_every_seed_row_passes_loadtime_validation():
    e = _need()
    led = e.Ledger(SEED)
    for kind in e.KINDS:
        for row in led.read_all(kind):
            # LESSONS.tsv 固定 9 列、无独立 schema 列（要能被 darwin-skill 直读）；
            # 列集合本身即其 schema 契约。JSON 行账本才有 schema 字段。
            if kind != "lessons":
                assert row["schema"] == "1.0", (kind, row)
            else:
                assert set(row) == set(e.LESSON_COLUMNS), (kind, row)
            assert e.verify_evidence(row, kind) == [], (kind, row)


def test_r16_seed_matches_repo_ledger_byte_for_byte():
    """防 v3.1 修过的「示例副本漂移」：两处账本初始状态逐文件字节一致。"""
    e = _need()
    files = ("FLOWS.md", "MISTAKES.md", "LESSONS.tsv")
    for name in files:
        a = open(os.path.join(SEED, name), "rb").read()
        b = open(os.path.join(ROOT_LEDGER, name), "rb").read()
        assert a == b, "seed 与仓库根 experience/ 漂移: %s" % name


# ================================================= R17/R18/R19 capture 集成
def test_r17_capture_end_to_end_from_real_manifest(tmp_path):
    """集成路径必测：真跑 run_flow → 真实 manifest → capture → FLOWS 落账。"""
    e = _need()
    m, name, folder = _real_manifest(tmp_path)
    root = str(tmp_path / "experience")
    out = e.capture(folder, root)
    assert out["flows_seen"] == 1 and out["flows_added"] == 1, out
    led = e.Ledger(root)
    rows = led.read_all("flows")
    assert len(rows) == 1
    row = rows[0]
    assert row["source_run_id"] == m["run_id"]
    assert row["evidence"] == name
    assert row["op"] == m["op"] and row["count"] == m["verify"]["count"]
    assert row["flow_id"] == e.extract_flow_fact(m, name)["flow_id"]


def test_r18_capture_is_idempotent_and_append_only(tmp_path):
    e = _need()
    _, _, folder = _real_manifest(tmp_path)
    root = str(tmp_path / "experience")
    assert e.capture(folder, root)["flows_added"] == 1
    again = e.capture(folder, root)
    assert again["flows_seen"] == 1 and again["flows_added"] == 0
    assert len(e.Ledger(root).read_all("flows")) == 1


def test_r19_transcript_only_recorded_as_sha_pointer(tmp_path):
    """ExpeL 教训：不解析对话内容为结论，只登记指纹指针。"""
    e = _need()
    _, _, folder = _real_manifest(tmp_path)
    tr = tmp_path / "chat.md"
    secret_sentence = "AI 自己写的反思：应该用 999 度缓冲（错误结论）"
    tr.write_text(secret_sentence, encoding="utf-8")
    root = str(tmp_path / "experience")
    out = e.capture(folder, root, transcript=str(tr))
    want = hashlib.sha256(tr.read_bytes()).hexdigest()[:16]
    assert out["transcript_sha256_16"] == want
    blob = open(os.path.join(root, "FLOWS.md"), encoding="utf-8").read()
    assert want in blob
    assert secret_sentence not in blob and "999 度" not in blob


# ============================================== R20/R21/R22 CLI 与 doctor
def test_r20_cli_capture_list_is_readonly(tmp_path):
    e = _need()
    from gisflow.cli import main as cli_main
    root = str(tmp_path / "experience")
    assert not os.path.exists(root)
    rc = cli_main(["capture", "--list", "--experience", root])
    assert rc == 0
    assert not os.path.exists(root), "--list 不许创建任何账本文件"


def test_r21_cli_capture_writes_three_books(tmp_path):
    e = _need()
    from gisflow.cli import main as cli_main
    _, _, folder = _real_manifest(tmp_path)
    root = str(tmp_path / "experience")
    assert cli_main(["capture", "--dir", folder, "--experience", root]) == 0
    for name in ("FLOWS.md", "MISTAKES.md", "LESSONS.tsv"):
        assert os.path.exists(os.path.join(root, name)), name


def test_r22_doctor_checks_experience_ledger(tmp_path):
    e = _need()
    from gisflow.doctor import Doctor
    led = e.Ledger(str(tmp_path / "experience"))
    led.ensure()
    rep = Doctor(str(tmp_path)).examine()
    items = [c["item"] for c in rep.checks]
    assert any("经验" in i or "experience" in i for i in items), items
    assert rep.verdict == "READY", "合法账本不该产生 BLOCK"


def test_r22_doctor_missing_ledger_is_warn_not_block(tmp_path):
    e = _need()
    from gisflow.doctor import Doctor
    rep = Doctor(str(tmp_path)).examine()
    assert rep.verdict == "READY", "缺账本只能 WARN，不能 BLOCK 掉零 QGIS 主链路"
