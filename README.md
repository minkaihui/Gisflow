# gisflow

**一句话**：你以前让 AI 帮你处理过地图数据，做得挺好；可一开新对话，它就"失忆"不会做了。这个东西把那次的做法**存成固定流程**，以后换对话、换 AI、换一批数据，照样能重做出来。

> **不写代码的人**：只看下面「先看这里」就够了。**所有命令都由 AI 帮你敲，你一行都不用记**。
> 想自己安装、配插件、查参数 → 点开页面下方的「完整技术文档」。

---

## 先看这里（不用懂代码）

### 你只要做 3 件事

| 步骤 | 你做什么 | 只做一次还是每次都做 |
|---|---|---|
| **1** | 让 AI 帮你**装一次** | 一台电脑只装一次 |
| **2** | 每次开新对话，给 AI 发**一张卡** | 每次开新对话 |
| **3** | 用**大白话**说你要处理哪两个数据、结果存哪 | 每次处理数据 |

### 第 1 步 · 装一次（把这句话发给 AI）

把下面这句话**原样发给你正在用的 AI**（WorkBuddy / CodeBuddy / Cursor 这类能操作电脑的 AI）：

> 帮我安装 gisflow，命令是 `pip install "git+https://github.com/minkaihui/Gisflow.git"`；装完运行 `python -m gisflow doctor`，把结果用大白话告诉我。

它会自动装好、自动检查。看到 **READY** 就成了，以后不用再装。

> **国内装不上（一直转圈 / 报「连不上、超时、502」）**：把仓库里的 `docs/国内下载与安装.md` 一起发给 AI，让它按「官方源优先 → 镜像回退 → 完整性校验 → 离线包兜底」的顺序重试；或直接把离线包 `gisflow-3.5.0-py3-none-any.whl` 给它，一条命令、完全不碰网络。这一步也交给 AI，你不用懂。

> 如果你用的 AI 不能操作电脑（例如网页版豆包）：换一个能跑命令的 AI 帮你装，或点开最下面的「完整技术文档」照着做。

### 第 2 步 · 开新对话时，发一张卡

把仓库里的 **[START-HERE.md](START-HERE.md)** 发给新 AI：把文件拖进对话框，或复制里面【发给 AI 的整段】粘贴过去。

这张卡写好了全部规矩。新 AI 不需要记得你们之前聊过什么，也不会"找不到软件"。

### 第 3 步 · 说一句大白话

> 用擦除，A 是「县界.geojson」，B 是「限制建设区.geojson」，结果存成「成果.geojson」。

AI 会先**试跑检查**（不生成成果），确认数据没问题再**正式做**，最后把成果文件和四行检查记录交给你。

**下个月换一批数据**：只把上面那句话里的两个文件名换掉，别的什么都不用改。

### 你完全不用管这些

敲命令、装 QGIS、坐标系、算法参数、写脚本、记路径、配插件 —— 全部由 AI 和工具负责。你只需要**给数据、说人话、收成果**。

### 怎么知道真的做成了

别只听 AI 说「成功」。让它给你看这四行记录（大白话翻译）：

| 屏幕上会显示 | 意思是 |
|---|---|
| `PROBE` | 动手前先检查了你的数据：几个要素、坐标系对不对 |
| `VERIFY` | 算完后真的把成果文件重新打开核对了一遍 |
| `ASSERT` | 对照合格标准，结果没跑偏 |
| `MANIFEST` | 留了一张「回执单」，记着用了哪些文件、什么时候做的 |

再确认两件事：**成果文件真实存在**，它旁边有个 **`manifest_xxx.json`**（就是回执单，名字里带时间戳，跑几次就留几张，不会互相覆盖）。四行齐全 + 文件在，才算做完。

### 常遇到的问题

