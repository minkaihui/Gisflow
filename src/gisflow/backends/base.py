# -*- coding: utf-8 -*-
"""图层数据结构与 GeoJSON IO —— 后端共用，零 QGIS 依赖。

标准化摘要 summary 是契约/断言/证据链的唯一输入，屏蔽 shapely 与 PyQGIS 差异：
    {"crs": str, "count": int, "fields": [str], "geom_type": int, "extent": [..],
     "empty_geom_count": int}
geom_type 沿用 QGIS 约定：0=点 1=线 2=面（None=未知/混合）。
empty_geom_count（B2 补齐）：基线声明 no_empty_geom 时必须有真实统计可判。
"""
import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

GEOM_CODE = {"Point": 0, "MultiPoint": 0, "LineString": 1, "MultiLineString": 1,
             "LinearRing": 1, "Polygon": 2, "MultiPolygon": 2,
             "GeometryCollection": None}


@dataclass
class Layer:
    features: List[Dict] = field(default_factory=list)
    crs: str = ""
    name: str = "layer"
    source: str = ""

    @property
    def fields(self) -> List[str]:
        out = []
        for f in self.features:
            for k in (f.get("properties") or {}):
                if k not in out:
                    out.append(k)
        return out

    @property
    def geom_type(self) -> Optional[int]:
        codes = set()
        for f in self.features:
            g = f.get("geometry") or {}
            codes.add(GEOM_CODE.get(g.get("type")))
        codes.discard(None)
        return next(iter(codes)) if len(codes) == 1 else None

    def summary(self) -> Dict:
        from shapely.geometry import shape
        bounds = None
        empty = 0
        for f in self.features:
            g = f.get("geometry")
            if not g:
                empty += 1
                continue
            try:
                geom = shape(g)
                if geom.is_empty:
                    empty += 1
                    continue
                b = geom.bounds
            except Exception:
                empty += 1
                continue
            bounds = b if bounds is None else (
                min(bounds[0], b[0]), min(bounds[1], b[1]),
                max(bounds[2], b[2]), max(bounds[3], b[3]))
        return {"crs": self.crs, "count": len(self.features),
                "fields": self.fields, "geom_type": self.geom_type,
                "extent": list(bounds) if bounds else None,
                "empty_geom_count": empty}

    def to_geojson(self) -> Dict:
        return {"type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": self.crs or "EPSG:4326"}},
                "name": self.name,
                "features": self.features}


def read_geojson(path: str, crs_override: str = "") -> Layer:
    if not os.path.exists(path):
        from ..errors import InputError
        raise InputError("输入文件不存在: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        from ..errors import InputError
        raise InputError("GeoJSON 解析失败（编码/格式）: %s: %s" % (path, e))
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        from ..errors import InputError
        raise InputError("仅支持 GeoJSON FeatureCollection: %s" % path)
    crs = crs_override or ((data.get("crs") or {}).get("properties") or {}).get("name") or "EPSG:4326"
    return Layer(features=data.get("features") or [], crs=crs,
                 name=data.get("name") or os.path.basename(path), source=path)


def write_geojson(layer: Layer, path: str) -> str:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(layer.to_geojson(), f, ensure_ascii=False, indent=2)
    return path


def verify_output(path: str) -> Dict:
    """验证：别信 success，重新读回文件确认它真的存在且可解析。"""
    if not os.path.exists(path):
        from ..errors import ResultError
        raise ResultError("输出文件不存在，success 是假的: %s" % path)
    layer = read_geojson(path)
    return layer.summary()
