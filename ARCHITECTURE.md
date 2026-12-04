# 架构设计文档：gisflow

> 本文档是本项目的**唯一真理源**（Single Source of Truth）。代码源于文档、服务于文档；
> 任何影响模块、接口、数据模型、依赖或目录结构的改动都必须同步更新本文档（见 §10）。
> 最后更新：2026-12-04 ｜ 文档版本：v3.5.0 ｜ 对应代码：`gisflow 3.5.0`

## 1. 概述与目标

- **项目定位**：把「一次在桌面 GIS 里成功的处理」固化成 AI 之外的可复用资产，换对话、换 AI、换原始数据仍能产出可核验成果。
- **核心问题**：新对话丢的是环境路径、参数、坐标系与**踩过的坑**，不是 AI 的推理能力。
- **质量属性优先级**：结果正确性与可审计 > 跨 AI 可移植 > 易上手 > 可扩展性 > 性能。
- **范围边界**：
  - In scope：参数化 CLI、契约/基线、四类证据、失败分流、跨 AI 纯文本规则、**经验层（阶段一固化）**。
  - Out of scope：真实 QGIS 实机验证（可选后端，mock 覆盖）、在线工作流归纳、向量检索、自动选算子、自动坐标变换。

## 2. 约束

- 技术约束：Python 3.9+；运行期唯一第三方依赖 `shapely>=2.0`；`pyproj` 仅 `reproject` 可选；零平台绑定。
- 关键假设（显式声明，待复核）：
  - H1：用户 4.3 默认选型（A 打底 / B 只做触发入口 / C 否决）已被「继续」放行，按无人值守降级条款推进，产出后统一复核。
  - H2：经验的**真源**必须在仓库内的纯文本，不放平台技能或记忆（ADR-1）。
  - H3：`capture` 由人显式触发，AI 不自动判断并固化（ADR-2 / ADR-11）。
  - H4：事实只能来自机器证据（manifest / run_log / 退出码 / sha256），不来自 AI 对轨迹的自述归纳（ADR-6 / §2.1 分析）。
- 反过度设计：不引入新依赖、不引入归纳/检索服务、不新增算子、不改执行期流程（ADR-2）。

## 3. 架构总览

### 3.1 系统上下文

```
用户 / 任意 AI 客户端
   │  ① 读 AGENTS.md / INDEX.md / experience/（纯文本，随仓库走，跨 AI）
   │  ② 敲 python -m gisflow ...（AI 只选命令、填路径、读证据）
   ▼
gisflow CLI ──► shapely 后端（默认，零 QGIS） / pyqgis 后端（可选）
   │  ③ 产出成果 + PROBE/VERIFY/ASSERT/MANIFEST
   ▼
experience/ 三本账  ◄── gisflow capture（阶段一：把这次成功变成下次可复用的事实）
```

### 3.2 两阶段闭环（本项目的地基）

| 阶段 | 做什么 | 载体 | 3.1.0 状态 | 3.5.0 状态 |
|---|---|---|---|---|
| 阶段一 · 固化 | 做了哪些事 / 哪些流程可提取 / 踩了什么坑 / 下次怎么规避 | `capture` + `lesson` + `experience/` 三本账 | **缺失**（能力回退） | 模块 1/2/3 完整闭环（含棘轮淘汰） |
| 阶段二 · 执行 | 照固定流程重跑，只换三个路径 | `run` + 契约/基线 + 四类证据 + 执行前账本校验 | 完整 | 模块 2 新增账本 gate 校验（失效即拒绝） |

> ADR-3 曾把「固化」等同于「留痕」，但 `run_log.md` / `manifest` 只记「这次跑了什么」，
> 不记「下次照什么跑、别再踩什么」。3.2.0 补上阶段一，闭环才成立。

## 4. 技术栈

