# -*- coding: utf-8 -*-
"""四类证据与不变量断言：把「AI 说成功」变成机器可判。

PROBE   输入探查（CRS/要素数/字段/范围）
VERIFY  输出复核（文件真存在、可解析、要素数、CRS）
ASSERT  黄金基线断言（要素数>0 / 精确要素数 baseline_count / CRS / bbox /
        空几何 no_empty_geom / 字段名长度）——每个声明的键都必须真断言
MANIFEST 逐次留档（run_id、参数、输入/输出 sha256、脚本版本、耗时，不覆盖）
"""
import hashlib
import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional

from .crs import same_crs
from .errors import ContractError, ResultError

KNOWN_BASELINE_KEYS = {"expected_crs", "expect_crs", "max_field_len",
                       "no_empty_geom", "bbox_within_a", "baseline_count",
                       "min_count", "max_count"}


def log(tag: str, msg: str):
    print("[%s] %s" % (tag, msg), flush=True)


def load_baseline(path: str) -> Dict:
    if not path:
        return {}
    if not os.path.exists(path):
        raise ContractError("基线文件不存在: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except json.JSONDecodeError as e:
        raise ContractError("基线 JSON 非法: %s" % e)
    if not isinstance(d, dict):
        raise ContractError("基线顶层必须是对象")
    return d


def probe_in(summary: Dict, label: str) -> Dict:
    log("PROBE", "%s: CRS=%s 要素数=%d 字段数=%d 前12字段=%s"
        % (label, summary.get("crs") or "(无 CRS)", summary.get("count", 0),
           len(summary.get("fields") or []), ", ".join((summary.get("fields") or [])[:12])))
    return summary


def verify_out(summary: Dict, out_path: str, expect_crs: str = "") -> Dict:
    if summary.get("count", 0) == 0:
        log("WARN", "要素数为 0！多半是 CRS 不一致或谓词选错，别当成成功")
    if expect_crs and summary.get("crs") and not same_crs(summary["crs"], expect_crs):
        log("WARN", "输出 CRS=%s 与 --target-crs 声明的 %s 不一致；本工具不会自动重投影，"
            "如需坐标变换请先单独跑 reproject 算子" % (summary["crs"], expect_crs))
    log("VERIFY", "输出: CRS=%s 要素数=%d 文件=%s"
        % (summary.get("crs"), summary.get("count", 0), out_path))
    return summary


def assert_invariants(out: Dict, ref: Optional[Dict], baseline: Dict,
                      out_path: str, warn=None) -> List[str]:
    """执行后不变量断言。空基线 = 只做默认最小检查（要素数>0）。"""
    warn = warn or (lambda m: None)
    unknown = {k for k in baseline if not k.startswith("_")} - KNOWN_BASELINE_KEYS
    if unknown:
        warn("基线含未知键 %s（会被忽略，检查是否拼错）" % sorted(unknown))
    probs, checked = [], []

    n = out.get("count", 0)
    if n <= 0:
        probs.append("要素数为 0")
    else:
        checked.append("count>0")
    if "min_count" in baseline and n < int(baseline["min_count"]):
        probs.append("要素数 %d 低于下限 %s" % (n, baseline["min_count"]))
    if "max_count" in baseline and n > int(baseline["max_count"]):
        probs.append("要素数 %d 超过上限 %s" % (n, baseline["max_count"]))

    # B2：这两个键此前只在 KNOWN_BASELINE_KEYS 里声明过，函数体从未实现，
    # 连「未知键」告警都不会触发，属于静默空转。现在声明即生效。
    if "baseline_count" in baseline:
        want_n = int(baseline["baseline_count"])
        if n != want_n:
            probs.append("要素数 %d 与基线 baseline_count=%d 不符" % (n, want_n))
        else:
            checked.append("baseline_count")

    if baseline.get("no_empty_geom"):
        n_empty = out.get("empty_geom_count")
        if n_empty is None:
            warn("基线声明 no_empty_geom，但输出摘要未提供 empty_geom_count，"
                 "本后端无法机器判定，该项未验证（不是通过）")
        elif n_empty > 0:
            probs.append("成果含 %d 个空几何，违反基线 no_empty_geom" % n_empty)
        else:
            checked.append("no_empty_geom")

    want_crs = baseline.get("expected_crs") or baseline.get("expect_crs")
    if want_crs:
        allow = [want_crs] if isinstance(want_crs, str) else list(want_crs)
        if out.get("crs") and out["crs"] not in allow:
            probs.append("CRS 不符：期望 %s 实际 %s" % (allow, out["crs"]))
        else:
            checked.append("crs")

    if out_path.lower().endswith(".shp"):
        max_len = int(baseline.get("max_field_len", 10))
        longs = [f for f in (out.get("fields") or []) if len(f) > max_len]
        if longs:
            probs.append("shapefile 字段名可能已截断(>%d)：%s" % (max_len, ", ".join(longs[:5])))
        else:
            checked.append("field_len")

    if baseline.get("bbox_within_a") and ref:
        if ref.get("crs") != out.get("crs"):
            warn("bbox 断言跳过：参照层(%s)与输出(%s) CRS 不同，跨 CRS 比较无意义"
                 % (ref.get("crs"), out.get("crs")))
        elif ref.get("extent") and out.get("extent"):
            a, b = ref["extent"], out["extent"]
            eps = 1e-9
            if not (a[0] - eps <= b[0] and b[2] <= a[2] + eps
                    and a[1] - eps <= b[1] and b[3] <= a[3] + eps):
                probs.append("结果 bbox 超出输入 A 范围（多半是投影/谓词选错）")
            else:
                checked.append("bbox_within_a")

    if probs:
        for p in probs:
            log("ASSERT", "不通过：%s" % p)
        raise ResultError("不变量断言失败，成果不可交付：%s" % "; ".join(probs))
    log("ASSERT", "通过：%s（要素数=%d CRS=%s）"
        % (", ".join(checked) or "默认", n, out.get("crs")))
    return checked


def file_sha256(path: str, n: int = 16) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def make_run_id(op: str) -> str:
    return "%s_%s" % (datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3], op)


