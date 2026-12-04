# -*- coding: utf-8 -*-
"""回归测试：打包完整性 + PyQGIS 分支控制流。

这些用例是「极限优化」第二轮实跑抓到的缺陷的复现证据：
  W2  wheel 未打包 examples/ → 干净机器装完 gisflow demo 必挂 [BLOCK]
  W1  pyproject 声明 readme = README.md 但文件不存在
  P1  PyQGIS 分支的输入探查仍调用 GeoJSON reader，.shp/.gpkg 会被 json.load 崩掉
  P2  resolve_predicate 未知谓词抛裸 KeyError，消息不可读且分流语义错
  P3  无 QGIS 环境时失败必须是干净的 ENV_ERROR/3，不得被 finally 掩盖
"""
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- 打包完整性
def test_pyproject_bundles_examples_in_wheel():
    """wheel 必须自带 examples/*，否则 pip install 后 demo 不可用。"""
    import tomllib
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    pd = data.get("tool", {}).get("setuptools", {}).get("package-data", {})
    patterns = [str(x) for v in pd.values() for x in (v if isinstance(v, list) else [v])]
    assert any("geojson" in p for p in patterns), "package-data 必须含 examples/*.geojson"
    assert any(p.endswith(".json") or "*.json" in p for p in patterns), \
        "package-data 必须含 examples/*.json"


def test_example_copies_are_identical():
    """顶层 examples/ 与随 wheel 分发的 src/gisflow/examples/ 必须字节一致。

    实测漂移：只改顶层 baseline.json 后，demo（源码态读包内副本）仍用旧基线，
    ASSERT 里看不到新声明的 baseline_count。改示例必须两处同步。
    """
    top = REPO / "examples"
    pkg = REPO / "src" / "gisflow" / "examples"
    for name in ("a.geojson", "b.geojson", "contract.json", "baseline.json"):
        assert (top / name).read_bytes() == (pkg / name).read_bytes(), \
            "示例副本漂移，请同步两份: " + name


def test_release_assets_exist_and_nonempty():
    for rel in ("README.md", "LICENSE", "MANIFEST.in", ".github/workflows/ci.yml",
                ".gitignore", "AGENTS.md", "INDEX.md", "docs/DESIGN.md",
                "scripts/publish_to_github.py"):
        p = REPO / rel
        assert p.is_file() and p.stat().st_size > 0, "发布资产缺失或为空: %s" % rel


# ------------------------------------------------------- PyQGIS 谓词与环境分流
def test_unknown_predicate_raises_readable_input_error():
    from gisflow.backends.pyqgis_backend import PyQgisBackend
    from gisflow.errors import InputError

    pq = PyQgisBackend()

    class FakeProc:
        def algorithmById(self, _):
            return None

    pq.processing = FakeProc()  # 绕过 __enter__，只测谓词解析纯逻辑
    with pytest.raises(InputError, match="谓词"):
        pq.resolve_predicate("no_such_predicate")


def test_missing_pyqgis_env_is_clean_env_error(tmp_path):
    from gisflow.engine import FlowArgs, run_flow
    from gisflow.errors import EnvNotReady, classify_error

    ex = REPO / "examples"
    args = FlowArgs(op="erase", input_a=str(ex / "a.geojson"),
                    input_b=str(ex / "b.geojson"),
                    output=str(tmp_path / "never.geojson"), backend="pyqgis")
    with pytest.raises(EnvNotReady) as ei:
        run_flow(args)
    assert classify_error(ei.value) == ("ENV_ERROR", 3)


