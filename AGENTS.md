# AGENTS.md — 本机 GIS 流程复用（跨 AI 唯一真源）

> 任何在本项目目录工作的 AI（Claude Code / Cursor / Gemini CLI / CodeBuddy / WorkBuddy / 其他）先读本文件。
> 本文件随仓库走，不依赖平台记忆、不依赖某个 AI 的对话历史。
> 副本 `CLAUDE.md` / `GEMINI.md` / `.cursorrules` 与本文件字节一致；改一处须同步四处，CI 会校验。

## 0. 这个项目解决什么

用户在本机桌面 GIS（QGIS）里让 AI 成功处理过一批矢量数据；换新对话或换 AI 后，AI 找不到软件、不知道解释器路径、记不住算法参数与坐标系，成果无法复现。本仓库把「那次成功的流程」从 AI 记忆里搬出来，变成可执行的 CLI 与随项目走的纯文本说明。

## 1. 核心不变量

- **流程是常量**：算子链、参数口径、坐标系、验证口径固定在 `src/gisflow/registry.py` 与契约/基线 JSON 里。
- **变量只有四个**：对话窗口、AI 客户端、输入数据、输出成果路径。
- **换数据只改三个路径值**：`--input-a` / `--input-b` / `--output`。
- **能力在 AI 之外**：`python -m gisflow ...` 是干活主体；AI 只负责选命令、填真实路径、读证据。

## 2. 每次开工第一句

```bash
python -m gisflow doctor
```

输出 `READY BLOCK=0` 才能继续。`NOT_READY` 时按 BLOCK 顺序处理，禁止绕过。`WARN` 不阻断，须逐条列明。

## 3. 三条命令

```bash
# ① 先探查：只校验输入契约，不执行算子、不落盘
python -m gisflow run --op erase --input-a <A> --input-b <B> --output <成果> \
  --contract <契约> --baseline <基线> --dry-run

# ② 正式执行：换数据只改 <A> <B> <成果> 三个值，其余一律不动
python -m gisflow run --op erase --input-a <A> --input-b <B> --output <成果> \
  --contract <契约> --baseline <基线>

# ③ 审计：打印历史 manifest
python -m gisflow run-log --dir data/output

# ④ 阶段一固化（v3.2）：把这次成功变成下次可复用的经验账，由人显式触发
python -m gisflow capture --dir data/output --experience experience/
python -m gisflow capture --list          # 只读打印三本账，不改动任何文件
```

尖括号必须替换成真实路径；`_gate` 会拦下未替换的占位符。`python -m gisflow` 与 `gisflow` 等价，前者不依赖 PATH。

**经验账 `experience/`（阶段一真源，随仓库走、跨 AI 可读）**：`FLOWS.md` 参数化可复用流程、
`MISTAKES.md` 失败模式与规避规则、`LESSONS.tsv` 经验棘轮。三本账 **append-only**，老经验永远可读；
每条规避规则必须绑定一个真实存在的执行前门禁（`load_gate` 加载期校验），不许写成「注意坐标系」这类空话；
`capture` 的事实只来自 `manifest*.json`，`--transcript` 只登记 sha256 指针、不解析内容。
**AI 不得自动触发 `capture`、不得改写账本、不得把对话总结当经验写进去。** 详见 `ARCHITECTURE.md` §6/§7 与
`docs/DESIGN.md` ADR-10 / ADR-11。

## 4. 硬纪律（无例外）

