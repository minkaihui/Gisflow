# -*- coding: utf-8 -*-
"""经验层（阶段一固化）：把一次成功执行变成下次可读、可复用的三本账。

ADR-10 / ADR-11 的落地。设计要点：

* **事实只来自机器证据**：manifest*.json / 退出码 / sha256 / 源码里的门禁函数。
  绝不解析 transcript 内容为结论（ExpeL 实验：纳入 AI 自我反思反而降效）。
  `--transcript` 只登记 sha256 指针，用于「这个对话窗口做了哪些事」的可追溯。
* **append-only 且可检索**：三本账只追加、不覆盖、不删行；`read_all` 返回全部
  历史（含被 drop 的 lesson）——防 Voyager「磁盘版本化、检索覆盖式失效」。
* **规避规则不是注意事项**：MISTAKES 每条 `gate` 必须是可 `importlib` 解析的
  源码锚点，加载期就校验；只写「注意坐标系」会被 `verify_evidence` 拒绝。
* **静态数据也校验**：三本账是配置型数据，格式合法 ≠ 语义合法。写入/读取时
  都跑 `verify_evidence`（coding-standards §6 加载期校验）。

物理格式：FLOWS.md / MISTAKES.md = Markdown 说明头 + 每行一条紧凑 JSON（`- {...}`）；
LESSONS.tsv = 9 列 TSV（逐列沿用旧 results.tsv / darwin-skill 格式，可被直读）。
只用标准库，零新增依赖。
"""
import hashlib
import importlib
import json
import math
import os
import shutil
from typing import Dict, List, Optional

from .errors import InputError

SCHEMA_VERSION = "1.0"
KINDS = ("flows", "mistakes", "lessons")

# 与旧资产 results.tsv / darwin-skill 逐列一致；note 列即证据栏。
LESSON_COLUMNS = ("timestamp", "commit", "skill", "old_score", "new_score",
                  "status", "dimension", "note", "eval_mode")

_FILES = {"flows": "FLOWS.md", "mistakes": "MISTAKES.md", "lessons": "LESSONS.tsv"}
_STATUSES = {"baseline", "keep", "revert", "drop"}
_EVAL_MODES = {"full_test", "dry_run"}
_PATH_KEYS = ("input_a", "input_b", "output")
_PATH_SLOTS = {"input_a": "<A>", "input_b": "<B>", "output": "<OUT>"}


def _seed_dir() -> str:
    """随包分发的初始账本目录（wheel 内 gisflow/experience_seed/）。"""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "experience_seed")


def _manifest_files(directory: str) -> List[str]:
    if not os.path.isdir(directory):
        return []
    return sorted(p for p in
                  (os.path.join(directory, n) for n in os.listdir(directory))
                  if os.path.isfile(p) and os.path.basename(p).startswith("manifest")
                  and p.lower().endswith(".json"))


def collect_manifests(directory: str) -> List[Dict]:
    """扫描 directory 下 manifest*.json，按 run_id 排序返回 dict 列表。

    损坏 JSON 跳过并告警（不能让一条坏回执拖垮整个账本）；每条附上
    `_manifest_name`，供 extract_flow_fact 生成 evidence 字段。
    """
    out = []
    for path in _manifest_files(directory):
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                raise ValueError("顶层不是对象")
        except (ValueError, OSError) as e:
            print("[WARN] 跳过损坏 manifest %s: %s" % (os.path.basename(path), e))
            continue
        d["_manifest_name"] = os.path.basename(path)
        out.append(d)
    out.sort(key=lambda m: str(m.get("run_id") or ""))
    return out


