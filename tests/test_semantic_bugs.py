# -*- coding: utf-8 -*-
"""语义反例回归：把《gisflow 项目深度分析》里 7 个实测 Bug 钉成机器可判断言。

来源：/workspace/gisflow-项目深度分析.md 探测 1-7，全部在 /tmp 复现过：
  B1 A=4326 / B=3857 的 erase 仍退出 0 且 ASSERT PASS（假「自动重投影」）
  B2 baseline_count / no_empty_geom 声明后从不生效
  B3 同目录两次运行只剩最后一份 manifest.json
  B4 GeometryCollection 契约打印「A 通过」并产出成果盖 PASS
  B5 4326 下 buffer distance=500 产出 79 万平方度，无告警
  B6 --predicate buffer 掉进 getattr，报底层 TypeError
  B7 README 虚标 ASSERT 检查空几何 / 要用户手工统一 CRS

纪律：本文件先于源码修复写成，修复前必须逐条 FAIL；修复后全绿，且不许
改断言迁就代码（旧测试中因规格变更失效的，单独在提交说明里注明）。
"""
import hashlib
import inspect
import json
import os

import pytest

from gisflow.backends import base as baseio
from gisflow.backends import shapely_backend as sb
from gisflow.contract import check_contract
from gisflow.engine import FlowArgs, run_flow
from gisflow.errors import ContractError, InputError, ResultError
from gisflow.evidence import KNOWN_BASELINE_KEYS, assert_invariants
from gisflow.registry import PREDICATES

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(REPO, "examples")
A = os.path.join(EX, "a.geojson")
B = os.path.join(EX, "b.geojson")
CONTRACT = os.path.join(EX, "contract.json")


def _b_as_3857(tmp_path):
    d = json.load(open(B, encoding="utf-8"))
    d["crs"] = {"type": "name", "properties": {"name": "EPSG:3857"}}
    p = tmp_path / "b_3857.geojson"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return str(p)


def _args(tmp_path, **kw):
    d = dict(op="erase", input_a=A, input_b=B,
             output=str(tmp_path / "out" / "r.geojson"))
    d.update(kw)
    return FlowArgs(**d)


# =============================================================== B1 CRS 错位
def test_b1_contract_crs_whitelist_violation_is_blocked(tmp_path):
    """契约写了 expected_crs 白名单，B 不在白名单必须拒绝，而不是许诺自动重投影。"""
    b_bad = _b_as_3857(tmp_path)
    out = tmp_path / "out" / "r.geojson"
    with pytest.raises(ContractError):
        run_flow(_args(tmp_path, input_b=b_bad, contract=CONTRACT))
    assert not out.exists(), "被拦截时不许产出任何成果"


def test_b1_ab_crs_mismatch_blocked_even_without_contract(tmp_path, capsys):
    """没有契约时也必须前置比对 A/B CRS，禁止拿两个坐标系的裸坐标直接运算。"""
    b_bad = _b_as_3857(tmp_path)
    out = tmp_path / "out" / "r.geojson"
    with pytest.raises(ContractError, match="CRS"):
        run_flow(_args(tmp_path, input_b=b_bad, contract="", baseline=""))
    assert not out.exists()
    assert "ASSERT" not in capsys.readouterr().out, "绝不能在错误成果上盖 PASS"


def test_b1_same_crs_still_runs(tmp_path):
    """不能一刀切：A/B 都是 4326 的正常流程必须照常产出。"""
    r = run_flow(_args(tmp_path, contract=CONTRACT))
    assert os.path.exists(r.outputs[0])


def test_b1_no_false_autoreprojection_promise():
    """代码里不许再出现「自动临时重投影」这种没实现的承诺。"""
    from gisflow import contract as c
    assert "自动临时重投影" not in inspect.getsource(c.check_contract)
    assert "自动临时重投影" not in inspect.getsource(c)


# ============================================================ B2 空转基线键
def test_b2_every_baseline_key_has_a_real_assertion():
    """KNOWN_BASELINE_KEYS 里每个键都必须在 assert_invariants 函数体里被实现。"""
    src = inspect.getsource(assert_invariants)
    for key in KNOWN_BASELINE_KEYS:
        assert key in src, "基线键 %s 是空转的（声明了却没断言）" % key


def test_b2_baseline_count_is_enforced(tmp_path):
    bad = tmp_path / "base.json"
    bad.write_text(json.dumps({"baseline_count": 999}), encoding="utf-8")
    with pytest.raises(ResultError, match="baseline_count"):
        run_flow(_args(tmp_path, baseline=str(bad)))


def test_b2_baseline_count_exact_match_passes():
    checked = assert_invariants(
        {"count": 3, "crs": "EPSG:4326", "fields": [], "empty_geom_count": 0},
        None, {"baseline_count": 3}, "x.geojson")
    assert "baseline_count" in checked