def _unique_manifest_path(folder: str, name: str) -> str:
    """同名回执自动加 _02 / _03 后缀，绝不覆盖历史（B3）。"""
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(name)
    for i in range(2, 100):
        cand = os.path.join(folder, "%s_%02d%s" % (stem, i, ext))
        if not os.path.exists(cand):
            return cand
    raise ResultError("同目录 manifest 同名过多，拒绝继续留档: %s" % name)


def write_manifest(out_path: str, meta: Dict, batch_tag: str = "") -> str:
    """成果同目录留档：每次运行一份，带 run_id 与输出名，绝不互相覆盖。

    B3 修复：旧版非批量恒用固定名 manifest.json，同目录跑两次只剩最后一次，
    ADR-3「逐次留档」在最常见的反复出成果场景下失效。批量沿用 manifest_NN.json。
    run-log 遍历 manifest*.json，天然兼容。
    """
    folder = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(folder, exist_ok=True)
    if batch_tag:
        name = "manifest_%s.json" % batch_tag
    else:
        stem = os.path.splitext(os.path.basename(out_path))[0]
        rid = re.sub(r"[^0-9A-Za-z_.-]", "_", str(meta["run_id"]))
        name = "manifest_%s_%s.json" % (stem, rid)
    path = _unique_manifest_path(folder, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    log("MANIFEST", "已写 %s（run_id=%s）" % (path, meta["run_id"]))
    return path


def append_run_log(folder: str, lines: List[str], dry_run: bool = False):
    """逐步留痕；dry-run 全程不落盘（含不写日志）。"""
    if dry_run:
        return
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "run_log.md"), "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