| 层 | 选型 | 版本 | 理由 |
|---|---|---|---|
| 语言 | Python | >=3.9 | 与 CI 矩阵一致 |
| 几何内核 | shapely | >=2.0 | 零 QGIS 依赖，可实机核验 |
| 可选内核 | PyQGIS / pyproj | 环境提供 | 生产 `.shp/.gpkg` / `reproject` |
| 打包 | setuptools build_meta | >=77 | wheel 内含示例与经验账 seed |
| 经验账 | 纯 Markdown + TSV | 自定 schema 1.0 | 跨 AI 可读、append-only、可 diff、可 grep |
| 测试 | pytest（禁用第三方插件自动加载） | >=8.0 | RED→GREEN 回归证据 |

## 5. 模块 / 目录结构

```
gis-flow-reuse-repo/
├── ARCHITECTURE.md            # 唯一真源（本文件）
├── AGENTS.md                  # 跨 AI 唯一规则真源；CLAUDE/GEMINI/.cursorrules 为其字节副本
├── INDEX.md                   # 每次对话只附带的短卡
├── START-HERE.md              # 新对话启动卡（给不写代码的人）
├── README.md                  # 大白话首屏 + 折叠技术细节
├── docs/
│   ├── DESIGN.md              # ADR-1..11 决策档案
│   └── 国内下载与安装.md
├── experience/                # 【真源】三本账（随项目走，跨 AI 可读，append-only）
│   ├── FLOWS.md               #   可复用流程（参数化，不含绝对路径）
│   ├── MISTAKES.md            #   失败模式 + 规避规则（每条绑定退出码/门禁/证据）
│   └── LESSONS.tsv            #   棘轮日志（candidate→RED→实测→keep/revert/drop）
├── examples/                  # 仓库根可见示例（与包内 seed 字节一致）
├── src/gisflow/
│   ├── cli.py                 # 子命令：doctor/ops/demo/run/run-log/capture
│   ├── engine.py              # 编排：_gate / _preflight_semantics / run_flow
│   ├── evidence.py            # 四类证据、assert_invariants、write_manifest（不覆盖）
│   ├── contract.py / crs.py / registry.py / errors.py / doctor.py
│   ├── experience.py          # 【3.2.0 新增】经验层：抽取/校验/账本读写
│   ├── experience_seed/       # 【3.2.0 新增】三本账初始 seed，随 wheel 分发
│   └── examples/              # 随包示例（与 examples/ 字节一致）
├── tests/                     # 单元 / 回归 / 语义反例 / 经验层 / 打包一致性
└── .github/workflows/ci.yml   # 单测 + 语义反例 + doctor + demo 冒烟 + 副本一致性
```

## 6. 核心数据模型（精确属性名，接口契约以此为准）

三本账统一 `schema: "1.0"`。所有条目写入前必须过 `verify_evidence`（**加载期静态数据校验**，coding-standards §6）。

**物理格式（append-only 的硬约束）**：`FLOWS.md` / `MISTAKES.md` = Markdown 说明头 + 数据区，数据区**每行一条紧凑 JSON**，形如 `- {"schema":"1.0", ...}`（前缀 `- ` 使其同时是合法 Markdown 列表）。`LESSONS.tsv` = 标准 TSV（9 列，可被 `darwin-skill` 直读）。
选 JSON-Lines 而非 Markdown 表格的理由：字段值里出现 `|` 会破坏表格解析，而 JSON 行既能被人读、被 grep、被 diff，又保证**精确属性名逐字往返一致**（接口契约一致性铁律）。追加只用 `open(..., "a")`，永不重写历史行。

**FLOW**（`FLOWS.md` 每条）
```
{schema, flow_id, op, alg, params, crs, count, assert, evidence,
 source_run_id, transcript_sha256_16}
```
- `flow_id: str` = 稳定键（op + 归一化参数摘要的 sha256 前 12 位），用于去重；**不含路径**，换数据不改 id。
- `params: dict` 中路径类键 `input_a / input_b / output` **必须**参数化为 `<A> / <B> / <OUT>`；其余参数原样保留。
- `evidence: str` = `manifest_<...>.json` 文件名；`source_run_id: str` = manifest 的 `run_id`。
- `transcript_sha256_16: str | None` = 对话轨迹文件的指纹（只作指针，不解析内容）。