def extract_flow_fact(manifest: Dict, manifest_name: str = "") -> Dict:
    """单条 manifest → 参数化 FLOW 事实。路径一律换成 <A>/<B>/<OUT> 占位符。

    flow_id 只由 op + alg + 归一化算子参数决定，**不含路径 / run_id / 时间戳**，
    所以换一批数据重跑不会在 FLOWS.md 里堆积重复流程（稳定键 = 可复用性）。
    """
    name = manifest_name or manifest.get("_manifest_name") or "manifest.json"
    verify = manifest.get("verify") or {}
    raw_params = manifest.get("params") or {}
    params = {k: v for k, v in raw_params.items() if k not in _PATH_KEYS}
    # 路径槽位固定占位，与真实绝对路径完全解耦（INV-6）。
    for key, slot in _PATH_SLOTS.items():
        params[key] = slot
    op = manifest.get("op") or ""
    alg = manifest.get("alg") or ""
    stable = json.dumps({"op": op, "alg": alg, "params": params},
                        sort_keys=True, ensure_ascii=False, default=str)
    flow_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()[:12]
    return {
        "schema": SCHEMA_VERSION,
        "flow_id": flow_id,
        "op": op,
        "alg": alg,
        "params": params,
        "crs": verify.get("crs") or manifest.get("target_crs") or "",
        "count": verify.get("count"),
        "assert": manifest.get("assert") or "",
        "evidence": name,
        "source_run_id": manifest.get("run_id") or "",
        "transcript_sha256_16": None,
    }


def verify_ledger_gates(experience_root: str) -> List[str]:
    """执行前校验经验账的规避规则锚点真的可解析（INV-3 执行期落地 / T3）。

    这是 ADR-11 允许的「校验账本完整性」，不是「按账本改行为」：
    账本有效时返回 []、执行路径零变化；账本里任何 gate 失效（函数被改名/删除）
    就点名返回，由 `_gate` 拒绝执行，绝不让规避规则静默空转。

    账本目录不存在 → 返回 []（干净 venv 无账本仍 READY BLOCK=0）。
    损坏的 MISTAKE 行不 panic，记为失效项。
    """
    path = os.path.join(os.path.abspath(experience_root), "MISTAKES.md")
    if not os.path.isfile(path):
        return []
    broken = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip().lstrip("\ufeff")
            # 说明头（# / >）与空行跳过；其余一律当作坑条目解析。
            # 只认 '- {' 前缀会让无前缀的失效 gate 行绕过校验（E5④）。
            if not s or s.startswith("#") or s.startswith(">"):
                continue
            payload = s[2:] if s.startswith("- ") else s
            try:
                row = json.loads(payload)
            except ValueError:
                # 普通散文说明行（无 '- ' 前缀且不像 JSON）跳过，不能误拦执行；
                # 只有形似条目（以 { 开头）却解析失败才算损坏行。
                if payload.startswith("{"):
                    broken.append("MISTAKES.md 有损坏行（无法解析为 JSON）: %s" % s[:40])
                continue
            if not isinstance(row, dict):
                broken.append("MISTAKES.md 有非对象行")
                continue
            mid = str(row.get("mistake_id") or "?")
            gate = row.get("gate")
            if not gate:
                broken.append("%s 缺 gate 锚点" % mid)
                continue
            try:
                load_gate(str(gate))
            except InputError as e:
                broken.append("%s gate 失效（%s）" % (mid, e))
    return broken


def load_gate(dotpath: str):
    """'gisflow.crs.check_buffer_distance' → 可调用对象；解析失败抛 InputError。

    ADR-11：规避规则必须编译成真实门禁。这里只接受 gisflow 包内锚点，
    拒绝任意字符串（避免把账本当成代码执行入口）。
    """
    if not isinstance(dotpath, str) or not dotpath.startswith("gisflow."):
        raise InputError("gate 锚点必须指向 gisflow 包内可调用对象: %r" % dotpath)
    mod_name, _, attr = dotpath.rpartition(".")
    try:
        mod = importlib.import_module(mod_name)
    except Exception as e:
        raise InputError("gate 锚点模块无法解析 %r: %s" % (dotpath, e))
    fn = getattr(mod, attr, None)
    if not callable(fn):
        raise InputError("gate 锚点不是可调用对象 %r" % dotpath)
    return fn


