# -*- coding: utf-8 -*-
"""RED 测试：复现旧版 scripts/gis_flow.py 中真实存在的 bug。

按 engineering-discipline 铁律：没复现不许改。本文件针对 v2.0.4 旧内核编写，
先跑出 RED，再在新包 src/gisflow/ 中逐条转 GREEN。
旧内核只存在于本地复现环境，通过环境变量 GISFLOW_LEGACY_KERNEL 或相对路径定位；
源码不写死任何本机绝对路径（AGENTS.md 硬纪律）。
"""
import importlib.util
import os
import pytest
from pathlib import Path


def _locate_legacy_kernel() -> Path:
    """找不到就返回一个不存在的 Path，由 fixture skip，历史档案在 CI 上保持安静。"""
    env = os.environ.get("GISFLOW_LEGACY_KERNEL")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "gis-workflow-skill" / "scripts" / "gis_flow.py"


OLD = _locate_legacy_kernel()

# 这 4 条是 v2.0.4 旧内核的 bug 复现证据（本轮实跑 4 failed）。
# 在新仓库里标记为 xfail(strict=True)：旧文件存在时它们「预期失败」，
# CI 保持全绿；若哪天旧内核被修好，strict 会转成失败提醒更新档案。
# 修复后的 GREEN 断言见 tests/test_regressions.py。
pytestmark = pytest.mark.xfail(
    condition=OLD.exists(), strict=True,
    reason="v2.0.4 旧内核的真实缺陷，保留为回归证据；修复版见 test_regressions.py")


@pytest.fixture(scope="module")
def gf():
    if not OLD.exists():
        pytest.skip("旧 v2.0.4 内核不在本仓库（仅本地复现环境有），跳过历史 bug 档案")
    spec = importlib.util.spec_from_file_location("legacy_gis_flow", OLD)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class FakeCRS:
    def __init__(self, authid):
        self._a = authid

    def authid(self):
        return self._a


class FakeField:
    def __init__(self, name):
        self._n = name

    def name(self):
        return self._n


class FakeLayer:
    def __init__(self, crs="EPSG:4498", fields=("gb",), geom=2, count=3):
        self._crs = FakeCRS(crs)
        self._fields = [FakeField(f) for f in fields]
        self._geom = geom
        self._count = count

    def crs(self):
        return self._crs

    def fields(self):
        return self._fields

    def geometryType(self):
        return self._geom

    def featureCount(self):
        return self._count

    def getFeatures(self):
        return []


# --- Bug A（Critical）：契约顶层键拼错 → 整个契约校验被静默跳过 -------------
def test_A_toplevel_contract_typo_must_be_detected(gf):
    """契约 {"a": {...}}（A 拼成 a）时，旧 run() 取到 {}，check_contract 直接 log 跳过。
    期望：结构错误必须显式报错，而不是静默通过（否则必需字段/几何类型全部不校验）。
    """
    contract = {"a": {"geom_type": "polygon", "required_fields": ["gb"]}}
    sub = contract.get("A") or contract.get("input_a") or {}  # 旧 run() 的取法
    layer = FakeLayer(fields=("name",))  # 故意不含必需字段 gb
    with pytest.raises(ValueError, match="(结构|缺少必需字段|契约)"):
        gf.check_contract(layer, sub, "A")


# --- Bug J：契约声明「CRS 白名单」但只支持单字符串，多值列表导致假 WARN -------
def test_J_crs_whitelist_accepts_multiple_values(gf, capsys):
    """契约文档写明 expected_crs 是『允许的输入 CRS 白名单』。
    给 ["EPSG:4498","EPSG:4326"]、实际 EPSG:4498 时不应告警。
    """
    contract = {"expected_crs": ["EPSG:4498", "EPSG:4326"]}
    gf.check_contract(FakeLayer(crs="EPSG:4498"), contract, "A")
    out = capsys.readouterr().out
    assert "不在契约白名单" not in out, "多值白名单被误判为不在白名单（假阳性）"


# --- Bug K（Critical 架构）：动态谓词解析在 Processing.initialize() 之前 ------
def test_K_predicate_resolved_after_processing_init(gf):
    """resolve_predicate 依赖 processing.algorithmById 读参数枚举，
    但旧 run() 在 QgsApplication.initQgis()/Processing.initialize() 之前就调用它，
    此时算法注册表为空 → opts=[] → 永远静默退回内置表（v2 声称的『动态解析』从不可达）。
    """
    src = OLD.read_text(encoding="utf-8")
    i_init = src.index("Processing.initialize()")
    i_resolve = src.index("args.predicate_idx = resolve_predicate")
    assert i_init < i_resolve, (
        "resolve_predicate 在 Processing.initialize() 之前调用；"
        "真实 QGIS 上 algorithmById 拿不到算法，动态解析永远 fallback"
    )


# --- Bug E：结果类异常中含 "qgis 未" 被误判为通道故障（退出码 4）-------------
def test_E_result_error_not_misclassified_as_channel(gf):
    """『qgis 未能读取属性表』是结果/算法问题，不是 MCP 连接故障。
    旧 CHANNEL_HINTS 含裸短语 "qgis 未" → 归 CHANNEL_ERROR/4，禁止重试规则被误触发。
    """
    tag, code = gf.classify_error(RuntimeError("qgis 未能读取属性表"), "cli")
    assert (tag, code) == ("RESULT_ERROR", 5), "结果错误被误判为通道故障"