| 你可能会问 | 回答 |
|---|---|
| 我完全不懂代码，能用吗？ | 能。你只说人话、给文件，命令全由 AI 敲。 |
| 装的时候一直转圈、报「连不上 GitHub」？ | 国内常见。把 `docs/国内下载与安装.md` 发给 AI 走备用方案，或让它直接用离线包安装，不用联网。 |
| 要装 QGIS 吗？ | 默认**不用**。GeoJSON 格式的数据直接能跑。 |
| 我的数据是 `.shp` 怎么办？ | 让 AI 帮你转成 GeoJSON；或让它说明需要 QGIS 的情况。 |
| 换个对话 / 换个 AI 会不会又不会了？ | 不会。做法存在文件里，不靠 AI 的记忆。把那张卡发给新 AI 即可。 |
| 网页版 AI 能用吗？ | 它操作不了你的电脑，但可以帮你生成命令，你复制回电脑执行。 |
| 报错了怎么办？ | 把报错原样发给 AI，让它用大白话说原因；**别让它偷偷改流程重试**。 |
| 结果不对怎么办？ | 别用那个成果。把四行记录发给 AI 让它查，只诊断、不自动重做。 |
| 这次踩的坑，下次还会再踩吗？ | 不会白踩。你只要对 AI 说一句「把这次成功记下来」，工具就会把成功的做法和踩过的坑记进三本普通文本文件（跟着项目走）。以后换任何 AI、开任何新对话，读这三本账就知道「照什么跑、别再踩什么」。 |

### 三种情况都能用

| 场景 | 你怎么做 |
|---|---|
| **换一批新数据** | 只说新的两个文件名，其余一个字不用改 |
| **换新对话 / 换一个 AI** | 把 `START-HERE.md` 发给它 |
| **只有网页版 AI** | 让它生成命令，你复制回电脑执行；或让它把卡读一遍讲给你听 |

想直接看能发给 AI 的完整一段话 → **[START-HERE.md](START-HERE.md)**

---

<details>
<summary><b>👇 点开：完整技术文档</b>（给懂代码 / 想自己装 / 要配插件的人；不写代码可以不用看）</summary>

<br>

> **仓库名说明**：本仓库使用公共仓库 `minkaihui/Gisflow`，Python 包名与命令均为 `gisflow`。下面 `pip install` 的地址即真实仓库地址。

## 快速开始（不需要装 QGIS）

```bash
pip install "git+https://github.com/minkaihui/Gisflow.git"

python -m gisflow doctor      # 落地自检，必须 READY BLOCK=0
python -m gisflow ops         # 列出 8 个已登记算子
python -m gisflow demo --output my_demo.geojson   # 零 QGIS 真跑一遍固定流程
```

`demo` 会用包内自带的真实示例数据执行擦除，输出应包含：

```
[PROBE] [CONTRACT] [RUN] [VERIFY] [ASSERT] [MANIFEST] [OK]
```

独立核验成果：3 个面，面积 `12.0 + 16.0 + 18.0 = 46.0`，与手算一致。同目录生成 `manifest_xxx.json`（含 `run_id`、输入与成果 sha256、`assert: PASS`）和 `run_log.md`；重复运行不会覆盖旧回执。

> 若 `gisflow` 命令提示找不到，用 `python -m gisflow` —— 两者等价，前者不依赖 PATH 里是否包含 Python 的 `bin/` 目录。

---

## 它解决什么

| 痛点 | 机制 |
|---|---|
| 新对话里 AI "找不到软件" | 环境路径与解释器不再靠 AI 记住；`doctor` 一条命令机器判 READY |
| 换 AI 就不认 | 能力放在 `AGENTS.md` + CLI 里，不放在任何平台记忆里 |
| 参数、CRS、字段口径记不住 | 全部固化在 `registry.py` 与契约/基线 JSON 里，流程只读 |
| 换一批数据要重做一遍 | 换数据只改 `--input-a` / `--input-b` / `--output` 三个值 |
| AI 说"成功"但结果是错的 | `PROBE / VERIFY / ASSERT / MANIFEST` 四类证据 + 不变量断言，不信 `success` |
| 出问题就被 AI 自作主张改流程 | 失败分流退出码 3/4/5，只诊断、禁止静默重试、禁止自动调参 |