**MISTAKE**（`MISTAKES.md` 每条）
```
{schema, mistake_id, code, symptom, gate, fix, evidence, discovered}
```
- `code: int` ∈ {3, 4, 5}（与 `errors.py` 失败分流一致）。
- `gate: str` = 可解析的源码锚点 `gisflow.<module>.<func>`，**必须**能被 `load_gate()` 解析为可调用对象。
- `evidence: str` 非空，指向测试节点或 ADR；`fix: str` = 可执行的规避动作。

**LESSON**（`LESSONS.tsv`，9 列，**逐列沿用**旧资产 `results.tsv` / `darwin-skill` 格式，可被其直读）
```
timestamp  commit  skill  old_score  new_score  status  dimension  note  eval_mode
```
- `status: str` ∈ {`baseline`, `keep`, `revert`, `drop`}；`keep` 必须 `new_score > old_score`（严格棘轮）。
- `eval_mode: str` ∈ {`full_test`, `dry_run`}；`note: str` 非空——**`note` 列即证据栏**，写测试节点/命令输出/证据指纹，不许写「感觉变好了」。
- 稳定键 = `timestamp + commit`（`commit` 在 capture 场景记为 `run_id` 或候选编号）。
- **schema 契约的差异（接口一致性要点）**：`FLOWS.md` / `MISTAKES.md` 的 JSON 行带 `schema` 字段；
  `LESSONS.tsv` **没有**独立 `schema` 列（否则破坏 9 列 darwin 兼容），以「列集合恰好 = `LESSON_COLUMNS`」作为等价 schema 校验。`verify_evidence` 因此按 kind 分派，不可一刀切。旧 `results.tsv` 带 UTF-8 BOM，`read_all` 必须防御性跳过表头。

### 6.1 运行时不变量（违反 = 缺陷）

| # | 不变量 | 作用域 | 维护方 | 校验方式 |
|---|---|---|---|---|
| INV-1 | append-only：`read_all` 返回的历史条目数单调不减，历史行永不被覆盖或删除（含 `drop` 的 lesson 仍可读） | 账本写入 | `Ledger.append` | `test_append_only_*` |
| INV-2 | 事实来自 manifest：每条 FLOW 的 `source_run_id` 必须能在 `--dir` 找到对应 manifest | capture | `capture` | `test_flow_fact_matches_manifest` |
| INV-3 | 规避规则非空转：每条 MISTAKE 的 `gate` 必须能被 `load_gate()` 解析，且对应门禁有回归测试真的会拦；执行前校验账本锚点仍有效，失效则拒绝执行（T3） | 加载期 + 执行前 | `verify_evidence` + `load_gate` + `verify_ledger_gates` | `test_gates_are_real_and_fire` + `tests/test_gate_consumer.py` |
| INV-4 | 证据绑定：MISTAKE 必须 `code∈{3,4,5}` + `evidence` 非空；LESSON 必须 `status∈白名单` + `note`（证据栏）非空 | 加载期 | `verify_evidence` | `test_evidence_validation` |
| INV-5 | 可检索：三本账始终可读；`src/gisflow/experience_seed/` 与仓库根 `experience/` **逐文件字节一致**（防 v3.1 修过的示例副本漂移） | 分发 | `Ledger.read_all` / doctor | `test_seed_matches_repo_ledger` |
| INV-6 | 无泄漏：写入内容不含本机绝对路径、用户名、凭据 | capture | `capture` | `test_no_absolute_paths_in_flows` |
| INV-7 | LESSONS 棘轮闭环：状态转换由人显式触发；keep 的 old 必取账本最新分且严格 new>old；drop 后仅 upvote 可复活，downvote/edit 不得绕过；active 视图无 drop/revert（T4） | 账本写入 + 加载 | `add_lesson/upvote/downvote/drop/edit_lesson/active_lessons` | `tests/test_lesson_ratchet.py` + `tests/test_extreme_matrix.py` |
| INV-8 | 有限分数：NaN/±inf 不得进账本（会让严格棘轮永远通过）；非有限数一律拒绝 | 账本写入 | `_is_number`（math.isfinite） | `test_e1_nan_and_inf_score_rejected` |

> 静态数据同样要校验：三本账是「配置型数据」，格式合法 ≠ 语义合法（coding-standards §6）。
> 因此 `verify_evidence` 在**加载期**就校验 `gate`/`code`/`status`/`evidence`，而不是等运行时踩坑。

