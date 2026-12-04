# -*- coding: utf-8 -*-
"""纯函数与几何内核测试：真实调用 + 独立期望值 + 边界/反例。"""
import math
import os

import pytest
from shapely.geometry import shape

from gisflow.backends import base as baseio
from gisflow.backends import shapely_backend as sb
from gisflow.errors import InputError, ResultError

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EX = os.path.join(REPO, "examples")


@pytest.fixture
def a_layer():
    return baseio.read_geojson(os.path.join(EX, "a.geojson"))


@pytest.fixture
def b_layer():
    return baseio.read_geojson(os.path.join(EX, "b.geojson"))


def test_read_geojson_summary(a_layer):
    s = a_layer.summary()
    assert s["count"] == 3 and s["crs"] == "EPSG:4326" and s["geom_type"] == 2
    assert "gb" in s["fields"] and s["extent"] == [0, 0, 10, 9]


def test_erase_area_is_geometrically_correct(a_layer, b_layer):
    """独立期望值：A 面积 16+16+18=50，B 仅与第一个面重叠 4 → 结果 46。"""
    out = sb.execute("erase", a_layer, b_layer, {})
    areas = [shape(f["geometry"]).area for f in out.features]
    assert len(out.features) == 3
    assert math.isclose(sum(areas), 46.0, abs_tol=1e-9)
    assert [round(x, 1) for x in areas] == [12.0, 16.0, 18.0]


def test_clip_keeps_only_overlap(a_layer, b_layer):
    out = sb.execute("clip", a_layer, b_layer, {})
    total = sum(shape(f["geometry"]).area for f in out.features)
    assert math.isclose(total, 4.0, abs_tol=1e-9)  # 仅第一个面与 B 重叠


def test_buffer_expands_area(a_layer):
    out = sb.execute("buffer", a_layer, None, {"distance": 0.5})
    original = sum(shape(f["geometry"]).area for f in a_layer.features)
    buffered = sum(shape(f["geometry"]).area for f in out.features)
    assert buffered > original


def test_buffer_rejects_nonpositive(a_layer):
    with pytest.raises(InputError):
        sb.execute("buffer", a_layer, None, {"distance": 0})


def test_join_location_adds_prefixed_fields(a_layer, b_layer):
    # shapely 的 intersects 边界接触也算相交：本示例 A 的三个面都与 B 的边界相接，
    # 因此全部命中。这是正确 GIS 语义（QGIS native:joinattributesbylocation 同样如此）。
    out = sb.execute("join-location", a_layer, b_layer,
                     {"predicate": "intersects", "join_fields": [], "field_prefix": "b_"})
    assert len(out.features) == 3
    for f in out.features:
        assert f["properties"]["joined_count"] >= 1
        assert f["properties"]["b_plan_id"] == "P-01"


def test_join_location_no_match_keeps_count_zero(a_layer, b_layer):
    """真正不相交的要素必须 joined_count=0 且不带 B 字段。"""
    from gisflow.backends.base import Layer
    far = Layer(features=[a_layer.features[0], {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[50, 50], [52, 50], [52, 52],
                                                         [50, 52], [50, 50]]]},
        "properties": {"gb": 9999, "name": "远区"}}], crs=a_layer.crs)
    out = sb.execute("join-location", far, b_layer,
                     {"predicate": "intersects", "join_fields": [], "field_prefix": "b_"})
    assert out.features[0]["properties"]["joined_count"] >= 1
    last = out.features[1]["properties"]
    assert last["joined_count"] == 0 and "b_plan_id" not in last


def test_dissolve_merges_to_one(a_layer):
    out = sb.execute("dissolve", a_layer, None, {})
    assert len(out.features) == 1
    assert out.features[0]["properties"]["merged_from"] == 3


def test_centroids_returns_points(a_layer):
    out = sb.execute("centroids", a_layer, None, {})
    assert out.geom_type == 0 and len(out.features) == 3


def test_needs_b_enforced(a_layer):
    with pytest.raises(InputError, match="--input-b"):
        sb.execute("erase", a_layer, None, {})


def test_reproject_same_crs_is_noop(a_layer):
    out = sb.execute("reproject", a_layer, None, {"target_crs": "EPSG:4326"})
    assert out.crs == "EPSG:4326" and len(out.features) == 3


def test_reproject_without_target_raises(a_layer):
    with pytest.raises(InputError):
        sb.execute("reproject", a_layer, None, {"target_crs": ""})


def test_write_then_verify_roundtrip(tmp_path, a_layer):
    p = str(tmp_path / "out.geojson")
    sb.write(a_layer, p)
    s = baseio.verify_output(p)
    assert s["count"] == 3 and s["crs"] == "EPSG:4326"


def test_verify_missing_output_raises(tmp_path):
    with pytest.raises(ResultError, match="success 是假的"):
        baseio.verify_output(str(tmp_path / "nope.geojson"))


def test_read_geojson_bad_path_raises():
    with pytest.raises(InputError, match="不存在"):
        baseio.read_geojson("/definitely/not/here.geojson")