**核心不变量**：流程是常量；对话窗口、AI 客户端、输入数据、输出成果是变量。

---

## 安装

```bash
# 方式一：直接从 GitHub 安装（推荐，装完即用）
pip install "git+https://github.com/minkaihui/Gisflow.git"

# 方式二：克隆后本地安装
git clone https://github.com/minkaihui/Gisflow.git
cd Gisflow
pip install .

# 方式三：开发模式
pip install -e ".[dev]"

# 方式四：离线 / 内网，直接用构建产物（不依赖 GitHub）
pip install gisflow-3.5.0-py3-none-any.whl
```

**依赖**：Python >= 3.9、`shapely >= 2.0`。默认后端**零 QGIS 依赖**，不需要装 QGIS、不需要配 MCP，就能真实跑出几何成果。

> **国内网络 / 官方源直连 502、403、超时**：见 [国内下载与安装](docs/国内下载与安装.md)。顺序固定为 **官方源优先 → `gitclone.com` 镜像回退 → 完整性校验 → 离线 `.whl` 兜底**。镜像是嵌套式改写（`https://gitclone.com/github.com/minkaihui/Gisflow`，仅支持克隆），使用前先 `git ls-remote` 验证、下载后 `git log -1 --format=%H` 与官方 commit 比对；私有/敏感仓库禁用公开镜像。本沙箱实测：官方源 502、镜像 `ls-remote` 可用但完整 `clone` 被代理拦截，故**镜像可用性以你本机实测为准**。

`pip install` 之后 `gisflow demo` 必须能直接运行 —— 包内自带 `examples/`（CI 会检查 wheel 里确实包含这 4 个文件）。

---

## 用户怎么用

### 换数据只改三个路径

```bash
# 第一次：先探查，只校验输入契约，不执行算子、不落盘
python -m gisflow run --op erase \
  --input-a  /data/县界.geojson \
  --input-b  /data/限制建设区.geojson \
  --output   /data/output/成果.geojson \
  --contract examples/contract.json \
  --baseline examples/baseline.json \
  --dry-run

# 正式执行：把 --dry-run 去掉，其余一字不改
python -m gisflow run --op erase \
  --input-a  /data/县界.geojson \
  --input-b  /data/限制建设区.geojson \
  --output   /data/output/成果.geojson \
  --contract examples/contract.json \
  --baseline examples/baseline.json

# 下个月换了一批数据：只改三个路径，算子/参数/契约/基线一律不动
python -m gisflow run --op erase \
  --input-a  /data/2027_县界.geojson \
  --input-b  /data/2027_限制建设区.geojson \
  --output   /data/output/2027_成果.geojson \
  --contract examples/contract.json \
  --baseline examples/baseline.json
```

批量处理用 `--input-dir <目录>` 代替 `--input-a`，目录下每个矢量依次作为 A，成果按 `NN_原名_算子.geojson` 命名，`manifest_NN.json` 逐批留档、互不覆盖。

**保护**：输出已存在时直接拒绝，防止冲掉历史成果；确需覆盖显式加 `--overwrite`。

### 命令速查

| 命令 | 作用 |
|---|---|
| `python -m gisflow doctor [--json]` | 一键落地自检（只读），第一句永远是它 |
| `python -m gisflow ops` | 列出已登记算子（流程常量） |
| `python -m gisflow demo [--output P] [--op OP]` | 内置示例数据真跑固定流程 |
| `python -m gisflow run ...` | 按已保存流程执行，换数据只改 3 个路径 |
| `python -m gisflow run-log --dir DIR` | 打印历史 manifest，可审计 |
| `python -m gisflow capture --dir DIR` | **阶段一固化**：从真实回执把成功流程记进 `experience/FLOWS.md`（坑与经验须绑证据，用 `lesson` 子命令人工写） |
| `python -m gisflow capture --list` | 只读打印三本账，不改动任何文件 |