def _is_number(v) -> bool:
    """是否有限实数。NaN / ±inf 不可比，进账本会让严格棘轮永远通过（E1 缺陷）。"""
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def verify_evidence(entry: Dict, kind: str) -> List[str]:
    """加载期静态数据校验：返回违规项列表，空列表 = 合法。"""
    if kind not in KINDS:
        raise InputError("未知账本类型 %r，可选 %s" % (kind, ", ".join(KINDS)))
    if not isinstance(entry, dict):
        return ["条目必须是对象"]
    bad = []
    if kind == "lessons":
        # LESSONS.tsv 固定 9 列、无独立 schema 列（要能被 darwin-skill 直读），
        # 因此「列集合恰好等于 LESSON_COLUMNS」本身就是它的 schema 契约。
        if set(entry) != set(LESSON_COLUMNS):
            bad.append("列集合与 9 列契约不符")
    elif entry.get("schema") != SCHEMA_VERSION:
        bad.append("schema 不是 %s" % SCHEMA_VERSION)

    if kind == "flows":
        for key in ("flow_id", "op", "alg", "params", "assert", "evidence",
                    "source_run_id"):
            if not entry.get(key) and entry.get(key) != 0:
                bad.append("FLOW 缺 %s" % key)
        params = entry.get("params") or {}
        blob = json.dumps(entry, ensure_ascii=False, default=str)
        for marker in ("/workspace", "/root", ".geojson", "\\"):
            if marker in blob:
                bad.append("FLOW 含疑似绝对路径/本机信息: %s" % marker)
        for key, slot in _PATH_SLOTS.items():
            if params.get(key) != slot:
                bad.append("路径未参数化 %s（应为 %s）" % (key, slot))

    elif kind == "mistakes":
        for key in ("mistake_id", "symptom", "gate", "fix", "evidence",
                    "discovered"):
            if not entry.get(key):
                bad.append("MISTAKE 缺 %s" % key)
        if entry.get("code") not in (3, 4, 5):
            bad.append("code 必须是 3/4/5（失败分流退出码）")
        gate = entry.get("gate")
        if gate:
            try:
                load_gate(gate)
            except InputError as e:
                bad.append("gate 无法解析（规避规则会变成空转键）: %s" % e)

    else:  # lessons
        for key in LESSON_COLUMNS:
            if key not in entry:
                bad.append("LESSON 缺列 %s" % key)
        if not entry.get("note"):
            bad.append("note（证据栏）为空")
        if entry.get("status") not in _STATUSES:
            bad.append("status 非法（可选 %s）" % ", ".join(sorted(_STATUSES)))
        if entry.get("eval_mode") not in _EVAL_MODES:
            bad.append("eval_mode 非法（可选 %s）" % ", ".join(sorted(_EVAL_MODES)))
        if not _is_number(entry.get("new_score")):
            bad.append("new_score 不是数字")
        if entry.get("status") == "keep":
            old, new = entry.get("old_score"), entry.get("new_score")
            if not _is_number(old) or not float(new) > float(old):
                bad.append("keep 必须严格优于基线（new_score > old_score）")
    return bad


