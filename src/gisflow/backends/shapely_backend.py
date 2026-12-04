# -*- coding: utf-8 -*-
"""shapely 后端 —— 零 QGIS 依赖的真实几何运算内核。

这是本版最重要的改动：上一版的 GIS 结果正确性「0 次实机」（本机无 qgis 模块），
所有验证都是 py_compile / --help / dry-run。本后端用 shapely 真正执行
擦除 / 裁剪 / 相交 / 缓冲 / 空间连接 / 融合 / 质心，并产出真实几何成果，
使「clone 下来就能跑出成果」成为可验证事实，而不是设计承诺。

输入/输出：GeoJSON FeatureCollection（RFC 7946 几何 + 本包 crs 成员）。
"""
from typing import Dict, List

from ..crs import check_buffer_distance
from ..errors import InputError, ResultError
from ..registry import PREDICATES, get_op
from .base import Layer, write_geojson

try:
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
except ImportError as e:  # pragma: no cover
    raise ImportError("gisflow 需要 shapely>=2.0：pip install shapely") from e


def _geom(feat):
    g = feat.get("geometry")
    if not g:
        return None
    return shape(g)


def _feature(geom, props, prefix=""):
    return {"type": "Feature",
            "geometry": mapping(geom) if geom is not None and not geom.is_empty else None,
            "properties": dict(props or {})}


def _union_b(layer_b: Layer):
    geoms = [g for f in layer_b.features if (g := _geom(f)) is not None]
    if not geoms:
        return None
    return unary_union(geoms)


def _binary(a: Layer, b: Layer, method: str) -> Layer:
    """逐要素与 B 的并集做布尔运算，保留非空结果。"""
    ub = _union_b(b)
    if ub is None:
        raise ResultError("B 无有效几何，无法执行 %s" % method)
    out = []
    for f in a.features:
        ga = _geom(f)
        if ga is None:
            continue
        try:
            gr = getattr(ga, method)(ub)
        except Exception as e:
            raise ResultError("几何运算 %s 失败: %s" % (method, e))
        if gr is not None and not gr.is_empty:
            out.append(_feature(gr, f.get("properties")))
    return Layer(features=out, crs=a.crs, name="%s_%s" % (a.name, method))


def _join_location(a: Layer, b: Layer, predicate: str,
                   join_fields: List[str], prefix: str) -> Layer:
    """按位置谓词把 B 的属性挂到 A；一条 A 命中多条 B 时取第一条并记 joined_count。

    B6：谓词必须在白名单内。旧版用 getattr(ga, predicate)(gb) 动态调用，
    传 'buffer' 会掉进 shapely 的 buffer 方法并抛底层 TypeError。
    """
    if predicate not in PREDICATES:
        raise InputError("不支持的空间连接谓词 %r；可用谓词：%s"
                         % (predicate, ", ".join(PREDICATES)))
    out = []
    for fa in a.features:
        ga = _geom(fa)
        if ga is None:
            continue
        hits = []
        for fb in b.features:
            gb = _geom(fb)
            if gb is None:
                continue
            try:
                ok = getattr(ga, predicate)(gb)
            except AttributeError:
                raise InputError("不支持的空间连接谓词: %s" % predicate)
            if ok:
                hits.append(fb.get("properties") or {})
        props = dict(fa.get("properties") or {})
        props["joined_count"] = len(hits)
        if hits:
            src = hits[0]
            keys = join_fields or list(src.keys())
            for k in keys:
                if k in src:
                    props[prefix + k] = src[k]
        out.append({"type": "Feature", "geometry": fa.get("geometry"), "properties": props})
    return Layer(features=out, crs=a.crs, name="%s_join_location" % a.name)


def execute(op: str, a: Layer, b: Layer, params: Dict) -> Layer:
    """执行固定算子链。纯函数式：不修改输入图层。"""
    spec = get_op(op)
    kind = spec["shapely"]
    if spec["needs_b"] and b is None:
        raise InputError("算子 %s 需要 --input-b" % op)

    if kind == "difference":
        return _binary(a, b, "difference")
    if kind == "intersection":
        return _binary(a, b, "intersection")
    if kind == "buffer":
        dist = float(params.get("distance", 500.0))
        if dist <= 0:
            raise InputError("缓冲距离必须 > 0，实际 %s" % dist)
        check_buffer_distance(a.crs, dist)  # B5：直接调后端也不能绕过单位防护
        return Layer(features=[_feature(_geom(f).buffer(dist), f.get("properties"))
                               for f in a.features if _geom(f) is not None],
                     crs=a.crs, name="%s_buffer" % a.name)
    if kind == "join_location":
        return _join_location(a, b, params.get("predicate", "intersects"),
                              params.get("join_fields") or [],
                              params.get("field_prefix", "b_"))
    if kind == "dissolve":
        geoms = [g for f in a.features if (g := _geom(f)) is not None]
        if not geoms:
            return Layer(features=[], crs=a.crs, name="%s_dissolve" % a.name)
        return Layer(features=[_feature(unary_union(geoms), {"merged_from": len(geoms)})],
                     crs=a.crs, name="%s_dissolve" % a.name)
    if kind == "centroid":
        return Layer(features=[_feature(_geom(f).centroid, f.get("properties"))
                               for f in a.features if _geom(f) is not None],
                     crs=a.crs, name="%s_centroids" % a.name)
    if kind == "reproject":
        # shapely 后端不伪造坐标变换：用 pyproj 若可用，否则显式报错。
        target = params.get("target_crs")
        if not target:
            raise InputError("reproject 必须给 --target-crs")
        if target == a.crs:
            return Layer(features=list(a.features), crs=target, name=a.name)
        try:
            from pyproj import Transformer
            from shapely.ops import transform as shp_transform
        except ImportError:
            raise ResultError(
                "shapely 后端做真实重投影需要 pyproj（pip install pyproj）；"
                "或改用 pyqgis 后端。不会静默返回未变换的坐标。")
        tr = Transformer.from_crs(a.crs, target, always_xy=True)
        feats = []
        for f in a.features:
            g = _geom(f)
            if g is None:
                continue
            feats.append(_feature(shp_transform(tr.transform, g), f.get("properties")))
        return Layer(features=feats, crs=target, name="%s_%s" % (a.name, target.replace(":", "")))
    raise InputError("shapely 后端未实现算子 %s" % op)


def write(layer: Layer, out_path: str) -> str:
    return write_geojson(layer, out_path)
