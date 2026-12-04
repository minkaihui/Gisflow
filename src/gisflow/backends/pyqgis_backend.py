# -*- coding: utf-8 -*-
"""PyQGIS 后端 —— 生产路径，处理 .shp / .gpkg，需 QGIS 自带解释器。

修复的旧 bug K（Critical 架构）：
    旧 run() 在 QgsApplication.initQgis() / Processing.initialize() **之前**
    调用 resolve_predicate()，而它依赖 processing.algorithmById() 读取参数枚举。
    算法注册表此时为空 → opts=[] → 永远静默退回内置表，
    使 v2 声称的「按本机枚举动态解析谓词」从未真正生效，且埋下版本漂移风险。
    本后端把 resolve_predicate 严格放在初始化之后，并由 init() 统一保证顺序。

本后端是可选依赖：import gisflow.backends.pyqgis_backend 在无 QGIS 环境会抛
清晰的 EnvNotReady，而 CLI 默认走 shapely 后端，不受影响。
"""
from typing import Dict, List

from ..errors import EnvNotReady, ResultError
from ..registry import get_op

PREDICATE_FALLBACK = {
    "intersects": [0], "contains": [1], "equals": [2], "touches": [3],
    "overlaps": [4], "within": [5], "crosses": [6],
}


class PyQgisBackend:
    """上下文管理器：构造即完成 QGIS 初始化，退出即 exitQgis。"""

    def __init__(self):
        self.qgs = None
        self.processing = None
        self._qgis_version = "(未知)"

    def __enter__(self):
        try:
            from qgis.core import QgsApplication, Qgis
            from processing.core.Processing import Processing
            import processing
        except ImportError as e:
            raise EnvNotReady("未检测到 PyQGIS；请用 QGIS 自带解释器，"
                              "或改用零依赖的 shapely 后端（默认）: %s" % e)
        self.qgs = QgsApplication([], False)
        self.qgs.initQgis()
        Processing.initialize()  # ★ 必须先初始化，才能读算法参数枚举
        self.processing = processing
        try:
            self._qgis_version = Qgis.QGIS_VERSION
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        if self.qgs is not None:
            self.qgs.exitQgis()
        return False

    @property
    def qgis_version(self):
        return self._qgis_version

    def resolve_predicate(self, name: str) -> List[int]:
        """动态解析谓词索引。调用点严格位于 Processing.initialize() 之后。"""
        assert self.processing is not None, "必须先 __enter__ 完成初始化"
        try:
            alg = self.processing.algorithmById("native:joinattributesbylocation")
            pd = alg.parameterDefinition("PREDICATE") if alg else None
            opts = [str(o).lower() for o in pd.options()] if pd and hasattr(pd, "options") else []
        except Exception:
            opts = []
        if opts:
            for i, o in enumerate(opts):
                if name in o or o.startswith(name):
                    return [i]
            raise ResultError("谓词 %s 不在本机枚举 %s 中；用 algorithmHelp 核对" % (name, opts))
        if name not in PREDICATE_FALLBACK:
            from ..errors import InputError
            raise InputError("谓词 %r 不在内置表 %s 中；用 gisflow ops 核对可用谓词"
                             % (name, sorted(PREDICATE_FALLBACK)))
        return PREDICATE_FALLBACK[name]  # 内置兜底仅在本机枚举不可读时启用

    def load(self, path: str) -> Dict:
        from qgis.core import QgsVectorLayer
        lyr = QgsVectorLayer(path, "lyr", "ogr")
        if not lyr.isValid():
            raise ResultError("图层加载失败（中文路径/编码？）: %s" % path)
        return lyr

    def probe(self, lyr) -> Dict:
        return {"crs": lyr.crs().authid() or "", "count": lyr.featureCount(),
                "fields": [f.name() for f in lyr.fields()],
                "geom_type": lyr.geometryType(),
                "extent": [lyr.extent().xMinimum(), lyr.extent().yMinimum(),
                           lyr.extent().xMaximum(), lyr.extent().yMaximum()],
                "empty_geom_count": self._count_empty_geoms(lyr)}

    @staticmethod
    def _count_empty_geoms(lyr):
        """尽量真实统计空几何；QGIS API 不可用时返回 None，由 ASSERT 显式告警。

        与 shapely 后端保持同一套 summary 键，避免基线 no_empty_geom 在
        生产后端口径不一致。绝不把「无法统计」伪装成「没有空几何」。
        """
        try:
            n = 0
            for feat in lyr.getFeatures():
                try:
                    g = feat.geometry()
                    if g is None or g.isNull() or g.isEmpty():
                        n += 1
                except Exception:
                    pass
            return n
        except Exception:
            return None

    def make_params(self, op: str, path_a: str, path_b: str,
                    out_path: str, params: Dict):
        spec = get_op(op)
        common = {"OUTPUT": out_path}
        if op in ("erase", "clip", "intersect"):
            return {"INPUT": path_a, "OVERLAY": path_b, **common}
        if op == "join-location":
            return {"INPUT": path_a, "JOIN": path_b,
                    "PREDICATE": self.resolve_predicate(params.get("predicate", "intersects")),
                    "JOIN_FIELDS": params.get("join_fields") or [],
                    "METHOD": 0, "DISCARD_NONMATCHING": False,
                    "PREFIX": params.get("field_prefix", "b_"), **common}
        if op == "buffer":
            return {"INPUT": path_a, "DISTANCE": float(params.get("distance", 500.0)),
                    "SEGMENTS": 5, "END_CAP_STYLE": 0, "JOIN_STYLE": 0,
                    "MITER_LIMIT": 2, "DISSOLVE": False, **common}
        if op == "reproject":
            return {"INPUT": path_a, "TARGET_CRS": params["target_crs"], **common}
        if op == "dissolve":
            return {"INPUT": path_a, "OUTPUT": out_path}
        if op == "centroids":
            return {"INPUT": path_a, "OUTPUT": out_path}
        raise ResultError("PyQGIS 后端未实现 %s" % op)

    def run(self, op: str, params: Dict) -> str:
        assert self.processing is not None
        result = self.processing.run(get_op(op)["alg"], params)
        return result.get("OUTPUT", params.get("OUTPUT"))