- 禁止改算子、禁止自动选算子、禁止自动调参。
- 禁止静默重试；失败只诊断，输出标签与退出码。
- 禁止把 `success` 当成果；必须看 `PROBE` / `VERIFY` / `ASSERT` / `MANIFEST` 四类证据。
- 禁止覆盖已有成果；确需覆盖必须显式 `--overwrite`。
- 禁止把凭据、本机绝对路径、用户名写进提交物。
- 契约或基线不符时停止，回固化阶段补契约；执行阶段不改流程。
- 执行前语义门禁（A/B CRS 不一致、缓冲距离单位不符、谓词非法、几何类型无法识别）拦下时，只报告原话；**禁止调参、换数据或换算子绕过**。
- **经验层**：`experience/` 三本账 append-only，禁止覆盖/删除/改写历史行；禁止自动触发 `capture`；
  禁止新增无真实门禁锚点或无证据的规避规则；禁止把 AI 对对话的自我总结写进经验账。
- 通道故障（退出码 4）禁止重试、禁止改脚本。
- 输入数据只读；成果一律写到 `data/output/` 或用户指定的新路径。

## 5. 失败分流

| 退出码 | 标签 | 含义 | 动作 |
|---|---|---|---|
| 3 | `INPUT_ERROR` | 输入文件、契约、字段、几何类型不符，或被执行前语义门禁拦下 | 报告具体项，换数据或补契约；**不得自行调参绕过** |
| 3 | `ENV_ERROR` | 缺 QGIS 解释器或缺依赖 | 用默认 `shapely` 后端，或装 QGIS 解释器 |
| 4 | `CHANNEL_ERROR` | MCP / QGIS 连接故障 | 检查 9876 监听与插件状态；禁止重试 |
| 5 | `RESULT_ERROR` | 输出异常或不变量断言失败 | 只诊断；确需变更则重新固化并升版本 |

## 6. 验收口径

一次执行算完成，必须同时满足：

1. `doctor` 为 `READY BLOCK=0`；
2. 输出文件真实存在且可解析，要素数 > 0；
3. 四类证据全部打印；
4. 同目录有 `manifest_xxx.json`（含 `run_id`、输入与成果 sha256、`assert: PASS`，每次运行一份、不覆盖）与 `run_log.md`；
5. 换一批输入数据，只改三个路径重跑，得到同口径的新成果。
6. （阶段一，人显式触发）跑过 `capture` 后，`experience/` 三本账可读、`doctor` 的「经验账」项为 OK、
   重复 `capture` 不产生重复流程条目、老经验仍在。

## 7. 边界

- 默认 `shapely` 后端处理 GeoJSON，零 QGIS 依赖，已在 CI 实机验证（示例擦除总面积 46.0）。
- **本工具不替你变换坐标系**：A/B CRS 不一致会在几何运算前拒绝执行，绝不用两个坐标系的裸坐标硬算；要换坐标系必须单独跑 `reproject` 算子。经纬度数据缓冲距离单位是「度」，`>1` 会被拦截。
- `pyqgis` 后端处理 `.shp` / `.gpkg`，需 QGIS 自带解释器；本仓库 CI 不覆盖真实 QGIS，控制流由 mock 测试覆盖。
- `reproject` 算子需可选 `pyproj`；缺失时显式报错，不伪造坐标变换。
- QGIS MCP 是通道层（控制当前打开的 QGIS 工程），不是记忆层；本包不依赖 MCP 也能跑。
- 纯浏览器 AI 连不了本机 MCP；让它生成命令，由本机执行。

## 8. 细节去哪读

- `README.md`：安装、三档方案、插件与 MCP 配置、GIS 静默错误清单。
- `INDEX.md`：每次对话只附带这一张短卡，纯对话型 AI 直接粘贴它。
- `ARCHITECTURE.md`：**架构唯一真理源**（数据模型精确字段、接口签名、运行时不变量、实施计划）。
- `docs/DESIGN.md`：ADR-1..11，含 ADR-10（恢复经验层）/ ADR-11（否决在线归纳与自动固化）。
- `examples/`：可实跑的 A/B 图层、输入契约、黄金基线。
- `experience/` + `src/gisflow/experience_seed/`：三本经验账的真源与随包初始 seed（字节一致）。
- `src/gisflow/registry.py`：8 个已登记算子（流程常量）。
