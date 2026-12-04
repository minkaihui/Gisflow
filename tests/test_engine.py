# -*- coding: utf-8 -*-
"""端到端测试：编排层真跑出成果 + 四类证据 + 失败分流。"""
import glob
import json
import os

import pytest

from gisflow.backends import base as baseio
from gisflow.cli import main as cli_main
from gisflow.doctor import Doctor
from gisflow.engine import FlowArgs, run_flow
from gisflow.errors import InputError

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(REPO, "examples")
A = os.path.join(EX, "a.geojson")
B = os.path.join(EX, "b.geojson")
CONTRACT = os.path.join(EX, "contract.json")
BASELINE = os.path.join(EX, "baseline.json")


def _args(tmp_path, **kw):
    d = dict(op="erase", input_a=A, input_b=B,
             output=str(tmp_path / "out" / "r.geojson"),
             contract=CONTRACT, baseline=BASELINE)
    d.update(kw)
    return FlowArgs(**d)


def test_e2e_produces_output_and_four_evidence(tmp_path, capsys):
    r = run_flow(_args(tmp_path))
    out = r.outputs[0]
    assert os.path.exists(out)
    text = capsys.readouterr().out
    for tag in ("[PROBE]", "[VERIFY]", "[ASSERT]", "[MANIFEST]", "[OK]"):
        assert tag in text, "缺少证据 %s" % tag
    # v3.1 起 manifest 带 run_id 且不覆盖历史（B3），按通配符取当次回执
    mans = glob.glob(os.path.join(os.path.dirname(out), "manifest*.json"))
    assert len(mans) == 1, mans
    m = json.load(open(mans[0], encoding="utf-8"))
    assert m["assert"] == "PASS" and m["op"] == "erase"
    assert m["verify"]["count"] == 3 and m["verify"]["crs"] == "EPSG:4326"
    assert len(m["input_a_sha256_16"]) == 16
    assert len(m["output_sha256_16"]) == 16
    assert os.path.exists(os.path.join(os.path.dirname(out), "run_log.md"))


def test_e2e_dry_run_writes_nothing(tmp_path):
    target = str(tmp_path / "dry" / "r.geojson")
    r = run_flow(_args(tmp_path, output=target, dry_run=True))
    assert r.dry_run is True
    assert not os.path.exists(target)
    assert not os.path.exists(os.path.dirname(target))
    assert not glob.glob(os.path.join(os.path.dirname(target), "manifest*.json"))


def test_e2e_overwrite_protection(tmp_path):
    args = _args(tmp_path)
    run_flow(args)
    with pytest.raises(FileExistsError):
        run_flow(_args(tmp_path))
    # 显式 --overwrite 才允许
    r = run_flow(_args(tmp_path, overwrite=True))
    assert r.outputs


def test_e2e_contract_blocks_missing_field(tmp_path):
    bad = tmp_path / "bad_contract.json"
    bad.write_text(json.dumps({"A": {"required_fields": ["NOT_EXIST"]}}), encoding="utf-8")
    with pytest.raises(InputError, match="缺少必需字段"):
        run_flow(_args(tmp_path, contract=str(bad)))


def test_e2e_assertion_failure_is_result_error(tmp_path):
    """黄金基线给一个不可能满足的上限，断言必须失败并阻止交付。"""
    from gisflow.errors import ResultError
    bad = tmp_path / "bad_baseline.json"
    bad.write_text(json.dumps({"max_count": 1}), encoding="utf-8")
    with pytest.raises(ResultError, match="断言失败"):
        run_flow(_args(tmp_path, baseline=str(bad)))


def test_e2e_placeholder_gate(tmp_path):
    with pytest.raises(InputError, match="占位符"):
        run_flow(_args(tmp_path, input_a="<A>"))


def test_e2e_batch_manifests_not_overwritten(tmp_path):
    ind = tmp_path / "inputs"
    ind.mkdir()
    import shutil
    shutil.copy(A, ind / "one.geojson")
    shutil.copy(A, ind / "two.geojson")
    out = str(tmp_path / "batch")
    r = run_flow(FlowArgs(op="erase", input_dir=str(ind), input_b=B, output=out,
                          contract=CONTRACT, baseline=BASELINE))
    assert len(r.outputs) == 2
    folder = os.path.join(out, r.run_id)
    names = sorted(os.listdir(folder))
    assert "manifest_01.json" in names and "manifest_02.json" in names, names


def test_e2e_all_ops_run(tmp_path):
    for op in ("erase", "clip", "intersect", "join-location", "buffer",
               "dissolve", "centroids"):
        p = str(tmp_path / ("%s.geojson" % op))
        # B5：示例数据是 EPSG:4326 经纬度，缓冲距离单位是度；给合法的小距离。
        kw = {"distance": 0.5} if op == "buffer" else {}
        r = run_flow(_args(tmp_path, op=op, output=p,
                           input_b=B if op in ("erase", "clip", "intersect", "join-location") else None,
                           baseline="", contract="", **kw))
        assert os.path.exists(r.outputs[0]), op


def test_doctor_ready():
    rep = Doctor(REPO).examine()
    assert rep.verdict == "READY" and rep.blocks == []


def test_cli_demo_exit_zero(tmp_path, capsys):
    p = str(tmp_path / "demo.geojson")
    rc = cli_main(["demo", "--output", p, "--overwrite"])
    assert rc == 0 and os.path.exists(p)
    assert "[DEMO]" in capsys.readouterr().out


def test_cli_ops_lists_eight(capsys):
    assert cli_main(["ops"]) == 0
    assert "join-location" in capsys.readouterr().out


def test_cli_run_dry_run_exit_zero(tmp_path):
    rc = cli_main(["run", "--op", "erase", "--input-a", A, "--input-b", B,
                   "--output", str(tmp_path / "x.geojson"),
                   "--contract", CONTRACT, "--baseline", BASELINE, "--dry-run"])
    assert rc == 0