**关于 `capture`（v3.2 新增，补上一直缺失的「阶段一」）**：3.1 及以前只能「照着固定流程跑」，但
「这次成功了、下次照什么跑、踩过哪些坑、以后怎么避开」全靠人记。`capture` 从**真实的 `manifest*.json`**
里抽事实，**只追加** `FLOWS.md`（可复用流程，路径换成 `<A>/<B>/<OUT>` 占位符）。
另两本账 `MISTAKES.md`（失败模式 + 规避规则）与 `LESSONS.tsv`（经验棘轮评分）由随包的 seed 预置，
并用 `lesson` 子命令绑证据人工维护——`capture` 不替人「自动总结」坑和经验。三条规矩是硬的：
账本**只追加不覆盖**、老经验永远能读到、每条规避规则必须**绑定一个真实存在的执行前门禁**（否则就是
「注意坐标系」这种空话，会被加载期校验拒绝）。对话记录 `--transcript` 只登记 sha256 指纹，不解析内容——
不让 AI 的自我总结混进经验（ExpeL 实验显示那样反而更容易出错）。由**人显式敲这条命令**触发，AI 不会自动改流程。

`run` 常用参数：`--input-crs`（GeoJSON 未写 crs 时覆盖）、`--distance`（缓冲距离，**单位跟随数据坐标系**：投影坐标系是米、经纬度是度；4326 等地理坐标系下超过 1 度会被拦截，防止把米当度）、`--predicate`（空间连接谓词，只接受已登记的 7 个，写错会给出可读提示）、`--target-crs`（**仅 `reproject` 算子使用**，其他算子不会替你改坐标系）、`--join-fields` / `--field-prefix`（空间连接）、`--backend pyqgis`（生产 `.shp/.gpkg`）、`--channel qgis-mcp`（经 MCP 通道执行）、`--override "说明"`（显式声明偏离已保存流程，仅记录不改脚本）。

### 已登记算子（8 个）

| `--op` | QGIS 算法 | 说明 |
|---|---|---|
| `erase` | `native:difference` | 擦除：A 中扣掉与 B 重叠的部分 |
| `clip` | `native:clip` | 裁剪：只保留 A 落在 B 内的部分 |
| `intersect` | `native:intersection` | 相交：A 与 B 的公共部分 |
| `join-location` | `native:joinattributesbylocation` | 空间连接：按谓词把 B 属性挂到 A |
| `buffer` | `native:buffer` | 缓冲 |
| `reproject` | `native:reprojectlayer` | 重投影（需可选 `pyproj`） |
| `dissolve` | `native:dissolve` | 融合 |
| `centroids` | `native:centroids` | 质心 |

---

## AI 怎么用（这是本项目的原点）

### 项目型 AI（Claude Code / Cursor / Gemini CLI / CodeBuddy / WorkBuddy）

仓库根目录放 `AGENTS.md`，各客户端读自己的副本：`CLAUDE.md` / `GEMINI.md` / `.cursorrules`。四份字节一致，CI 会校验。AI 进入项目自动读到固定流程、硬纪律、命令模板、失败分流，不需要你在每次对话里重新教。

### 纯对话型 AI（网页版、无文件访问）

把 `INDEX.md` 粘贴或上传给它。这是一张短卡，内联了完整命令，避免把长文档塞进上下文被稀释。需要完整口径时再让它读 `AGENTS.md`。

### 两阶段闭环（v3.2 补齐）

