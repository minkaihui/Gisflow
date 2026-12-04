# -*- coding: utf-8 -*-
"""算子注册表：流程是常量，数据是变量。

新增一个流程只需在 OPS 加一条 + 在后端实现对应方法，不动编排层。
所有算子都声明 needs_b（是否需要第二输入），由编排层统一校验。
"""
from typing import Dict

OPS: Dict[str, Dict] = {
    "erase":         {"alg": "native:difference",                "needs_b": True,
                      "shapely": "difference", "help": "擦除：A 中扣掉与 B 重叠的部分"},
    "clip":          {"alg": "native:clip",                     "needs_b": True,
                      "shapely": "intersection", "help": "裁剪：只保留 A 落在 B 内的部分"},
    "intersect":     {"alg": "native:intersection",              "needs_b": True,
                      "shapely": "intersection", "help": "相交：A 与 B 的重叠部分"},
    "join-location": {"alg": "native:joinattributesbylocation", "needs_b": True,
                      "shapely": "join_location", "help": "空间连接：按位置把 B 属性挂到 A"},
    "buffer":        {"alg": "native:buffer",                   "needs_b": False,
                      "shapely": "buffer", "help": "缓冲：按 --distance 生成缓冲区"},
    "reproject":     {"alg": "native:reprojectlayer",            "needs_b": False,
                      "shapely": "reproject", "help": "重投影：把 A 转到 --target-crs"},
    "dissolve":      {"alg": "native:dissolve",                  "needs_b": False,
                      "shapely": "dissolve", "help": "融合：把所有要素合并为一个"},
    "centroids":     {"alg": "native:centroids",                 "needs_b": False,
                      "shapely": "centroid", "help": "质心：面/线转点"},
}

# 空间连接谓词：shapely 方法名。索引由 QGIS 后端按本机枚举动态解析（见 pyqgis_backend）。
PREDICATES = ("intersects", "contains", "within", "touches", "overlaps", "crosses", "equals")
DEFAULT_PREDICATE = "intersects"


def get_op(name: str) -> Dict:
    if name not in OPS:
        from .errors import InputError
        raise InputError("未登记的算子 %r；可用：%s" % (name, ", ".join(sorted(OPS))))
    return OPS[name]