class Ledger:
    """三本 append-only 账本的读写器。root 不存在时 ensure() 从随包 seed 初始化。"""

    def __init__(self, root: str):
        self.root = os.path.abspath(root)

    def _path(self, kind: str) -> str:
        return os.path.join(self.root, _FILES[kind])

    def ensure(self) -> None:
        """首次使用：从 experience_seed/ 复制三本账；已存在则原样保留。"""
        os.makedirs(self.root, exist_ok=True)
        seed = _seed_dir()
        for kind, name in _FILES.items():
            dst = self._path(kind)
            if os.path.exists(dst):
                continue
            src = os.path.join(seed, name)
            if os.path.exists(src):
                shutil.copyfile(src, dst)
            else:
                # 极端降级：seed 缺失时写一个最小合法头，绝不假装已有经验。
                with open(dst, "w", encoding="utf-8") as f:
                    if kind == "lessons":
                        f.write("\t".join(LESSON_COLUMNS) + "\n")
                    else:
                        f.write("# %s（append-only，每行一条紧凑 JSON）\n" % name)

    def read_all(self, kind: str) -> List[Dict]:
        """返回全部历史行（含被 drop 的 lesson），保证老经验可检索。"""
        if kind not in KINDS:
            raise InputError("未知账本类型 %r" % kind)
        path = self._path(kind)
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
        rows = []
        if kind == "lessons":
            for line in lines:
                # 防御 BOM：旧 results.tsv 带 UTF-8 BOM，表头行不能以裸 "timestamp" 判定。
                clean = line.lstrip("\ufeff")
                if not clean.strip() or clean.split("\t")[0].strip() == "timestamp":
                    continue
                cols = clean.split("\t")
                if len(cols) != len(LESSON_COLUMNS):
                    continue
                rows.append(dict(zip(LESSON_COLUMNS, cols)))
        else:
            for line in lines:
                s = line.strip()
                if not s.startswith("- {"):
                    continue
                try:
                    d = json.loads(s[2:])
                except ValueError:
                    continue
                if isinstance(d, dict):
                    rows.append(d)
        return rows

    @staticmethod
    def _key(kind: str, entry: Dict) -> str:
        if kind == "flows":
            return str(entry.get("flow_id") or "")
        if kind == "mistakes":
            return str(entry.get("mistake_id") or "")
        return "%s|%s" % (entry.get("timestamp") or "", entry.get("commit") or "")

    def append(self, kind: str, entry: Dict) -> bool:
        """按稳定键去重追加；已存在返回 False，绝不覆盖历史行。"""
        if kind not in KINDS:
            raise InputError("未知账本类型 %r" % kind)
        problems = verify_evidence(entry, kind)
        if problems:
            raise InputError("经验条目不合法（%s）：%s" % (kind, "; ".join(problems)))
        self.ensure()
        key = self._key(kind, entry)
        if any(self._key(kind, r) == key for r in self.read_all(kind)):
            return False
        payload = json.dumps(entry, ensure_ascii=False, sort_keys=True)
        if kind == "lessons":
            payload = "\t".join(str(entry.get(c, "")) for c in LESSON_COLUMNS)
        with open(self._path(kind), "a", encoding="utf-8") as f:
            f.write(("- " if kind != "lessons" else "") + payload + "\n")
        return True

    def stats(self) -> Dict:
        return {"root": self.root,
                **{k: len(self.read_all(k)) for k in KINDS}}


def _lesson_timestamp(rows: List[Dict]) -> str:
    """生成严格递增的时间戳（同秒多次操作加序号后缀），避免稳定键碰撞。"""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=8)))
    base = now.strftime("%Y-%m-%dT%H:%M:%S+0800")
    stamp = base
    used = {str(r.get("timestamp") or "") for r in rows}
    i = 1
    while stamp in used:
        stamp = "%s.%03d+0800" % (now.strftime("%Y-%m-%dT%H:%M:%S"), i)
        i += 1
    return stamp


def _require_evidence(note: str, eval_mode: str) -> None:
    """证据栏纪律（ADR-11）：note 必须指向测试节点/命令，不许写「感觉变好了」。"""
    from re import search
    if not note or not note.strip():
        raise InputError("note（证据栏）非空：写测试节点或命令输出，不许凭感觉")
    if "感觉" in note or "应该" in note and not search(r"tests?/|::|pytest|gisflow ", note):
        raise InputError("note 含主观表述且无证据锚点：%r" % note)
    if eval_mode not in _EVAL_MODES:
        raise InputError("eval_mode 非法 %r，可选 %s" % (eval_mode, ", ".join(sorted(_EVAL_MODES))))


def _latest_lesson(rows: List[Dict], commit: str) -> Optional[Dict]:
    matched = [r for r in rows if str(r.get("commit") or "") == commit]
    if not matched:
        return None
    return max(matched, key=lambda r: str(r.get("timestamp") or ""))