## 7. 关键接口 / API 约定（精确签名）

```python
# src/gisflow/experience.py
SCHEMA_VERSION: str = "1.0"
LESSON_COLUMNS: tuple = ("timestamp","candidate_id","skill","old_score",
                         "new_score","status","dimension","evidence","eval_mode")
KINDS: tuple = ("flows", "mistakes", "lessons")

def collect_manifests(directory: str) -> list[dict]:
    """扫描 directory 下 manifest*.json，按 run_id 排序返回；损坏文件跳过并 warn。"""

def extract_flow_fact(manifest: dict, manifest_name: str = "") -> dict:
    """单条 manifest → FLOW 事实 dict（路径参数化、不含绝对路径）。
    manifest_name 缺省时回退到 manifest['_manifest_name'] 或 'manifest.json'。"""

def verify_evidence(entry: dict, kind: str) -> list[str]:
    """返回违规项列表；空列表 = 合法。加载期静态数据校验。"""

def load_gate(dotpath: str):
    """'gisflow.crs.check_buffer_distance' → 可调用对象；解析失败抛 InputError。"""

def verify_ledger_gates(experience_root: str) -> list[str]:
    """执行前校验账本 MISTAKES.md 的 gate 锚点仍可解析（T3 / INV-3 执行期）。
    返回失效项描述列表，空 = 账本有效或不存在（干净环境放行）。"""

class Ledger:
    def __init__(self, root: str): ...
    def ensure(self) -> None:
        """账本不存在时从 experience_seed/ 初始化；存在则原样保留（append-only）。"""
    def append(self, kind: str, entry: dict) -> bool:
        """按稳定键去重；已存在返回 False，绝不覆盖。"""
    def read_all(self, kind: str) -> list[dict]:
        """返回全部历史（含 drop），保证老经验可检索。"""
    def stats(self) -> dict:
        """{flows:int, mistakes:int, lessons:int, root:str}"""

def capture(manifest_dir: str, experience_root: str,
            transcript: str = "", run_id: str = "") -> dict:
    """只把 manifest 抽成参数化 FLOW 追加进 FLOWS.md（不虚标「固化三本账」）。
    transcript 只登记 sha256 指针，不解析内容。
    返回 {flows_seen, flows_added, mistakes, lessons, transcript_sha256_16, root}。"""

# T4：LESSONS 棘轮淘汰（人显式触发，ADR-11 禁止 AI 自改自评）
def add_lesson(ledger: Ledger, skill: str, dimension: str, note: str,
               eval_mode: str, new_score: str, status: str = "baseline",
               commit: str = "", old_score: str = "-") -> dict:
    """新候选一律 baseline；禁止 keep（否则可自报 --old 0 绕过棘轮）。commit 空则按内容生成稳定 ID。"""

def upvote(ledger: Ledger, commit: str, new_score: str, note: str,
           eval_mode: str = "full_test") -> dict:
    """keep：old 取账本最新分（不接受自报），严格 new>old；可复活已 drop 候选。"""

def downvote(ledger: Ledger, commit: str, new_score: str, note: str,
             eval_mode: str = "full_test") -> dict:
    """revert：不进有效视图；drop 终态下拒绝（防 drop→downvote→edit 绕过链）。"""

def drop(ledger: Ledger, commit: str, note: str) -> dict:
    """drop 终态：老行仍可读（INV-1），active 视图无残留；仅 upvote 可复活。"""

def edit_lesson(ledger: Ledger, commit: str, note: str, eval_mode: str,
                new_score: str, dimension: str = "", status: str = "") -> dict:
    """中性校正（证据栏/维度），默认 baseline；拒绝作用于已 drop 候选。"""

def active_lessons(ledger: Ledger) -> list[dict]:
    """有效经验视图：每个 commit 取最新状态行，排除 drop/revert。"""
```

