# -*- coding: utf-8 -*-
"""GREEN 回归：4 个旧 bug 在新包中必须全部修好。

RED 证据见 tests/test_legacy_bugs_RED.py（对旧 v2.0.4 内核实跑 4 failed）。
本文件对 src/gisflow 断言修复后的正确行为。
"""
import pytest

from gisflow.contract import (ContractError, check_contract, normalize_crs,
                              resolve_layer_contract)
from gisflow.errors import classify_error


def _summary(crs="EPSG:4498", fields=("gb", "name"), geom=2, count=3):
    return {"crs": crs, "count": count, "fields": list(fields),
            "geom_type": geom, "extent": [0, 0, 10, 10]}


# --- Bug A：顶层键拼错必须显式报错，绝不静默跳过 ---------------------------
def test_A_toplevel_typo_raises():
    bad = {"a": {"geom_type": "polygon", "required_fields": ["gb"]}}
    with pytest.raises(ContractError, match="顶层键非法"):
        resolve_layer_contract(bad, "A")


def test_A_correct_toplevel_resolves():
    good = {"A": {"geom_type": "polygon", "required_fields": ["gb"]}}
    assert resolve_layer_contract(good, "A")["geom_type"] == "polygon"


def test_A_empty_contract_is_explicit():
    """空契约允许，但由调用方打印 WARN，不得伪装成校验通过。"""
    assert resolve_layer_contract({}, "A") == {}


def test_A_flat_contract_supported():
    flat = {"geom_type": "polygon", "required_fields": ["gb"]}
    assert check_contract(_summary(), flat, "A") == ["geom=polygon", "fields=1"]


# --- Bug J：CRS 白名单支持单值与多值，不崩溃、不假 WARN ---------------------
def test_J_normalize_crs_string_and_list():
    assert normalize_crs("EPSG:4498") == ["EPSG:4498"]
    assert normalize_crs(["EPSG:4498", "EPSG:4326"]) == ["EPSG:4498", "EPSG:4326"]
    assert normalize_crs(None) == []


def test_J_multivalue_whitelist_no_false_warn():
    warns = []
    contract = {"expected_crs": ["EPSG:4498", "EPSG:4326"]}
    check_contract(_summary(crs="EPSG:4326"), contract, "A", warn=warns.append)
    assert not any("不在白名单" in w for w in warns)


def test_J_out_of_whitelist_is_blocked():
    """P0-1 规格变更（v3.1）：白名单不符从「只告警」改为「拒绝执行」。

    旧断言建立在一个从未实现的坐标变换能力上：契约曾许诺按 --target-crs
    自动临时重投影，引擎却没做任何变换，实测会让 A/B CRS 错位的成果盖
    ASSERT PASS（探测 1）。现在删除假承诺，把责任收回执行前拦截。
    反例证据见 tests/test_semantic_bugs.py::test_b1_*。
    """
    with pytest.raises(ContractError, match="拒绝执行"):
        check_contract(_summary(crs="EPSG:3857"),
                       {"expected_crs": ["EPSG:4498", "EPSG:4326"]}, "A")


# --- Bug K：PyQGIS 后端把谓词解析严格放在初始化之后 -------------------------
def test_K_predicate_resolution_after_init():
    import inspect
    from gisflow.backends import pyqgis_backend as pq
    src = inspect.getsource(pq)
    i_init = src.index("Processing.initialize()")
    i_resolve_def = src.index("def resolve_predicate")
    assert i_init < i_resolve_def, "初始化必须出现在谓词解析定义之前"
    # 运行时护栏：未 __enter__ 就调 resolve_predicate 必须断言失败
    b = pq.PyQgisBackend()
    with pytest.raises(AssertionError):
        b.resolve_predicate("intersects")


# --- Bug E：结果错误不得被误判为通道故障 ------------------------------------
def test_E_result_error_not_channel():
    assert classify_error(RuntimeError("qgis 未能读取属性表"), "cli") == ("RESULT_ERROR", 5)


def test_E_real_channel_error_is_4():
    assert classify_error(ConnectionError("connection refused"), "cli") == ("CHANNEL_ERROR", 4)


def test_E_input_error_is_3():
    assert classify_error(ValueError("契约不符"), "qgis-mcp") == ("INPUT_ERROR", 3)


def test_E_env_error_is_3():
    assert classify_error(ModuleNotFoundError("No module named 'qgis'"), "cli") == ("ENV_ERROR", 3)


def test_E_filename_with_port_not_channel():
    assert classify_error(FileNotFoundError("port_9876.shp"), "cli") == ("INPUT_ERROR", 3)
    assert classify_error(RuntimeError("要素数 9876 超限"), "cli") == ("RESULT_ERROR", 5)
