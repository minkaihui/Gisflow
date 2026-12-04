# -*- coding: utf-8 -*-
"""gisflow doctor —— 一键落地自检（只读，不修改任何文件）。

与旧版的关键差别：
    旧版检查「环境档案与 F01 是否转正」，未转正一律 NOT_READY，
    导致 clone 下来开箱即用性为零（上一轮 P0 缺点）。
    新版内置可实机运行的示例数据与已登记流程，安装完即 READY；
    QGIS / MCP 属于可选增强，只报 WARN，不阻断核心链路。
"""
import json
import os
import socket
from dataclasses import dataclass, field
from typing import List

from . import __version__


@dataclass
class Report:
    checks: List[dict] = field(default_factory=list)

    def add(self, item, level, ok, detail, action=""):
        self.checks.append({"item": item, "level": level, "ok": bool(ok),
                            "detail": detail, "action": action})

    @property
    def blocks(self):
        return [c for c in self.checks if c["level"] == "BLOCK" and not c["ok"]]

    @property
    def warns(self):
        return [c for c in self.checks if c["level"] == "WARN" and not c["ok"]]

    @property
    def verdict(self):
        return "READY" if not self.blocks else "NOT_READY"

    def to_dict(self):
        return {"verdict": self.verdict, "gisflow_version": __version__,
                "block_count": len(self.blocks), "warn_count": len(self.warns),
                "checks": self.checks}


class Doctor:
    def __init__(self, project: str = ""):
        self.project = os.path.abspath(project or os.getcwd())

    def examine(self) -> Report:
        r = Report()
        r.add("gisflow 版本", "OK", True, __version__)
        # 1. 几何内核
        try:
            import shapely
            r.add("几何内核 shapely", "OK", True, "shapely %s（零 QGIS 依赖）" % shapely.__version__)
        except ImportError as e:
            r.add("几何内核 shapely", "BLOCK", False, "缺失: %s" % e, "pip install shapely>=2.0")
        # 2. 算子注册表
        try:
            from .registry import OPS
            r.add("已登记算子", "OK", True, "%d 个：%s" % (len(OPS), ", ".join(sorted(OPS))))
        except Exception as e:
            r.add("已登记算子", "BLOCK", False, str(e), "检查 src/gisflow/registry.py")
        # 3. 内置示例数据（决定「装完就能跑」）
        ex = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "examples")  # repo/examples
        if not os.path.isdir(ex):
            # 已安装到 site-packages 时示例随包分发在 gisflow/examples
            ex = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")
        for fn in ("a.geojson", "b.geojson", "contract.json", "baseline.json"):
            ok = os.path.exists(os.path.join(ex, fn)) and os.path.getsize(os.path.join(ex, fn)) > 0
            r.add("示例 " + fn, "OK" if ok else "WARN", ok,
                  "存在且非空" if ok else "缺失（仅影响 gisflow demo，不影响自有数据）")
        # 4. 可选 QGIS
        try:
            import importlib.util
            has = importlib.util.find_spec("qgis") is not None
        except Exception:
            has = False
        r.add("PyQGIS（可选）", "OK" if has else "WARN", has,
              "可用，生产 .shp/.gpkg 走 --backend pyqgis" if has else
              "未安装；档 A 零 QGIS 路径不受影响")
        # 5. 可选 MCP 通道
        alive = False
        try:
            s = socket.create_connection(("127.0.0.1", 9876), timeout=0.4)
            s.close()
            alive = True
        except OSError:
            pass
        r.add("QGIS MCP 9876（可选）", "OK" if alive else "WARN", alive,
              "LISTENING" if alive else "未监听；只有档 C 才需要")
        cfg = os.path.join(os.path.expanduser("~"), ".workbuddy", "mcp.json")
        if os.path.exists(cfg):
            try:
                d = json.load(open(cfg, "r", encoding="utf-8"))
                has_qgis = "qgis" in (d.get("mcpServers") or {})
                r.add("mcp.json / qgis", "OK" if has_qgis else "WARN", has_qgis,
                      "已登记 qgis" if has_qgis else "文件存在但无 qgis 条目")
            except Exception as e:
                r.add("mcp.json", "BLOCK", False, "JSON 非法: %s" % e, "修正多逗号/少括号")
        else:
            r.add("mcp.json（可选）", "WARN", False, "不存在；档 A/B 不需要")
        # 6. 输出目录
        od = os.path.join(self.project, "data", "output")
        r.add("输出目录", "OK" if os.path.isdir(od) else "WARN", os.path.isdir(od),
              "存在" if os.path.isdir(od) else "data/output/ 不存在（首次运行自动建）")
        # 7. 经验账（阶段一固化）：缺失只 WARN，不阻断零 QGIS 主链路；
        #    存在则做加载期静态数据校验，坏行会被明确报出（防空转键）。
        exp = os.path.join(self.project, "experience")
        if not os.path.isdir(exp):
            r.add("经验账 experience/（可选）", "WARN", False,
                  "未初始化；跑 python -m gisflow capture --dir data/output 生成三本账")
        else:
            try:
                from .experience import KINDS, Ledger, verify_evidence
                led = Ledger(exp)
                counts = {k: len(led.read_all(k)) for k in KINDS}
                bad = []
                for kind in KINDS:
                    for row in led.read_all(kind):
                        for problem in verify_evidence(row, kind):
                            bad.append("%s: %s" % (kind, problem))
                r.add("经验账 experience/", "OK" if not bad else "WARN", not bad,
                      "可读：流程 %d / 坑 %d / 经验 %d" %
                      (counts["flows"], counts["mistakes"], counts["lessons"])
                      if not bad else "含不合法条目：%s" % "; ".join(bad[:3]))
            except Exception as e:
                r.add("经验账 experience/", "WARN", False, "读取失败: %s" % e)
        return r


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="gisflow 一键落地自检（只读）")
    ap.add_argument("--project", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rep = Doctor(a.project).examine()
    if a.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print("=" * 66)
        print(" gisflow 落地自检   %s" % (a.project or os.getcwd()))
        print("=" * 66)
        for c in rep.checks:
            print(" %-6s %-26s %s" % (
                "OK" if c["ok"] else c["level"], c["item"], c["detail"]))
            if c["action"] and not c["ok"]:
                print("        -> %s" % c["action"])
        print("-" * 66)
        print(" 结论: %s   BLOCK=%d WARN=%d" % (rep.verdict, len(rep.blocks), len(rep.warns)))
        if rep.verdict == "READY":
            print(" 下一步: gisflow demo  （零 QGIS 跑通固定流程，产出真实成果 + 四类证据）")
        print("=" * 66)
    return 0 if not rep.blocks else 1


if __name__ == "__main__":
    raise SystemExit(main())
