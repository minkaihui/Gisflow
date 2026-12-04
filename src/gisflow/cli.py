# -*- coding: utf-8 -*-
"""gisflow 命令行入口：安装后一条命令即可跑，不需要 AI 会 GIS。

子命令：
    doctor   落地自检（第一句永远是它）
    demo     用内置示例数据真实跑通固定流程，产出成果 + 四类证据
    ops      列出已登记算子（流程常量）
    run      换数据只改 3 个路径参数，其余一律不动
    run-log  打印历史 manifest（可审计）
    capture  阶段一固化：从真实 manifest 只追加 FLOWS.md（坑/经验用 lesson 人工写）
    lesson   LESSONS 棘轮淘汰：add/upvote/downvote/drop/edit/list（人显式触发）
"""
import argparse
import os
import sys

from . import __version__
from .engine import FlowArgs, run_flow
from .errors import HINTS, classify_error
from .registry import PREDICATES


def _flow_args(ns) -> FlowArgs:
    return FlowArgs(
        op=ns.op, input_a=ns.input_a, input_b=ns.input_b, output=ns.output,
        input_dir=ns.input_dir, target_crs=ns.target_crs, input_crs=ns.input_crs,
        distance=ns.distance, predicate=ns.predicate, join_fields=ns.join_fields,
        field_prefix=ns.field_prefix, contract=ns.contract, baseline=ns.baseline,
        run_id=ns.run_id, override=ns.override, overwrite=ns.overwrite,
        dry_run=ns.dry_run, channel=ns.channel, backend=ns.backend,
        experience=getattr(ns, "experience", ""))


def add_run_flags(p):
    p.add_argument("--op", required=True, help="算子（必填；gisflow ops 查看全部）")
    p.add_argument("--input-a", help="主数据路径（每次换的就是它）")
    p.add_argument("--input-b", help="叠加/擦除/连接数据路径")
    p.add_argument("--output", required=True, help="成果输出路径")
    p.add_argument("--input-dir", help="批量：目录下每个矢量依次作为 A")
    p.add_argument("--target-crs", default="",
                   help="目标坐标系，如 EPSG:4498（仅 reproject 算子消费；其他算子"
                        "不会自动重投影，A/B CRS 不一致会被直接拦截）")
    p.add_argument("--input-crs", default="", help="输入 CRS 覆盖（GeoJSON 未写 crs 时用）")
    p.add_argument("--distance", type=float, default=500.0,
                   help="缓冲距离，单位跟随数据 CRS：投影坐标系=米，经纬度=度"
                        "（4326 等地理 CRS 下 >1 度会被拦截，防止把米当度）")
    p.add_argument("--predicate", default="intersects",
                   help="空间连接谓词，可选：%s" % ", ".join(PREDICATES))
    p.add_argument("--join-fields", default="", help="要带过来的 B 字段，逗号分隔；留空=全部")
    p.add_argument("--field-prefix", default="b_", help="连接字段前缀")
    p.add_argument("--contract", default="", help="输入契约 JSON")
    p.add_argument("--baseline", default="", help="黄金基线 JSON")
    p.add_argument("--run-id", default="", help="运行标识，默认自动生成")
    p.add_argument("--override", default="", help="显式声明偏离已保存流程，仅记录")
    p.add_argument("--overwrite", action="store_true", help="允许覆盖已存在输出")
    p.add_argument("--dry-run", action="store_true", help="只探查+契约，不执行不落盘")
    p.add_argument("--channel", default="cli", choices=["cli", "qgis-mcp"])
    p.add_argument("--backend", default="shapely", choices=["shapely", "pyqgis"],
                   help="默认 shapely（零 QGIS）；生产 .shp/.gpkg 用 pyqgis")
    p.add_argument("--experience", default="",
                   help="经验账目录；给了则执行前校验账本规避规则锚点仍有效（T3），"
                        "失效则拒绝执行。留空=不校验（旧行为）")