def test_b2_summary_counts_empty_geometries():
    """输出摘要必须真的统计空几何，不能只靠文档嘴说。"""
    lay = baseio.Layer(features=[
        {"type": "Feature", "properties": {}, "geometry": None},
        {"type": "Feature", "properties": {},
         "geometry": {"type": "Polygon", "coordinates": []}},
        {"type": "Feature", "properties": {},
         "geometry": {"type": "Polygon", "coordinates": [
             [[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]]}},
    ], crs="EPSG:4326")
    assert lay.summary()["empty_geom_count"] == 2


def test_b2_no_empty_geom_is_enforced():
    with pytest.raises(ResultError, match="空几何"):
        assert_invariants(
            {"count": 2, "crs": "EPSG:4326", "fields": [], "empty_geom_count": 1},
            None, {"no_empty_geom": True}, "x.geojson")


def test_b2_no_empty_geom_passes_when_clean():
    checked = assert_invariants(
        {"count": 2, "crs": "EPSG:4326", "fields": [], "empty_geom_count": 0},
        None, {"no_empty_geom": True}, "x.geojson")
    assert "no_empty_geom" in checked


# ========================================================= B3 manifest 防覆盖
def test_b3_repeated_runs_keep_every_manifest(tmp_path):
    folder = tmp_path / "out"
    run_flow(_args(tmp_path, op="erase"))
    run_flow(_args(tmp_path, op="buffer", input_b=None, distance=0.5,
                   output=str(folder / "b.geojson")))
    mans = sorted(folder.glob("manifest*.json"))
    assert len(mans) == 2, "同目录两次运行必须留两份回执，实际 %s" % [p.name for p in mans]
    ops = {json.load(open(p, encoding="utf-8"))["op"] for p in mans}
    assert ops == {"erase", "buffer"}


def test_b3_manifest_records_output_fingerprint(tmp_path):
    """回执要能逐字节核对成果：记录输出 sha256。"""
    r = run_flow(_args(tmp_path))
    mans = list((tmp_path / "out").glob("manifest*.json"))
    assert len(mans) == 1
    m = json.load(open(mans[0], encoding="utf-8"))
    digest = hashlib.sha256(open(r.outputs[0], "rb").read()).hexdigest()[:16]
    assert m["output_sha256_16"] == digest


# ======================================================= B4 未知几何类型前置
def test_b4_unresolvable_geom_type_raises_in_contract_phase():
    with pytest.raises(ContractError, match="几何类型"):
        check_contract({"crs": "EPSG:4326", "count": 1, "fields": ["gb"],
                        "geom_type": None}, {"geom_type": "polygon"}, "A")


def test_b4_geometrycollection_blocked_before_execution(tmp_path, capsys):
    gc = {"type": "FeatureCollection",
          "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
          "features": [{"type": "Feature", "properties": {"gb": 1},
                        "geometry": {"type": "GeometryCollection", "geometries": [
                            {"type": "Polygon", "coordinates": [
                                [[0, 0], [0, 2], [2, 2], [2, 0], [0, 0]]]}]}}]}
    p = tmp_path / "gc.geojson"
    p.write_text(json.dumps(gc), encoding="utf-8")
    out = tmp_path / "out" / "r.geojson"
    with pytest.raises(ContractError):
        run_flow(_args(tmp_path, input_a=str(p), contract=CONTRACT))
    text = capsys.readouterr().out
    assert "A 通过" not in text, "识别不出几何类型时不能打印『通过』"
    assert not out.exists()


def test_b4_normal_polygon_contract_still_passes():
    assert "geom=polygon" in check_contract(
        {"crs": "EPSG:4326", "count": 3, "fields": ["gb"], "geom_type": 2},
        {"geom_type": "polygon"}, "A")


# ============================================================ B5 度/米单位
def test_b5_geographic_buffer_large_distance_blocked(tmp_path):
    out = tmp_path / "out" / "r.geojson"
    with pytest.raises(InputError, match="度"):
        run_flow(_args(tmp_path, op="buffer", input_b=None, distance=500.0))
    assert not out.exists()


def test_b5_projected_crs_allows_metres(tmp_path):
    d = json.load(open(A, encoding="utf-8"))
    d["crs"] = {"type": "name", "properties": {"name": "EPSG:3857"}}
    p = tmp_path / "a_3857.geojson"
    p.write_text(json.dumps(d), encoding="utf-8")
    r = run_flow(_args(tmp_path, op="buffer", input_b=None,
                       input_a=str(p), distance=500.0))
    assert os.path.exists(r.outputs[0]), "投影坐标系下 500 米是合法值，不能误拦"


def test_b5_small_geographic_distance_still_runs(tmp_path):
    r = run_flow(_args(tmp_path, op="buffer", input_b=None, distance=0.5))
    assert os.path.exists(r.outputs[0])


# ========================================================= B6 谓词白名单
def test_b6_invalid_predicate_is_readable_input_error(tmp_path):
    out = tmp_path / "out" / "r.geojson"
    with pytest.raises(InputError, match="谓词"):
        run_flow(_args(tmp_path, op="join-location", predicate="buffer"))
    assert not out.exists()


def test_b6_every_registered_predicate_runs(tmp_path):
    for i, pred in enumerate(PREDICATES):
        r = run_flow(_args(tmp_path, op="join-location", predicate=pred,
                           output=str(tmp_path / ("p%d.geojson" % i))))
        assert os.path.exists(r.outputs[0]), pred


def test_b6_backend_call_also_validates_predicate():
    a = baseio.read_geojson(A)
    b = baseio.read_geojson(B)
    with pytest.raises(InputError, match="谓词"):
        sb.execute("join-location", a, b, {"predicate": "buffer"})


# ============================================================== B7 文档口径
def test_b7_readme_matches_actual_behavior():
    readme = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
    assert "先统一 CRS" not in readme, "文档不该把防错责任推给用户手工做"
    assert "自动重投影" not in readme
    assert "拒绝执行" in readme or "拦截" in readme, "要写清工具会主动拦截 CRS 错位"
