# -*- coding: utf-8 -*-
"""CRS 语义工具 —— 把「坐标系」从字符串提升为可判定的语义。

修 B1/B5 时新增。此前 target_crs 跨 4 个模块被传递却从未用于坐标变换，
契约甚至承诺「自动临时重投影」（实际没实现），导致 CRS 错位时静默出错。
本模块只做三件可机器判定的事：归一写法、判定是否经纬度坐标系、
拦截「把米当度」的缓冲距离。不引入 pyproj，绝不伪造坐标变换。
"""
import re

# 以「度」为单位的常用地理坐标系（非穷举；未知 CRS 不自动判定为地理）。
GEOGRAPHIC_KEYS = {
    "EPSG:4326",   # WGS 84
    "EPSG:4490",   # CGCS2000
    "EPSG:4498",   # CGCS2000 / GK CM 117E 附近常见的地理码
    "EPSG:4214",   # Beijing 1954
    "EPSG:4269",   # NAD83
    "EPSG:4267",   # NAD27
    "EPSG:4258",   # ETRS89
    "EPSG:4283",   # GDA94
    "EPSG:4322",   # WGS 72
    "EPSG:4610",   # Xian 1980
    "OGC:CRS84", "CRS84",
}

# 经纬度坐标系下允许的缓冲距离上限（单位：度）。1 度 ≈ 111 公里，
# 超过它基本可以断定用户把「米」当成了「度」。
MAX_GEOGRAPHIC_DISTANCE = 1.0


def crs_key(crs: str) -> str:
    """归一 CRS 写法，避免把 EPSG:4326 / epsg:4326 / urn:...EPSG::4326 误判为不同。

    只归一 EPSG 数字码的写法差异；不合并 CRS84 与 EPSG:4326（轴序不同，
    合并会造成另一次静默错误）。未知写法原样返回大写去空格形式。
    """
    s = (crs or "").strip().upper().replace(" ", "")
    m = re.search(r"EPSG:{1,2}(\d+)", s)
    return "EPSG:" + m.group(1) if m else s


def is_geographic(crs: str) -> bool:
    """是否为经纬度（单位=度）坐标系。"""
    return crs_key(crs) in GEOGRAPHIC_KEYS


def same_crs(a: str, b: str) -> bool:
    """A/B 是否可安全直接做几何运算（只允许写法差异，不允许不同坐标系）。"""
    ka, kb = crs_key(a), crs_key(b)
    if not ka or not kb:
        return True  # 缺 CRS 由 PROBE/契约负责，这里不重复拦
    return ka == kb


def check_buffer_distance(crs: str, distance: float):
    """地理坐标系下拦截疑似「米当度」的距离。违反抛 InputError。"""
    from .errors import InputError

    if is_geographic(crs) and float(distance) > MAX_GEOGRAPHIC_DISTANCE:
        raise InputError(
            "疑似把米当度：%s 是经纬度坐标系，缓冲距离 %.1f 的单位是「度」"
            "（1 度约 111 公里），不会产生你要的 %.1f 米缓冲区。"
            "请先用 reproject 算子把数据转到投影坐标系（如 EPSG:3857），"
            "或显式给一个小于 %.1f 度的距离。本工具不会自动投影。"
            % (crs, distance, distance, MAX_GEOGRAPHIC_DISTANCE))