- **阶段一 · 固化**：算子 + 契约 + 基线登记进 `AGENTS.md`；每次执行产出 `run_log.md` 与
  `manifest*.json`（一份一回执、不覆盖）。**v3.2 新增 `capture`**：从这些真实回执里抽出参数化的
  可复用流程写进 `FLOWS.md`；坑与规避规则用 `lesson` 子命令绑证据人工维护。事实来自文件而非 AI 回忆，
  因此固化不再必须发生在「同一个对话」——换个 AI、隔一个月读账本，得到的是同一份事实。
- **阶段二 · 复用**：任意新对话、任意 AI、任意新数据，只调用 `python -m gisflow run`，流程只读。
  失败只诊断，不自动选算子、不自动调参、不静默重试。

> 为什么补这一环：3.1 的 `run_log`/`manifest` 记的是「这次跑了什么」，而阶段一真正要回答的是
> 「下次照什么跑、别再踩什么」。设计取舍见 `ARCHITECTURE.md` 与 `docs/DESIGN.md` 的 ADR-10 / ADR-11。

### MCP 的定位

QGIS MCP 是**通道层**：让 WorkBuddy 这类桌面客户端能控制你当前打开的 QGIS 工程。它解决"连不连得上"，**不解决"流程固不固定"**。本包不依赖 MCP 也能跑；MCP 是可选增强，不是前置条件。

---

## 三档方案：装什么、怎么配

| 档 | 场景 | 需要装的东西 | 后端 |
|---|---|---|---|
| **A** | 只要换数据重复出成果 | 只装本包（`shapely` 自动带上） | 默认 `shapely`，输入 GeoJSON |
| **B** | 原始数据是 `.shp` / `.gpkg` | 本机 QGIS + QGIS 自带 Python 解释器 | `--backend pyqgis` |
| **C** | 想让 WorkBuddy 直接操作当前 QGIS 工程 | 档 B + QGIS MCP 插件 + MCP Server | `--channel qgis-mcp` |

### 档 A（默认，零插件）

无需任何插件、无需配置。把 `.shp` 转成 GeoJSON 即可（QGIS 里「另存为 GeoJSON」，或 `ogr2ogr`）：

```bash
ogr2ogr -f GeoJSON -t_srs EPSG:4326 县界.geojson 县界.shp
```

### 档 B（PyQGIS 生产路径）

用 **QGIS 自带的 Python 解释器**运行，否则 `import qgis` 会失败并报干净的 `ENV_ERROR/3`：

```bash
# Windows 示例（路径随安装而变）
"C:\Program Files\QGIS 3.34\bin\python-qgis.bat" -m pip install "git+https://github.com/minkaihui/Gisflow.git"
"C:\Program Files\QGIS 3.34\bin\python-qgis.bat" -m gisflow doctor
"C:\Program Files\QGIS 3.34\bin\python-qgis.bat" -m gisflow run --op erase --input-a A.shp --input-b B.shp --output out.geojson --backend pyqgis
```

QGIS 初始化顺序已修正：`QgsApplication.initQgis()` → `Processing.initialize()` → 才解析空间连接谓词枚举，避免旧版"动态解析从未真正生效"的静默错误。

### 档 C（WorkBuddy + QGIS MCP）

1. 在 QGIS 里安装 MCP 插件。主推 `nkarasiak/qgis-mcp`（工具较多，监听 9876）；`jjsantos01/qgis_mcp` 是早期版本（约 15 个工具）；npm 版可用 `npx -y qgis-mcp@latest`。**具体命令以你所装插件仓库的 README 为准**。
2. 在插件面板点 **Start / Running**，确认 9876 端口监听。
3. 在 WorkBuddy 桌面版的 `~/.workbuddy/mcp.json` 注册 Server：

```json
{
  "mcpServers": {
    "qgis": {
      "command": "uvx",
      "args": ["qgis-mcp"]
    }
  }
}
```

若用 npm 版，改成 `"command": "npx", "args": ["-y", "qgis-mcp@latest"]`；若插件自带 Python Server，改成 `"command": "python", "args": ["-m", "<插件模块名>"]`。

