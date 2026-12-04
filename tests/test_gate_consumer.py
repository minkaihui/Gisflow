# -*- coding: utf-8 -*-
"""T3 模块 2：规避规则编译进 _gate 消费端（INV-3 的执行期落地）。

复现的症状：模块 1 的 4 条 MISTAKE gate 都能被 load_gate 解析、回归测试也钉住，
但 `run` 执行时完全不读经验账——账本失效（函数被改名/删除）时仍照常产出，
规避规则变成空转。本测试先 RED，再实现让 _gate 在执行前校验账本完整性。

ADR-11 边界：账本有效时行为零变化（对照组 R5 钉住）；只校验「可解析性」，
不根据账本动态改算子、不调用 gate 函数改行为。
"""
import json
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from gisflow.engine import FlowArgs, run_flow  # noqa: E402
from gisflow.errors import ContractError  # noqa: E402


def _experience_module():
    import gisflow.experience as e
    return e


def _example(*name):
    return os.path.join(REPO, "examples", *name)


def _make_ledger(root, mistakes):
    """构造只含 MISTAKES.md 的账本目录（每行一条紧凑 JSON）。"""
    os.makedirs(root, exist_ok=True)
    lines = ["# MISTAKES.md（测试构造）",
             "> 每行一条紧凑 JSON。gate 锚点可为失效值以探测空转。"]
    for m in mistakes:
        lines.append("- " + json.dumps(m, ensure_ascii=False, sort_keys=True))
    with open(os.path.join(root, "MISTAKES.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return root


def _row(mistake_id="MX99", gate="gisflow.crs.same_crs"):
    return {"schema": "1.0", "mistake_id": mistake_id, "code": 3,
            "symptom": "测试坑", "gate": gate, "fix": "测试规避",
            "evidence": "tests/test_gate_consumer.py", "discovered": "2026-12-04"}


# ---------- RED：纯函数 verify_ledger_gates ----------

def test_r1_verify_ledger_gates_exists():
    """新接口必须存在——模块 1 没有它，先 RED。"""
    e = _experience_module()
    assert hasattr(e, "verify_ledger_gates"), \
        "experience.py 缺 verify_ledger_gates（T3 未实现）"


def test_r2_valid_repo_ledger_reports_no_broken_gate():
    """仓库真实账本四条 gate 全有效 → 空列表。"""
    e = _experience_module()
    if not hasattr(e, "verify_ledger_gates"):
        pytest.fail("verify_ledger_gates 未实现")
    assert e.verify_ledger_gates(os.path.join(REPO, "experience")) == []


def test_r3_broken_gate_is_reported_with_mistake_id(tmp_path):
    """失效 gate（模块被删/改名）必须被点名，不能静默空转。"""
    e = _experience_module()
    if not hasattr(e, "verify_ledger_gates"):
        pytest.fail("verify_ledger_gates 未实现")
    root = _make_ledger(str(tmp_path / "exp"),
                        [_row("MX77", "gisflow.no_such_module.nope")])
    broken = e.verify_ledger_gates(root)
    assert broken, "失效 gate 未被报告"
    assert any("MX77" in b for b in broken), broken


def test_r4_missing_ledger_is_not_a_block(tmp_path):
    """账本不存在（干净 venv）→ 放行，保持 READY BLOCK=0。"""
    e = _experience_module()
    if not hasattr(e, "verify_ledger_gates"):
        pytest.fail("verify_ledger_gates 未实现")
    assert e.verify_ledger_gates(str(tmp_path / "never_created")) == []


# ---------- RED：_gate 消费端 ----------

def test_r5_run_flow_rejects_broken_ledger_before_output(tmp_path):
    """端到端：账本 gate 失效 → run 拒绝执行、不产出成果。"""
    e = _experience_module()
    assert hasattr(e, "verify_ledger_gates"), "前提接口不存在"
    root = _make_ledger(str(tmp_path / "exp"),
                        [_row("MX88", "gisflow.crs.deleted_function")])
    out = str(tmp_path / "out.geojson")
    args = FlowArgs(op="erase", input_a=_example("a.geojson"),
                    input_b=_example("b.geojson"), output=out,
                    contract=_example("contract.json"),
                    baseline=_example("baseline.json"),
                    experience=root)
    with pytest.raises(ContractError) as ei:
        run_flow(args)
    assert "MX88" in str(ei.value), str(ei.value)
    assert not os.path.exists(out), "失效账本下仍产出了成果"


def test_r6_flowargs_has_experience_field():
    """FlowArgs 必须能携带经验账根路径。"""
    a = FlowArgs(op="erase", output="/tmp/x.geojson")
    assert hasattr(a, "experience"), "FlowArgs 缺 experience 字段（T3 未接入）"


# ---------- 更多 RED：CLI 参数 + 账本有效时正常产出 ----------

def test_r8_valid_ledger_does_not_change_behavior(tmp_path):
    """账本有效 → 正常产出，行为与不带 experience 完全一致。"""
    root = _make_ledger(str(tmp_path / "exp"), [_row("OK01", "gisflow.crs.same_crs")])
    out = str(tmp_path / "out.geojson")
    args = FlowArgs(op="erase", input_a=_example("a.geojson"),
                    input_b=_example("b.geojson"), output=out,
                    contract=_example("contract.json"),
                    baseline=_example("baseline.json"),
                    experience=root)
    r = run_flow(args)
    assert os.path.exists(r.outputs[0])
    assert r.evidence["assert"] is True, "账本有效时断言应照常通过"


# ---------- 对照组：不依赖新功能，RED 阶段就应 PASS ----------

def test_control_no_experience_still_runs(tmp_path):
    """不传 experience（旧调用方 / 干净环境）→ 与模块 1 完全一致。"""
    out = str(tmp_path / "out.geojson")
    args = FlowArgs(op="erase", input_a=_example("a.geojson"),
                    input_b=_example("b.geojson"), output=out,
                    contract=_example("contract.json"),
                    baseline=_example("baseline.json"))
    r = run_flow(args)
    assert os.path.exists(r.outputs[0])


def test_r7_cli_has_experience_flag():
    """CLI run 必须暴露 --experience（否则用户无法启用消费端）。"""
    from gisflow.cli import build_parser
    p = build_parser()
    ns = p.parse_args(["run", "--op", "erase", "--output", "/tmp/x.geojson",
                       "--experience", "/tmp/exp"])
    assert getattr(ns, "experience", "") == "/tmp/exp"
