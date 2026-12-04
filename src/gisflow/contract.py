# -*- coding: utf-8 -*-
"""输入契约：执行前逐项校验，杜绝「键写错 → 校验被静默跳过」。

修复的旧 bug：
  A（Critical）：旧 run() 用 `contract.get("A") or ... or {}` 取层契约，
      顶层键从 "A" 拼成 "a" 时拿到 {}，check_contract 打印「未提供契约，跳过」，
      几何类型/必需字段/CRS 全部不校验，契约形同虚设。
      → 现在 resolve_layer_contract() 显式校验顶层结构，拼错直接抛 ContractError。
  J：旧版 expected_crs 文档称「允许的输入 CRS 白名单」却只支持单字符串，
      传列表时 `"input_crs_allow=" + want_crs` 直接 TypeError 崩溃，
      且拿 str 与 list 比较永远不等 → 假 WARN。
      → 现在 normalize_crs() 统一成列表，成员判断。
"""
import json
import os
from typing import Dict, List, Union

from .crs import crs_key
from .errors import ContractError

KNOWN_TOP_KEYS = {"A", "B", "input_a", "input_b"}
KNOWN_LAYER_KEYS = {"geom_type", "required_fields", "expected_crs", "expect_crs"}
GEOM_TYPES = {"point": 0, "line": 1, "polygon": 2}


def load_contract(path: str) -> Dict:
    """读契约 JSON；文件不存在 / 非法 JSON 直接报错，不静默跳过。"""
    if not path:
        return {}
    if not os.path.exists(path):
        raise ContractError("契约文件不存在: %s" % path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ContractError("契约 JSON 非法: %s" % e)
    if not isinstance(data, dict):
        raise ContractError("契约顶层必须是对象，实际 %s" % type(data).__name__)
    return data


def normalize_crs(value: Union[str, list, tuple, None]) -> List[str]:
    """把 CRS 白名单统一成字符串列表。支持单值或多值，杜绝类型崩溃。"""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v]
    return [str(value)]


def resolve_layer_contract(contract: Dict, layer_key: str) -> Dict:
    """从整体契约中取出某一层的子契约；结构非法必须显式报错。

    合法结构：
        分层：{"A": {...}, "B": {...}}  或 {"input_a": {...}, "input_b": {...}}
        扁平：{"geom_type": ...}  —— 视为该层通用契约
    非法：非空但既无分层键也无层键（典型：把 "A" 拼成 "a"）→ ContractError
    """
    if not contract:
        return {}
    keys = {k for k in contract if not k.startswith("_")}
    aliases = {"A": ("A", "input_a"), "B": ("B", "input_b")}[layer_key]
    for alias in aliases:
        if alias in contract:
            sub = contract[alias]
            if not isinstance(sub, dict):
                raise ContractError("契约 %s 必须是对象，实际 %s"
                                    % (alias, type(sub).__name__))
            return sub
    # 扁平契约：整份就是层契约
    if keys & KNOWN_LAYER_KEYS:
        return contract
    # 合法的分层契约但只写了另一侧（如仅 A 没写 B）：本层无契约，返回空。
    # 旧版在此误报「顶层键非法」，是修 Bug A 时引入的回归，实测由
    # tests/test_engine.py::test_e2e_contract_blocks_missing_field 抓到。
    if keys and keys <= KNOWN_TOP_KEYS:
        return {}
    # 顶层含陌生键 —— 极可能是 A/B 拼写错误，绝不静默跳过
    unknown = sorted(keys - KNOWN_TOP_KEYS - KNOWN_LAYER_KEYS)
    raise ContractError(
        "契约顶层键非法 %s；合法分层键为 %s（或扁平层键 %s）。"
        "若本意是写 A/B，请检查大小写拼写。契约校验不会静默跳过。"
        % (unknown or sorted(keys), sorted(KNOWN_TOP_KEYS), sorted(KNOWN_LAYER_KEYS))
    )


def check_contract(summary: Dict, layer_contract: Dict, label: str,
                   warn=None) -> List[str]:
    """校验一层输入。summary 是后端产出的标准化摘要。

    summary: {"crs": str, "count": int, "fields": [str], "geom_type": int}
    返回已校验项列表；不符抛 ContractError。

    B1：CRS 白名单不符一律拒绝执行。旧版在此只 WARN 并假称会自动变换坐标系，
    现在把责任收回到「执行前拦截」：要么先跑 reproject 算子，要么改契约。
    B4：契约声明了 geom_type 而该层几何类型识别不出时，绝不打印「通过」。
    """
    warn = warn or (lambda m: None)
    if not layer_contract:
        return []
    unknown = {k for k in layer_contract if not k.startswith("_")} - KNOWN_LAYER_KEYS
    if unknown:
        warn("%s 契约含未知键 %s（会被忽略，检查是否拼错）" % (label, sorted(unknown)))
    checked = []

    want = str(layer_contract.get("geom_type") or "").lower()
    if want:
        if want not in GEOM_TYPES:
            raise ContractError("%s geom_type 非法：%s，可选 %s"
                                % (label, want, sorted(GEOM_TYPES)))
        actual = summary.get("geom_type")
        if actual is None:
            raise ContractError(
                "%s 几何类型无法识别（混合类型 / GeometryCollection / 无几何），"
                "拒绝按 %s 契约执行；请先清洗数据或改写契约" % (label, want))
        if actual != GEOM_TYPES[want]:
            raise ContractError("%s 几何类型不符：期望 %s，实际 type=%s"
                                % (label, want, actual))
        checked.append("geom=" + want)

    need = layer_contract.get("required_fields") or []
    if not isinstance(need, (list, tuple)):
        raise ContractError("%s required_fields 必须是列表" % label)
    have = set(summary.get("fields") or [])
    missing = [x for x in need if x not in have]
    if missing:
        raise ContractError("%s 缺少必需字段：%s" % (label, ", ".join(missing)))
    if need:
        checked.append("fields=%d" % len(need))

    if layer_contract.get("expect_crs") and not layer_contract.get("expected_crs"):
        warn("%s 用了旧键 expect_crs，建议统一为 expected_crs" % label)
    allow = normalize_crs(layer_contract.get("expected_crs")
                          or layer_contract.get("expect_crs"))
    got = summary.get("crs")
    if allow:
        allowed = [crs_key(x) for x in allow]
        if got and crs_key(got) not in allowed:
            raise ContractError(
                "%s 输入 CRS=%s 不在契约白名单 %s；拒绝执行。"
                "请先用 reproject 算子统一坐标系，或修正契约 expected_crs。"
                "本工具不会自动重投影。" % (label, got, allow))
        checked.append("input_crs_allow=%s" % ",".join(allow))
    return checked