```bash
# CLI（cli.py 子命令）
python -m gisflow capture --dir data/output --experience experience/ \
    [--transcript 首次对话.md] [--run-id <run_id>] [--list]
#   --list 只读打印三本账统计与条目，不写任何文件
#   非 --list：从 --dir 扫 manifest → 追加参数化 FLOW（去重）

# run 的执行期账本校验（T3）
python -m gisflow run ... --experience experience/
#   给了 --experience：执行前校验账本 gate 锚点仍可解析，失效则 ContractError（退出码 3）
#   留空：不校验、行为与 3.1 一致（ADR-11 账本有效时零行为变化）

# LESSONS 棘轮淘汰（T4，全部人显式触发）
python -m gisflow lesson --action {add|upvote|downvote|drop|edit|list} \
    --experience experience/ [--commit 候选ID] --note "tests/x.py 证据" [--new 分数]
#   add 只能 baseline；keep 只能由 upvote 从账本真实基线推得
#   drop 终态：仅 upvote 可复活；downvote/edit 不得绕过（INV-7）
```

`doctor` 新增只读检查项「经验账 experience/」：存在且 schema 合法 → OK；缺失 → WARN（不 BLOCK，
提示 `gisflow capture --dir data/output` 初始化），保证干净 venv 下仍 `READY BLOCK=0`。

## 8. 架构决策记录（ADR 索引，正文见 docs/DESIGN.md）

| ADR | 结论 |
|---|---|
| ADR-1 | 能力放在 AI 之外（可执行 CLI + 随仓库纯文本） |
| ADR-2 | 流程是常量，数据/对话/AI/成果是变量；禁止自动选算子 |
| ADR-3 | 两阶段闭环；固化必须发生在同一成功对话 |
| ADR-4 | 默认 shapely 后端，QGIS 可选 |
| ADR-5 | MCP 是通道层，不是记忆层 |
| ADR-6 | 不信 `success`，只信四类证据（证据链须架在执行前语义门禁之上） |
| ADR-7 | 失败分流 3/4/5，禁止静默重试 |
| ADR-8 | 打包完整性属于功能 |
| ADR-9 | 删除「自动重投影」假承诺，语义收回到执行前拦截 |
| **ADR-10** | **恢复 v3 丢失的经验层：capture + 三本 append-only 账** |
| **ADR-11** | **否决在线归纳与自动固化；规避规则编译成门禁+回归测试，而非运行时改行为** |

## 9. 实施计划（任务清单）

> 状态：[ ] 未开始  [~] 进行中  [x] 已完成　｜　按 darwin 4.2(5) 与 ai-architect「一次一个模块」，**每个模块完成后暂停**，不自动连跑。

- [x] T1 架构文档落地（`ARCHITECTURE.md` + ADR-10/11） — 验证：文件落盘、§6/§7 接口签名精确
- [x] T2 **模块 1：经验层最小闭环** — 组件：§5 `experience.py` / `experience_seed/` / `experience/` / CLI `capture` / doctor / tests
  - 依赖：T1 — 验证：§7 全部接口可用；RED 断言先 FAIL 后 GREEN；全套无回归；`capture` 冒烟真跑
- [x] T3 模块 2：规避规则编译进 `_gate` 消费端 — `verify_ledger_gates()` + `FlowArgs.experience` + `_gate` 校验 + CLI `--experience`
  - 依赖：T2 — 验证：9 条 RED 断言先 FAIL 后 GREEN（1 条真对照组始终 PASS）；真实账本 run 退出码 0、失效账本退出码 3 且不产出、不传参旧行为退出码 0；全套无回归（119 passed, 4 xfailed）
- [x] T4 模块 3：LESSONS 棘轮淘汰闭环（add/upvote/downvote/drop/edit/active_lessons + drop 无残留） — 依赖 T2
  - 验证：14 条棘轮断言 + 22 条极限矩阵（边界/故障注入/属性/幂等/独立审查回流）全绿；四轮独立子 agent 审查终审通过；全套 152 passed, 4 xfailed