4. **信任 ≠ 重载**：WorkBuddy 里启用 MCP 后，必须从系统托盘**完全退出并重开**，再**新开一个对话**，工具才会注册。
5. 用 `python -m gisflow doctor` 看 `QGIS MCP 9876` 是否为 `LISTENING`。

排错要点：Windows 下命令可能在 `Scripts/` 目录；`uvx` 首次拉取可能超时；代理/企业证书会拦 npm/uv；工具数过多（>80）会影响模型选工具的准确率。

> **安全**：9876 端口默认无鉴权，部分插件提供 `execute_code` 可执行任意 Python。只在本机可信环境启用，不要暴露到局域网或公网。

---

## 四类证据与失败分流

每次执行都会打印并在成果同目录留档：

| 证据 | 作用 |
|---|---|
| `PROBE` | 执行前探查输入 CRS、要素数、字段、范围 |
| `VERIFY` | 执行后重新读回成果文件，确认真实存在、可解析、要素数 > 0 |
| `ASSERT` | 黄金基线不变量：要素数上下限、精确要素数 `baseline_count`、CRS、bbox 不超出 A、空几何 `no_empty_geom`、shapefile 字段名长度（**每个声明的键都真正断言**） |
| `MANIFEST` | `run_id`、参数、输入与成果 sha256、脚本版本、耗时、断言结果；带运行标识命名，不覆盖历史 |

| 退出码 | 标签 | 含义 | 应该做什么 |
|---|---|---|---|
| 3 | `INPUT_ERROR` | 输入/契约/字段/几何类型不符 | 报告具体项，换数据或补契约 |
| 3 | `ENV_ERROR` | 缺 QGIS 解释器或缺依赖 | 换默认 `shapely` 后端，或装 QGIS 解释器 |
| 4 | `CHANNEL_ERROR` | MCP / QGIS 连接故障 | 检查 9876 与插件状态；**禁止重试、禁止改脚本** |
| 5 | `RESULT_ERROR` | 结果异常或断言失败 | 只诊断；确需变更则重新固化并升版本 |

`--dry-run` 真不落盘：不执行算子、不建目录、不写成果、不写日志。

---

## GIS 静默错误清单（代码跑通但结果错）

- **CRS 错位**：A/B 坐标系不一致时几何结果看似正常、实际全错。**工具会在执行前直接拦截并拒绝执行**（契约白名单不符、或 A/B 的 CRS 比对不一致），不会拿两个坐标系的裸坐标硬算，也不会偷偷替你改坐标系。要换坐标系，请单独跑 `reproject` 算子；契约里写 `expected_crs` 白名单。
- **经纬度数据把米当度**：`EPSG:4326` 等地理坐标系下缓冲距离单位是「度」，给 500 会画出 79 万平方度的荒谬成果。工具会拦截并要求先投影或改用小于 1 度的距离。
- **谓词写错**：`--predicate` 只接受已登记谓词，写错会给出可读的 `INPUT_ERROR`，不会掉进底层库抛 TypeError。
- **契约无法识别几何类型**：`GeometryCollection` / 混合类型不再打印「A 通过」后放行，契约阶段直接拒绝。
- **Shapefile 字段名 10 字符截断**：长字段名被悄悄截断，后续连接取不到值。基线里 `max_field_len` 只对 `.shp` 启用检查。
- **中文路径 / GBK 编码**：QGIS 加载失败却不一定报错。优先 `.gpkg` 或 GeoJSON（UTF-8）。
- **要素数为 0**：多半是 CRS 或谓词选错。`VERIFY` 会告警，`ASSERT` 直接判定不可交付。
- **EPSG:4498 跨带形变**：6 度分带跨带使用会产生大幅形变，别把带号当普通经纬度用。
- **别信 `success`**：一定要重新读回输出文件并做不变量断言。

---

## 边界与诚实说明

