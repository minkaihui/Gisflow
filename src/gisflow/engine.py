# -*- coding: utf-8 -*-
"""编排层：固定流程（常量）+ 变量数据（参数）→ 真实成果 + 四类证据。

两阶段闭环：
    阶段一「记全」：本引擎每步自动留痕（run_log.md / manifest*.json），
                    不依赖 AI 回忆对话窗口。
    阶段二「少动」：流程只读（算子链固定）、契约前置、失败只诊断、
                    禁止静默重试、禁止自动调参。

后端契约（标准化摘要 summary 是唯一交换格式）：
    shapely（默认，零 QGIS）：read_geojson → Layer → execute → write_geojson
    pyqgis（可选，.shp/.gpkg）：QgsVectorLayer → probe → processing.run
    两条路径都产出 {"crs","count","fields","geom_type","extent"}，
    所以契约 / 断言 / 证据链完全不区分后端。
"""
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import __version__
from .backends import base as baseio
from .backends import shapely_backend
from .contract import (check_contract, load_contract, resolve_layer_contract)
from .crs import check_buffer_distance, same_crs
from .errors import ContractError, InputError
from .evidence import (append_run_log, assert_invariants, file_sha256,
                       load_baseline, log, make_run_id, probe_in, verify_out,
                       write_manifest)
from .registry import PREDICATES, get_op

PLACEHOLDER_TOKENS = ("<", ">", "【", "待填")
VECTOR_EXT = (".geojson", ".json", ".shp", ".gpkg")


@dataclass
class FlowArgs:
    op: str
    input_a: Optional[str] = None
    input_b: Optional[str] = None
    output: str = ""
    input_dir: Optional[str] = None
    target_crs: str = ""
    input_crs: str = ""
    distance: float = 500.0
    predicate: str = "intersects"
    join_fields: str = ""
    field_prefix: str = "b_"
    contract: str = ""
    baseline: str = ""
    run_id: str = ""
    override: str = ""
    overwrite: bool = False
    dry_run: bool = False
    channel: str = "cli"
    backend: str = "shapely"   # shapely | pyqgis
    experience: str = ""       # 经验账根路径；非空则执行前校验 gate 锚点（T3）
    quiet: bool = False
    extra: Dict = field(default_factory=dict)


@dataclass
class FlowResult:
    run_id: str
    outputs: List[str]
    evidence: Dict
    dry_run: bool = False


def _gate(args: FlowArgs):
    """代码级门禁：路径里仍是模板占位符就拦下，防止模板态硬跑。

    T3：给了 --experience 时，执行前额外校验经验账的规避规则锚点仍可解析。
    账本有效 → 零行为变化；账本失效（gate 空转）→ ContractError 拒绝执行。
    ADR-11 边界：只校验账本完整性，不按账本改算子、不调用 gate 函数改行为。
    """
    for label, val in (("--input-a", args.input_a), ("--input-b", args.input_b),
                       ("--output", args.output), ("--input-dir", args.input_dir),
                       ("--target-crs", args.target_crs), ("--contract", args.contract),
                       ("--baseline", args.baseline)):
        if val and any(tok in str(val) for tok in PLACEHOLDER_TOKENS):
            raise InputError("[GATE] %s 仍是占位符 %r；先填真实路径再跑" % (label, val))
    if getattr(args, "experience", ""):
        from .experience import verify_ledger_gates
        broken = verify_ledger_gates(args.experience)
        if broken:
            raise ContractError(
                "经验账规避规则已失效，拒绝执行（防止空转规则制造\"下次不会踩\"的假象）：\n  - %s\n"
                "回阶段一重新固化：修正 gate 锚点或删掉失效条目后重跑 capture。"
                % "\n  - ".join(broken))


def _inputs(args: FlowArgs) -> Tuple[List[str], bool]:
    if args.input_dir and args.input_a:
        raise InputError("--input-a 与 --input-dir 不能同时给")
    if args.input_dir:
        if not os.path.isdir(args.input_dir):
            raise InputError("批量目录不存在: %s" % args.input_dir)
        files = [os.path.join(args.input_dir, x) for x in sorted(os.listdir(args.input_dir))
                 if x.lower().endswith(VECTOR_EXT) and not x.startswith("manifest")]
        if not files:
            raise InputError("批量目录没有矢量文件 %s: %s" % (VECTOR_EXT, args.input_dir))
        if os.path.abspath(args.input_dir) == os.path.abspath(args.output):
            raise InputError("--input-dir 与 --output 不能是同一目录（成果会污染输入）")
        return files, True
    if not args.input_a:
        raise InputError("必须给 --input-a，或用 --input-dir 批量")
    return [args.input_a], False