def build_parser():
    p = argparse.ArgumentParser(
        prog="gisflow", description="参数化 GIS 流程：算子固定，数据可变，跨对话/跨 AI 可复用")
    p.add_argument("--version", action="version", version="gisflow " + __version__)
    sub = p.add_subparsers(dest="cmd")

    dp0 = sub.add_parser("doctor", help="一键落地自检（只读）")
    dp0.add_argument("--json", action="store_true", help="机器可读 JSON 输出")
    sub.add_parser("ops", help="列出已登记算子")
    dp = sub.add_parser("demo", help="内置示例数据真实跑通固定流程")
    dp.add_argument("--output", default="data/output/demo/demo_erase.geojson")
    dp.add_argument("--op", default="erase")
    dp.add_argument("--overwrite", action="store_true")
    rp = sub.add_parser("run", help="按已保存流程执行（换数据只改 3 个路径）")
    add_run_flags(rp)
    lp = sub.add_parser("run-log", help="打印历史 manifest")
    lp.add_argument("--dir", default="data/output")
    cp = sub.add_parser("capture",
                        help="阶段一固化：从真实 manifest 抽参数化 FLOW 追加进 FLOWS.md"
                             "（坑与经验须绑证据人工写入，见 lesson 子命令）")
    cp.add_argument("--dir", default="data/output",
                    help="成果目录（扫 manifest*.json，事实只来自这里）")
    cp.add_argument("--experience", default="experience",
                    help="经验账目录（不存在则从随包 seed 初始化）")
    cp.add_argument("--transcript", default="",
                    help="首次对话导出文件；只登记 sha256 指针，不解析内容")
    cp.add_argument("--run-id", default="", help="只固化指定 run_id")
    cp.add_argument("--list", action="store_true",
                    help="只读打印三本账统计，不创建或修改任何文件")
    ls = sub.add_parser("lesson",
                        help="LESSONS 棘轮淘汰：add/upvote/downvote/drop/edit/list（人显式触发，ADR-11）")
    ls.add_argument("--action", required=True,
                    choices=["add", "upvote", "downvote", "drop", "edit", "list"])
    ls.add_argument("--experience", default="experience", help="经验账目录")
    ls.add_argument("--commit", default="", help="候选 ID（同 ID 的多次状态变更视为同一 lineage）")
    ls.add_argument("--skill", default="gisflow")
    ls.add_argument("--dimension", default="")
    ls.add_argument("--note", default="", help="证据栏：测试节点或命令输出，必填")
    ls.add_argument("--eval-mode", default="full_test", choices=["full_test", "dry_run"])
    ls.add_argument("--old", default="-", help="add 时的基线分；upvote/downvote 自动取账本值")
    ls.add_argument("--new", default="", help="实测新分")
    ls.add_argument("--status", default="baseline",
                    choices=["baseline", "keep", "revert", "drop"],
                    help="add/edit 的初始状态；add 禁止 keep（会自报假基线绕过棘轮）")
    return p


def _examples_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "examples"),
                 os.path.join(os.path.dirname(os.path.dirname(here)), "examples")):
        if os.path.isdir(cand):
            return cand
    return ""


def cmd_demo(ns):
    ex = _examples_dir()
    if not ex:
        print("[BLOCK] 未找到 examples/；pip 安装包应随包附带示例数据", file=sys.stderr)
        return 2
    a = os.path.join(ex, "a.geojson")
    b = os.path.join(ex, "b.geojson")
    args = FlowArgs(op=ns.op, input_a=a,
                    input_b=b if ns.op in ("erase", "clip", "intersect", "join-location") else None,
                    output=ns.output, overwrite=ns.overwrite,
                    contract=os.path.join(ex, "contract.json"),
                    baseline=os.path.join(ex, "baseline.json"))
    r = run_flow(args)
    print("\n[DEMO] 成果: %s" % ", ".join(r.outputs))
    print("[DEMO] 证据: PROBE / VERIFY / ASSERT / MANIFEST 均已在上方打印")
    return 0


def cmd_ops(_ns):
    from .registry import OPS
    print("%-16s %-38s %s" % ("算子 --op", "QGIS 算法 ID", "说明"))
    print("-" * 92)
    for k in sorted(OPS):
        print("%-16s %-38s %s" % (k, OPS[k]["alg"], OPS[k]["help"]))
    return 0


def cmd_run_log(ns):
    import json
    root = os.path.abspath(ns.dir)
    found = []
    for base, _dirs, files in os.walk(root):
        for f in files:
            if f.startswith("manifest") and f.endswith(".json"):
                found.append(os.path.join(base, f))
    if not found:
        print("(无历史 manifest) 先跑 gisflow demo")
        return 0
    for p in sorted(found):
        try:
            d = json.load(open(p, "r", encoding="utf-8"))
            print("%s | run_id=%s op=%s count=%s crs=%s" %
                  (os.path.relpath(p, root), d.get("run_id"), d.get("op"),
                   (d.get("verify") or {}).get("count"), (d.get("verify") or {}).get("crs")))
        except Exception as e:
            print("%s | 读取失败: %s" % (p, e))
    return 0