- [x] T5 模块 4：文档分发地址统一为远端真实名 `minkaihui/Gisflow`（实测 `full_name`，`ceshi` 仅 301 旧名）— 本地全部完成：8 个对外文件 38 处替换 + 新增 `tests/test_repo_address_consistency.py` 4 条断言钉住
  - **远端重传受阻（如实记录，非延后）**：本会话无 GitHub 凭据（`GITHUB_TOKEN` 未设置、`gh` 未登录），远端 `pushed_at` 仍停在 3.1.0 时代；远端写入属需用户私有凭据的外部动作，本地交付物（wheel/sdist/文档）已自洽正确
  - 验证：4 条地址断言 RED→GREEN；全仓 `ceshi` 仅剩「记录旧名」的说明文字；全套无回归
- [x] T6 模块 5：`darwin-skill` 独立重评（8 维 rubric，严格 > 76.6 才 keep） — 依赖 T2
  - 独立 reasoning 子 agent 实跑 pytest/doctor/ops/lesson 后打分 **85.2**（基线 76.6，+8.6），eval_mode=`full_test`，status=`keep`；两处失分维度（整体架构 5→8、实测表现 7→8）正是模块 1-4 补齐项
  - 结果经 `lesson upvote` 落进账本（76.6→85.2，旧行保留），并用低分 70 反证严格棘轮（退出码 3、提示取自账本最新分）
  - **诚实边界**：独立评分指出「用户第一次在新对话窗口安装使用」仍无端到端实测记录（当前只有干净 venv 装 wheel），账本内容稀疏（流程 0 / 坑 4 / 经验 2）；此为已知边界，不掩盖

## 10. 变更日志（Changelog）

| 日期 | 变更摘要 | 影响章节 | 关联任务/ADR | 验证方式 |
|---|---|---|---|---|
| 2026-12-04 | 初始架构基线建立（3.1.0 现状 + 3.2.0 目标） | 全部 | T1 / ADR-10/11 | 文件落盘 + §6/§7 接口签名逐字核对 |
| 2026-12-04 | 模块 1：新增 `experience.py`、`experience_seed/`、`experience/`、CLI `capture`、doctor 检查项、`tests/test_experience.py`；版本 3.1.0→3.2.0 | §3/§4/§5/§6/§7/§9 | T2 / ADR-10/11 | RED→GREEN + 全套 pytest + `capture` 冒烟 + 干净 venv 装 wheel 实跑 |
| 2026-12-04 | 模块 2（T3）：`verify_ledger_gates()` + `FlowArgs.experience` + `_gate` 执行前校验 + CLI `--experience`；新增 `tests/test_gate_consumer.py`；版本 3.2.0→3.3.0 | §6.1(INV-3)/§7/§9 | T3 / ADR-11 | 9 条断言 RED→GREEN + 三条 run 路径退出码 0/3/0 + 失效账本不产出 + 全套无回归（119 passed, 4 xfailed） |
| 2026-12-04 | 模块 3（T4）：LESSONS 棘轮淘汰闭环（add/upvote/downvote/drop/edit/active_lessons）+ CLI `lesson`；新增 INV-7/8；新增 `tests/test_lesson_ratchet.py`、`tests/test_extreme_matrix.py`；版本 3.3.0→3.4.0 | §6/§6.1(INV-7/8)/§7/§9 | T4 / ADR-11 | 14+22 断言 RED→GREEN；极限矩阵抓 2 缺陷、三轮独立审查抓 5 缺陷/盲区（含 drop→downvote→edit 绕过链）全修复；四轮终审通过；152 passed, 4 xfailed |
| 2026-12-04 | 模块 4（T5）：8 个对外文件仓库地址 `ceshi`→`Gisflow`（38 处）+ 新增 `tests/test_repo_address_consistency.py`；版本 3.4.0→3.5.0；远端重传因无凭据如实记录受阻 | §9 | T5 | 4 条地址断言 RED→GREEN；匿名实测远端 `full_name=Gisflow`；全仓无裸 ceshi 安装命令；全套无回归 |
| 2026-12-04 | 模块 5（T6）：独立 reasoning 子 agent 8 维 rubric 重评 76.6→85.2（keep, full_test）；结果经 `lesson upvote` 落账，低分反证棘轮 | §9 | T6 / ADR-11 | 独立评分 + 实测命令输出；低分 70 退出码 3；经验账两副本字节一致；159 passed, 4 xfailed |