- **已实机验证**：默认 `shapely` 后端 + GeoJSON 输入，CI 在 Python 3.9–3.12 上跑通，成果面积独立核验为 46.0，四类证据齐全。
- **执行前语义门禁（v3.1）**：A/B CRS 一致性、缓冲距离单位、谓词白名单、几何类型可识别性、基线键「声明即生效」都在几何运算之前校验；不满足一律 `INPUT_ERROR`（退出码 3），不会产出半成品成果，更不会在错误成果上盖 `ASSERT PASS`。
- **未在本仓库 CI 实机验证**：`pyqgis` 后端需要真实 QGIS 环境。其控制流由注入假 QGIS 模块的测试覆盖（含 `.shp` 输入不走 JSON reader、初始化顺序、失败分流），但真实 QGIS 下的图层读写请在你的机器上先跑 `doctor` 和一次 `demo` 验证。
- **可选 `pyproj`**：`reproject` 算子缺 `pyproj` 时显式报错，不伪造坐标变换。
- **不做的事**：不自动选算子、不自动调参、不静默重试、不覆盖历史成果、不把凭据或本机绝对路径写进提交物。
- **纯浏览器 AI** 连不了本机 MCP；让它生成命令，由你在本地执行。

---

## 目录结构

```
Gisflow/
├── AGENTS.md / INDEX.md          # 跨 AI 唯一真源 + 每次对话附带的短卡
├── CLAUDE.md / GEMINI.md / .cursorrules   # 与 AGENTS.md 字节一致的分发副本
├── README.md / LICENSE / MANIFEST.in
├── pyproject.toml                # 可 pip 安装，console script: gisflow
├── .github/workflows/ci.yml      # 4 个 Python 版本：测试 + demo + wheel 打包校验
├── examples/                     # 可实跑的 A/B 图层、输入契约、黄金基线
├── src/gisflow/
│   ├── cli.py / engine.py        # CLI 入口 + 编排层
│   ├── registry.py               # 8 个算子（流程常量）
│   ├── contract.py / evidence.py # 契约校验 + 四类证据与断言
│   ├── errors.py                 # 失败分流纯函数
│   ├── doctor.py                 # 一键落地自检
│   ├── backends/                 # shapely（默认）/ pyqgis（可选）
│   └── examples/                 # 随 wheel 分发的示例数据
└── tests/                        # 回归、几何正确性、端到端、历史 bug 档案
```

## 开发与测试

```bash
pip install -e ".[dev]"
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q
python -m gisflow doctor
python -m gisflow demo --output /tmp/demo.geojson
```

`tests/test_legacy_bugs_RED.py` 是 v2.0.4 旧内核 4 个真实缺陷的归档（`xfail(strict=True)`），修复后的 GREEN 断言在 `tests/test_regressions.py`。

## 发布到 GitHub（一键脚本）

仓库自带 `scripts/publish_to_github.py`。它走 REST Git Data API 上传文件树，不依赖 `git push`（部分网络环境下 git over HTTPS 不可用）。

```bash
export GITHUB_TOKEN=<你的 PAT，需 repo 权限>
python scripts/publish_to_github.py --repo minkaihui/Gisflow --dry-run   # 先看清单与权限
python scripts/publish_to_github.py --repo minkaihui/Gisflow             # 正式发布
```

也可以先 `gh auth login`，脚本会自动用 `gh auth token` 取凭据。流程是：逐文件创建 blob → 建全新 tree → 建无 parent 的根 commit → force 更新分支 ref；最后校验远端文件树与本地一致、README 可读、token 未写进任何文件。新 tree 立即成为仓库内容；若目标仓库已有内容，旧 commit 不可达，等价于整体替换。

> 若返回 `403 Resource not accessible by integration`：当前 token 是 GitHub App user-to-server token，App 未被授予 `contents:write`。改用具有 `repo` 权限的 PAT，或在连接器设置里重新授权并勾选仓库内容读写。脚本不打印 token 值。

## 许可

MIT，见 `LICENSE`。

</details>