# ------------------------------------------- PyQGIS 分支：.shp 不走 GeoJSON reader
def _install_fake_qgis(monkeypatch):
    """注入最小可用的 qgis / processing 假模块，并记录 GeoJSON reader 调用次数。"""
    calls = {"geojson_read": 0}

    class FakeCrs:
        def authid(self):
            return "EPSG:4326"

    class FakeField:
        def __init__(self, n):
            self._n = n

        def name(self):
            return self._n

    class FakeExtent:
        def xMinimum(self): return 0.0
        def yMinimum(self): return 0.0
        def xMaximum(self): return 10.0
        def yMaximum(self): return 10.0

    class FakeGeom:
        def isNull(self): return False
        def isEmpty(self): return False

    class FakeFeature:
        def geometry(self): return FakeGeom()

    class FakeLayer:
        def __init__(self, path, *_a, **_k):
            self._path = path

        def isValid(self): return True
        def crs(self): return FakeCrs()
        def featureCount(self): return 3
        def fields(self): return [FakeField("gb"), FakeField("name")]
        def geometryType(self): return 2          # QGIS 枚举：2=面
        def extent(self): return FakeExtent()
        def getFeatures(self): return [FakeFeature() for _ in range(3)]

    class FakeApp:
        def __init__(self, *_a, **_k): pass
        def initQgis(self): pass
        def exitQgis(self): pass

    class FakeQgis:
        QGIS_VERSION = "3.34.0-fake"

    qgis = types.ModuleType("qgis")
    core = types.ModuleType("qgis.core")
    core.QgsApplication = FakeApp
    core.Qgis = FakeQgis
    core.QgsVectorLayer = FakeLayer
    qgis.core = core
    monkeypatch.setitem(sys.modules, "qgis", qgis)
    monkeypatch.setitem(sys.modules, "qgis.core", core)

    class FakeProcessingClass:
        @staticmethod
        def initialize():
            pass

    pcore = types.ModuleType("processing.core")
    pcore_processing = types.ModuleType("processing.core.Processing")
    pcore_processing.Processing = FakeProcessingClass
    pcore.Processing = pcore_processing

    proc = types.ModuleType("processing")

    def algorithmById(_):
        return None

    def run(_alg, params):
        out = Path(params["OUTPUT"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("{}", encoding="utf-8")   # 模拟 QGIS 真的落盘
        return {"OUTPUT": params["OUTPUT"]}

    proc.algorithmById = algorithmById
    proc.run = run
    proc.core = pcore
    monkeypatch.setitem(sys.modules, "processing", proc)
    monkeypatch.setitem(sys.modules, "processing.core", pcore)
    monkeypatch.setitem(sys.modules, "processing.core.Processing", pcore_processing)

    from gisflow.backends import base as baseio
    orig = baseio.read_geojson

    def spy(path, *a, **k):
        calls["geojson_read"] += 1
        return orig(path, *a, **k)

    monkeypatch.setattr(baseio, "read_geojson", spy)
    return calls


def test_pyqgis_branch_accepts_shp_without_geojson_reader(monkeypatch, tmp_path, capsys):
    """生产路径用 .shp 输入时，绝不能再用 json.load 去读二进制 shapefile。"""
    calls = _install_fake_qgis(monkeypatch)
    ex = REPO / "examples"
    shp_a = tmp_path / "a.shp"
    shp_b = tmp_path / "b.shp"
    shp_a.write_bytes(b"\x00\x01fake-shapefile")
    shp_b.write_bytes(b"\x00\x01fake-shapefile")
    out = tmp_path / "out.geojson"

    from gisflow.engine import FlowArgs, run_flow
    args = FlowArgs(op="erase", input_a=str(shp_a), input_b=str(shp_b),
                    output=str(out), backend="pyqgis",
                    contract=str(ex / "contract.json"),
                    baseline=str(ex / "baseline.json"))
    r = run_flow(args)
    assert r.outputs == [str(out)]
    assert calls["geojson_read"] == 0, "PyQGIS 分支必须走 QgsVectorLayer，不能用 json.load 读 .shp"
    mans = list(tmp_path.glob("manifest*.json"))  # v3.1 起带 run_id，不覆盖历史
    assert len(mans) == 1, mans
    assert mans[0].is_file()
    text = capsys.readouterr().out
    for tag in ("[PROBE]", "[VERIFY]", "[ASSERT]", "[MANIFEST]"):
        assert tag in text
    assert "PyQGIS" in text