def add_lesson(ledger: "Ledger", skill: str, dimension: str, note: str,
               eval_mode: str, new_score: str, status: str = "baseline",
               commit: str = "", old_score: str = "-") -> Dict:
    """人显式触发：新增一条候选经验。commit 为空时从 note 指纹生成稳定候选 ID。"""
    _require_evidence(note, eval_mode)
    if status not in _STATUSES:
        raise InputError("status 非法 %r，可选 %s" % (status, ", ".join(sorted(_STATUSES))))
    # 严格棘轮只能由 upvote 从账本真实基线推得；add 若允许 keep，调用方可用
    # --old 0 --new 999 自报假基线绕过棘轮（E5②）。新候选一律 baseline。
    if status == "keep":
        raise InputError("新候选不能用 keep（会自报假基线绕过棘轮）；"
                         "先 add 为 baseline，再用 upvote 记录实测提升")
    rows = ledger.read_all("lessons")
    cid = commit or ("auto-" + hashlib.sha256((skill + dimension + note).encode("utf-8"))
                     .hexdigest()[:10])
    if any(str(r.get("commit") or "") == cid for r in rows):
        raise InputError("候选 %s 已存在；变更请用 upvote/downvote/edit/drop" % cid)
    entry = dict(zip(LESSON_COLUMNS,
                     [_lesson_timestamp(rows), cid, skill, old_score, new_score,
                      status, dimension, note, eval_mode]))
    if verify_evidence(entry, "lessons"):
        raise InputError("lesson 不合法: %s" % "; ".join(verify_evidence(entry, "lessons")))
    ledger.append("lessons", entry)
    return entry


def _transition(ledger: "Ledger", commit: str, status: str,
                note: str, eval_mode: str, new_score: str = "") -> Dict:
    """内部：对已有候选追加一条状态变更行（同一 commit，新 timestamp）。"""
    _require_evidence(note, eval_mode)
    rows = ledger.read_all("lessons")
    prev = _latest_lesson(rows, commit)
    if prev is None:
        raise InputError("候选 %s 不存在，无法变更状态" % commit)
    # drop 是终态：只允许 upvote（keep，显式实测复活）或再次 drop（幂等）。
    # 若允许 downvote→revert，后续 edit 因不再命中 drop 检查而复活候选
    # （drop→downvote→edit 绕过链，第二轮独立复审发现）。
    if prev.get("status") == "drop" and status == "revert":
        raise InputError("候选 %s 已 drop，不能用 downvote 改状态；"
                         "复活请显式 upvote" % commit)
    old = str(prev.get("new_score") or "-")
    if status == "keep":
        if not _is_number(old) or not _is_number(new_score) \
                or not float(new_score) > float(old):
            raise InputError("keep 必须严格优于账本最新分 %s，实际 %s（禁止自报基线）"
                             % (old, new_score))
    entry = dict(zip(LESSON_COLUMNS,
                     [_lesson_timestamp(rows), commit, prev.get("skill") or "gisflow",
                      old, new_score or old, status,
                      prev.get("dimension") or "", note, eval_mode]))
    ledger.append("lessons", entry)
    return entry


def upvote(ledger: "Ledger", commit: str, new_score: str, note: str,
           eval_mode: str = "full_test") -> Dict:
    """人显式触发：实测变好 → keep。old_score 取账本最新值，不接受自报。"""
    return _transition(ledger, commit, "keep", note, eval_mode, new_score)


def downvote(ledger: "Ledger", commit: str, new_score: str, note: str,
             eval_mode: str = "full_test") -> Dict:
    """人显式触发：实测变差 → revert（不进有效视图，历史仍可读）。"""
    return _transition(ledger, commit, "revert", note, eval_mode, new_score)


def drop(ledger: "Ledger", commit: str, note: str) -> Dict:
    """人显式触发：丢弃候选 → drop。老行仍可读（INV-1），但不进有效视图。"""
    return _transition(ledger, commit, "drop", note, "full_test")