def cmd_capture(ns):
    """阶段一固化：事实来自 manifest，transcript 只登记 sha256 指针。"""
    from .experience import Ledger, KINDS, capture as do_capture
    root = os.path.abspath(ns.experience)
    if ns.list:
        # 只读：绝不创建目录或初始化账本。
        if not os.path.isdir(root):
            print("(无经验账) %s 不存在；先跑 gisflow capture --dir data/output" % root)
            return 0
        led = Ledger(root)
        s = led.stats()
        print("[CAPTURE] 经验账 %s：流程 %d / 坑 %d / 经验 %d"
              % (root, s["flows"], s["mistakes"], s["lessons"]))
        for kind in KINDS:
            for row in led.read_all(kind):
                tag = (row.get("flow_id") or row.get("mistake_id")
                       or row.get("commit") or "?")
                print("  [%s] %s" % (kind, tag))
        return 0
    out = do_capture(os.path.abspath(ns.dir), root,
                     transcript=ns.transcript, run_id=ns.run_id)
    s = Ledger(out["root"]).stats()
    print("[CAPTURE] 扫描 %d 份 manifest，新增流程 %d 条（重复自动跳过）" %
          (out["flows_seen"], out["flows_added"]))
    print("[CAPTURE] 经验账 %s：流程 %d / 坑 %d / 经验 %d" %
          (out["root"], s["flows"], s["mistakes"], s["lessons"]))
    if out["transcript_sha256_16"]:
        print("[CAPTURE] transcript 指纹指针 sha256=%s（仅登记，不解析内容）"
              % out["transcript_sha256_16"])
    print("[OK] 固化完成 -> %s" % out["root"])
    return 0


def cmd_lesson(ns):
    """LESSONS 棘轮淘汰：所有状态变更由人显式触发，禁止 AI 自改自评（ADR-11）。"""
    from .experience import (Ledger, add_lesson, edit_lesson, upvote, downvote,
                             drop, active_lessons)
    root = os.path.abspath(ns.experience)
    led = Ledger(root)
    act = ns.action
    if act == "list":
        active = active_lessons(led)
        allrows = led.read_all("lessons")
        print("[LESSON] 账本 %s：总行 %d / 有效候选 %d"
              % (root, len(allrows), len(active)))
        for r in active:
            print("  [%s] %s  %.1f→%.1f  %s"
                  % (r.get("status"), r.get("commit"),
                     _f(r.get("old_score")), _f(r.get("new_score")),
                     str(r.get("note"))[:50]))
        return 0
    if act == "add":
        row = add_lesson(led, ns.skill, ns.dimension, ns.note, ns.eval_mode,
                         ns.new or "0", status=ns.status, commit=ns.commit,
                         old_score=ns.old)
    elif act == "upvote":
        row = upvote(led, ns.commit, ns.new, ns.note, ns.eval_mode)
    elif act == "downvote":
        row = downvote(led, ns.commit, ns.new, ns.note, ns.eval_mode)
    elif act == "drop":
        row = drop(led, ns.commit, ns.note)
    elif act == "edit":
        row = edit_lesson(led, ns.commit, ns.note, ns.eval_mode, ns.new,
                          dimension=ns.dimension, status=ns.status)
    else:
        raise ValueError("未知 action: %s" % act)
    print("[LESSON] %s -> commit=%s status=%s %.1f→%.1f"
          % (act, row.get("commit"), row.get("status"),
             _f(row.get("old_score")), _f(row.get("new_score"))))
    print("[OK] 已追加（append-only，历史行未改） -> %s" % root)
    return 0


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def main(argv=None):
    p = build_parser()
    ns = p.parse_args(argv)
    if ns.cmd in (None, "", "doctor"):
        from .doctor import main as dmain
        return dmain(["--project", os.getcwd()] + (["--json"] if getattr(ns, "json", False) else []))
    if ns.cmd == "ops":
        return cmd_ops(ns)
    if ns.cmd == "run-log":
        return cmd_run_log(ns)
    if ns.cmd in ("capture", "lesson"):
        try:
            return cmd_capture(ns) if ns.cmd == "capture" else cmd_lesson(ns)
        except Exception as e:
            tag, code = classify_error(e, "cli")
            print("[%s] %s: %s" % (tag, type(e).__name__, e), file=sys.stderr)
            print("[HINT] " + HINTS[tag], file=sys.stderr)
            return code
    try:
        if ns.cmd == "demo":
            return cmd_demo(ns)
        r = run_flow(_flow_args(ns))
        print("\n[OK] run_id=%s 成果=%s" % (r.run_id, ", ".join(r.outputs)))
        return 0
    except Exception as e:
        tag, code = classify_error(e, getattr(ns, "channel", "cli"))
        print("[%s] %s: %s" % (tag, type(e).__name__, e), file=sys.stderr)
        print("[HINT] " + HINTS[tag], file=sys.stderr)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
