# -*- coding: utf-8 -*-
"""gisflow —— 把一次成功的桌面 GIS 流程固化为可复用能力。

架构原则：能力放在 AI 之外。
    算子链是常量（registry.py），数据是变量（命令行参数），
    成果由纯 Python 代码产出（backends/），AI 只需选算子与填路径。

双后端：
    shapely —— 零 QGIS 依赖，GeoJSON 输入输出，任何 Python 3.9+ 都能真跑
    pyqgis  —— 可选，生产环境处理 .shp / .gpkg（需 QGIS 自带解释器）
"""
__version__ = "3.5.0"
__all__ = ["run_flow", "Ops", "Doctor", "__version__"]


def run_flow(*args, **kwargs):
    """延迟导入，保证 `import gisflow` 不触发 shapely / qgis 加载失败。"""
    from .engine import run_flow as _run
    return _run(*args, **kwargs)


class _Lazy:
    def __init__(self, path, name):
        self._path, self._name = path, name

    def __call__(self, *a, **k):
        import importlib
        mod = importlib.import_module(self._path)
        return getattr(mod, self._name)(*a, **k)


Ops = _Lazy("gisflow.registry", "OPS")
Doctor = _Lazy("gisflow.doctor", "Doctor")
