# -*- coding: utf-8 -*-
"""失败分流：把异常归类为可判定的退出码，不靠运行时猜。

修复的旧 bug（见 tests/test_legacy_bugs_RED.py::test_E）：
    旧版 CHANNEL_HINTS 含裸短语 "qgis 未"，导致「qgis 未能读取属性表」
    这类结果错误被误判为通道故障（退出码 4），进而触发「禁止重试」误规则。

设计原则：
    1. 显式异常类型优先（GisflowError 子类自带 tag/code）
    2. 短语匹配只用于「没有类型信息」的第三方异常，且必须是精确连接故障串
    3. 通道参数只能把「网络类异常」提升为通道故障，不能把任意异常提升
"""
from typing import Tuple

EXIT_INPUT = 3
EXIT_ENV = 3
EXIT_CHANNEL = 4
EXIT_RESULT = 5


class GisflowError(Exception):
    tag = "RESULT_ERROR"
    code = EXIT_RESULT


class InputError(GisflowError):
    """输入/契约不符：只报具体哪一项，不改流程。"""

    tag = "INPUT_ERROR"
    code = EXIT_INPUT


class ContractError(InputError):
    """契约结构或内容非法。"""


class EnvNotReady(GisflowError):
    """环境未就绪：缺 QGIS 解释器 / 缺依赖，不是 GIS 结果问题。"""

    tag = "ENV_ERROR"
    code = EXIT_ENV


class ChannelError(GisflowError):
    """MCP / QGIS 连接故障：禁止重试、禁止改脚本。"""

    tag = "CHANNEL_ERROR"
    code = EXIT_CHANNEL


class ResultError(GisflowError):
    """结果或断言异常：只诊断，不静默重试。"""

    tag = "RESULT_ERROR"
    code = EXIT_RESULT


# 精确连接故障串：不含裸 "qgis 未" / 裸端口 / 裸 "connection"。
# 每个都能唯一定位到网络层，不会命中「qgis 未能读取属性表」这类结果描述。
CHANNEL_PATTERNS = (
    "connection refused", "connection reset", "connection timed out",
    "econnrefused", "econnreset", "etimedout", "no route to host",
    "name or service not known", "target machine actively refused",
    "winerror 10061", "127.0.0.1:9876", "localhost:9876", "0.0.0.0:9876",
    "broken pipe", "not connected to qgis", "qgis mcp server unavailable",
)

ENV_PATTERNS = (
    "no module named 'qgis'", "no module named 'processing'",
    "no module named 'osgeo'", "no module named 'shapely'",
)


def classify_error(exc: BaseException, channel: str = "cli") -> Tuple[str, int]:
    """返回 (标签, 退出码)。纯函数，无副作用，可单测。"""
    if isinstance(exc, GisflowError):
        return exc.tag, exc.code
    msg = str(exc).lower()
    if isinstance(exc, (ValueError, FileNotFoundError, FileExistsError, KeyError)):
        return "INPUT_ERROR", EXIT_INPUT
    if isinstance(exc, ImportError) or any(p in msg for p in ENV_PATTERNS):
        return "ENV_ERROR", EXIT_ENV
    if any(p in msg for p in CHANNEL_PATTERNS):
        return "CHANNEL_ERROR", EXIT_CHANNEL
    # 仅当确实是网络类异常且走 MCP 通道时才升级；其余一律结果错误。
    if channel == "qgis-mcp" and isinstance(exc, (ConnectionError, TimeoutError)):
        return "CHANNEL_ERROR", EXIT_CHANNEL
    return "RESULT_ERROR", EXIT_RESULT


HINTS = {
    "INPUT_ERROR": "输入/契约不符：只报告具体哪一项，回阶段一补契约或换数据，不修改流程。",
    "ENV_ERROR": "环境未就绪（不是 GIS 结果问题）：缺 QGIS 解释器或依赖。用 shapely 后端可零 QGIS 运行。",
    "CHANNEL_ERROR": "通道故障（MCP/QGIS 连接）：检查 9876 监听与插件 Running；禁止重试、禁止改脚本。",
    "RESULT_ERROR": "结果或断言异常：只诊断、不静默重试；确需变更回阶段一重新固化（版本 +1）。",
}