def _out_path(args: FlowArgs, src: str, run_id: str, batch: bool, index: int) -> str:
    if not batch:
        return os.path.abspath(args.output)
    folder = os.path.join(os.path.abspath(args.output), run_id)
    stem = os.path.splitext(os.path.basename(src))[0]
    return os.path.join(folder, "%02d_%s_%s.geojson" % (index, stem, args.op))


def _preflight_semantics(spec: Dict, sa: Dict, sb: Optional[Dict], args: FlowArgs):
    """执行前的语义门禁（B1/B5/B6）：把 GIS 静默错误挡在几何运算之前。

    这三项过去都被「传递却不使用」或「掉进底层 getattr」放过了：
      B1 A/B CRS 不一致却直接拿裸坐标做布尔运算，成果错误但证据全绿；
      B5 经纬度 CRS 下把 500 米当成 500 度；
      B6 --predicate 拼错时报底层 TypeError，PREDICATES 常量形同虚设。
    --target-crs 不再是「自动重投影」的空头承诺：只有 reproject 算子消费它。
    """
    if spec["needs_b"] and sb is not None:
        ca, cb = sa.get("crs"), sb.get("crs")
        if ca and cb and not same_crs(ca, cb):
            raise ContractError(
                "A/B CRS 不一致（A=%s，B=%s），拒绝执行：两个不同坐标系的裸坐标"
                "不能直接做几何运算。请先用 reproject 算子把两者统一到同一坐标系，"
                "或给 --input-crs 写明真实 CRS。本工具不会自动重投影。" % (ca, cb))
    if args.op == "join-location" and args.predicate not in PREDICATES:
        raise InputError("不支持的空间连接谓词 %r；可用谓词：%s"
                         % (args.predicate, ", ".join(PREDICATES)))
    if args.op == "buffer":
        check_buffer_distance(sa.get("crs"), args.distance)