def edit_lesson(ledger: "Ledger", commit: str, note: str, eval_mode: str,
                new_score: str, dimension: str = "", status: str = "") -> Dict:
    """人显式触发：追加修正版（不改历史行）。维度/状态留空沿用最新行。"""
    rows = ledger.read_all("lessons")
    prev = _latest_lesson(rows, commit)
    if prev is None:
        raise InputError("候选 %s 不存在，无法修正" % commit)
    # drop 是无残留的终态；edit 若作用于已 drop 候选会让它以 baseline 复活
    # （E5①），破坏「drop 无残留」。复活必须走显式 upvote。
    if prev.get("status") == "drop":
        raise InputError("候选 %s 已 drop，不能用 edit 复活；"
                         "如需恢复请用 upvote 显式记录实测提升" % commit)
    _require_evidence(note, eval_mode)
    return _append_entry(ledger, rows, commit, note, eval_mode,
                         new_score, dimension, status)


def _append_entry(ledger: "Ledger", rows: List[Dict], commit: str, note: str,
                  eval_mode: str, new_score: str, dimension: str, status: str) -> Dict:
    prev = _latest_lesson(rows, commit)
    # edit 是中性校正（修正证据栏/维度），不是状态转换；状态转换由
    # upvote/downvote/drop 人显式触发（ADR-11）。因此默认 baseline 而非沿用
    # prev 的 keep——否则把分数改小时会撞上合法的 keep 严格棘轮校验（E4 缺陷）。
    entry = dict(zip(LESSON_COLUMNS,
                     [_lesson_timestamp(rows), commit,
                      prev.get("skill") or "gisflow",
                      str(prev.get("new_score") or "-"), new_score,
                      status or "baseline",
                      dimension or str(prev.get("dimension") or ""),
                      note, eval_mode]))
    ledger.append("lessons", entry)
    return entry


def active_lessons(ledger: "Ledger") -> List[Dict]:
    """有效经验视图：每个 commit 取最新状态行，排除 drop/revert（drop 无残留）。"""
    rows = ledger.read_all("lessons")
    latest = {}
    for r in rows:
        cid = str(r.get("commit") or "")
        if not cid:
            continue
        cur = latest.get(cid)
        if cur is None or str(r.get("timestamp") or "") > str(cur.get("timestamp") or ""):
            latest[cid] = r
    return [r for r in latest.values() if r.get("status") not in ("drop", "revert")]


def capture(manifest_dir: str, experience_root: str,
            transcript: str = "", run_id: str = "") -> Dict:
    """把 --dir 下的真实 manifest 固化成参数化 FLOW，只追加进 FLOWS.md。

    MISTAKES / LESSONS 不由本函数自动生成：坑要绑真实门禁、经验要人工/独立
    重评后显式写入（ADR-11）；本函数不虚标「固化三本账」。
    事实来自 manifest；transcript 只登记 sha256 指针，不解析内容。
    返回 {flows_seen, flows_added, mistakes, lessons, transcript_sha256_16, root}。
    """
    led = Ledger(experience_root)
    led.ensure()
    sha = None
    if transcript:
        if not os.path.isfile(transcript):
            raise InputError("transcript 文件不存在: %s" % transcript)
        h = hashlib.sha256()
        with open(transcript, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        sha = h.hexdigest()[:16]

    mans = collect_manifests(manifest_dir)
    if run_id:
        mans = [m for m in mans if m.get("run_id") == run_id]
    added = 0
    for m in mans:
        fact = extract_flow_fact(m)
        if sha:
            fact["transcript_sha256_16"] = sha
        if led.append("flows", fact):
            added += 1
    s = led.stats()
    return {"flows_seen": len(mans), "flows_added": added,
            "mistakes": s["mistakes"], "lessons": s["lessons"],
            "transcript_sha256_16": sha, "root": led.root}