def run_flow(args: FlowArgs) -> FlowResult:
    """执行固定流程。所有失败由异常携带 tag/code，交给 CLI 分流。"""
    t0 = time.time()
    _gate(args)
    spec = get_op(args.op)
    contract = load_contract(args.contract)
    baseline = load_baseline(args.baseline)
    run_id = args.run_id or make_run_id(args.op)
    if args.override:
        log("WARN", "本次声明偏离已保存流程：%s（仅记录，不改脚本）" % args.override)

    files, batch = _inputs(args)
    if spec["needs_b"] and not args.input_b:
        raise InputError("算子 %s 需要 --input-b" % args.op)
    for label, p in (("A", args.input_a), ("B", args.input_b)):
        if p and not os.path.exists(p):
            raise InputError("[%s] 输入不存在: %s" % (label, p))

    # ★ 修 Bug A：显式解析层契约，顶层键拼错立即抛错，不再静默跳过
    ca = resolve_layer_contract(contract, "A")
    cb = resolve_layer_contract(contract, "B")
    if contract and not (ca or cb):
        log("WARN", "契约为空对象，未启用任何输入校验")

    use_pq = args.backend == "pyqgis"
    backend = shapely_backend
    pq = None
    if use_pq:
        from .backends.pyqgis_backend import PyQgisBackend
        pq = PyQgisBackend()
        # 初始化刻意放在 try 之外：缺 QGIS 时直接抛 EnvNotReady(→ ENV_ERROR/3)，
        # 绝不能让 finally 去 __exit__ 一个尚未初始化的对象而掩盖原始异常。
        pq.__enter__()
        backend = pq
        log("RUN", "PyQGIS %s（生产路径）" % pq.qgis_version)

    def probe_layer(path: str, label: str) -> Tuple[Dict, object]:
        """按后端探查输入。PyQGIS 用 QgsVectorLayer，不碰 json.load。"""
        if use_pq:
            summary = probe_in(backend.probe(backend.load(path)), label)
            return summary, None
        layer = baseio.read_geojson(path, args.input_crs)
        return probe_in(layer.summary(), label), layer

    try:
        # B 只加载一次（批量时复用）
        lb = None
        sb = None
        if args.input_b:
            sb, lb = probe_layer(args.input_b, "B")
            if cb:
                checked = check_contract(sb, cb, "B", warn=lambda m: log("WARN", m))
                log("CONTRACT", "B 通过（%s）" % (", ".join(checked) or "无显式项"))

        outputs = []
        for index, src in enumerate(files, 1):
            if not os.path.exists(src):
                raise InputError("[A] 输入不存在: %s" % src)
            out_path = _out_path(args, src, run_id, batch, index)
            if not args.dry_run and os.path.exists(out_path) and not args.overwrite:
                raise FileExistsError("输出已存在，拒绝覆盖以防冲掉历史成果: %s"
                                      "（加 --overwrite 才覆盖）" % out_path)
            log("RUN_ID", "%s  第 %d/%d 批 -> %s" % (run_id, index, len(files), out_path))

            sa, la = probe_layer(src, "A")
            if ca:
                checked = check_contract(sa, ca, "A", warn=lambda m: log("WARN", m))
                log("CONTRACT", "A 通过（%s）" % (", ".join(checked) or "无显式项"))
            else:
                log("CONTRACT", "A 未提供契约，跳过（建议补 --contract）")

            # ★ 执行前语义门禁：CRS 一致性 / 缓冲单位 / 谓词白名单
            _preflight_semantics(spec, sa, sb, args)

            if args.dry_run:
                log("DRY-RUN", "契约通过，未执行算子、未建目录、未写任何成果（计划输出 %s）" % out_path)
                outputs.append(out_path)
                continue

            params = {"distance": args.distance, "predicate": args.predicate,
                      "join_fields": [x.strip() for x in args.join_fields.split(",") if x.strip()],
                      "field_prefix": args.field_prefix, "target_crs": args.target_crs}
            log("RUN", "%s  (%s)" % (spec["alg"], args.op))
            if use_pq:
                p = backend.make_params(args.op, src, args.input_b, out_path, params)
                final = backend.run(args.op, p)
                sout = verify_out(backend.probe(backend.load(final)), final,
                                  args.target_crs)
            else:
                result_layer = backend.execute(args.op, la, lb, params)
                backend.write(result_layer, out_path)
                final = out_path
                sout = verify_out(baseio.verify_output(final), final, args.target_crs)

            assert_invariants(sout, sa, baseline, final, warn=lambda m: log("WARN", m))

            meta = {
                "run_id": run_id, "batch": "%d/%d" % (index, len(files)),
                "flow_version": "v3", "gisflow_version": __version__,
                "channel": args.channel, "backend": args.backend,
                "op": args.op, "alg": spec["alg"], "target_crs": args.target_crs or sa.get("crs"),
                "input_a": src, "input_a_sha256_16": file_sha256(src),
                "input_b": args.input_b,
                "input_b_sha256_16": file_sha256(args.input_b) if args.input_b else None,
                "probe_a": {"crs": sa.get("crs"), "count": sa.get("count")},
                "probe_b": {"crs": sb.get("crs"), "count": sb.get("count")} if sb else None,
                "params": {k: str(v) for k, v in params.items()},
                "override": args.override or "(无，严格按已保存流程)",
                "output": final,
                "output_sha256_16": file_sha256(final),
                "verify": {"count": sout.get("count"), "crs": sout.get("crs"),
                           "fields": sout.get("fields"),
                           "empty_geom_count": sout.get("empty_geom_count")},
                "assert": "PASS",
                "elapsed_sec": round(time.time() - t0, 1),
            }
            write_manifest(final, meta, batch_tag=("%02d" % index) if batch else "")
            append_run_log(os.path.dirname(os.path.abspath(final)),
                           ["", "## %s 第 %d/%d 批" % (run_id, index, len(files)),
                            "- op=%s backend=%s channel=%s" % (args.op, args.backend, args.channel),
                            "- input_a=%s" % src, "- input_b=%s" % (args.input_b or "无"),
                            "- PROBE A: CRS=%s count=%d" % (sa.get("crs"), sa.get("count") or 0),
                            "- VERIFY: count=%d crs=%s" % (sout.get("count") or 0, sout.get("crs")),
                            "- ASSERT: PASS", "- MANIFEST: run_id=%s" % run_id],
                           dry_run=args.dry_run)
            log("OK", "完成 -> %s" % final)
            outputs.append(final)

        return FlowResult(run_id=run_id, outputs=outputs,
                          evidence={"probe": True, "verify": not args.dry_run,
                                    "assert": not args.dry_run, "manifest": not args.dry_run},
                          dry_run=args.dry_run)
    finally:
        if pq is not None:
            pq.__exit__(None, None, None)
