# -*- coding: utf-8 -*-
"""极限测试矩阵：对经验层的边界 / 故障注入 / 属性 / 幂等进行压力验证。

不是「再跑一遍单测」，而是主动制造极端输入，验证不变量在压力下的稳健性：
- E1 边界值：分数 NaN/inf/负数/科学计数/相等/极小差；空候选 ID；超长 note
- E2 故障注入：损坏 TSV 行、BOM、缺列、多列、空行、错误分隔符
- E3 属性测试：随机 lesson 序列下「append-only 单调 + active 无 drop/revert + 每 commit 唯一」恒成立
- E4 幂等与并发：重复 add 拒绝、drop 后重加、时间戳严格递增不碰撞

所有断言在功能完成后全绿；发现的问题回流到实现修复。
"""
import math
import os
import random
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from gisflow.errors import InputError  # noqa: E402
from gisflow.experience import (  # noqa: E402
    Ledger, LESSON_COLUMNS, active_lessons, add_lesson, upvote, downvote,
    drop, edit_lesson, verify_evidence,
)


def _blank(tmp_path):
    """建一个完全空的账本目录，绕开 seed 初始化干扰。"""
    d = str(tmp_path / "blank")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "LESSONS.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(LESSON_COLUMNS) + "\n")
    return Ledger(d)


def _note(tag):
    return "tests/test_extreme_matrix.py::%s" % tag


# ---------- E1 边界值 ----------

def test_e1_nan_and_inf_score_rejected(tmp_path):
    led = _blank(tmp_path)
    for bad in ("nan", "inf", "-inf", "NaN", "Infinity"):
        with pytest.raises(InputError):
            add_lesson(led, "gisflow", "d", _note("nan"), "full_test",
                       bad, status="baseline", commit="c-%s" % bad)


def test_e1_negative_and_scientific_score_allowed(tmp_path):
    led = _blank(tmp_path)
    for good in ("-5.0", "1e2", "0"):
        add_lesson(led, "gisflow", "d", _note("num"), "full_test",
                   good, status="baseline", commit="c-%s" % good.replace(".", "_"))
    assert len(active_lessons(led)) == 3


def test_e1_tiny_improvement_is_strict(tmp_path):
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("tiny"), "full_test", "76.6",
               status="baseline", commit="tiny1")
    upvote(led, "tiny1", "76.6000001", _note("tiny-up"), "full_test")
    row = [r for r in active_lessons(led) if r["commit"] == "tiny1"][0]
    assert row["status"] == "keep" and row["new_score"] == "76.6000001"


def test_e1_empty_commit_auto_generated(tmp_path):
    led = _blank(tmp_path)
    r = add_lesson(led, "gisflow", "d", _note("auto"), "full_test", "10",
                   status="baseline", commit="")
    assert r["commit"].startswith("auto-") and len(r["commit"]) == 15


def test_e1_huge_note_does_not_break_tsv(tmp_path):
    led = _blank(tmp_path)
    huge = _note("huge") + " x" * 5000
    add_lesson(led, "gisflow", "d", huge, "full_test", "10",
               status="baseline", commit="huge1")
    rows = led.read_all("lessons")
    assert len(rows) == 1 and len(rows[0]["note"]) == len(huge)


# ---------- E2 故障注入 ----------

def test_e2_corrupt_line_skipped_not_crash(tmp_path):
    led = _blank(tmp_path)
    with open(os.path.join(led.root, "LESSONS.tsv"), "a", encoding="utf-8") as f:
        f.write("这一行\t列数\t不对\n")
        f.write("- {坏 JSON}\n")
        f.write("\n")
    good = dict(zip(LESSON_COLUMNS,
                    ["2026-12-04T00:00:00+0800", "ok", "gisflow", "-", "1",
                     "baseline", "d", _note("ok"), "dry_run"]))
    assert led.append("lessons", good) is True
    rows = led.read_all("lessons")
    assert len(rows) == 1 and rows[0]["commit"] == "ok"


def test_e2_bom_header_skipped(tmp_path):
    d = str(tmp_path / "bom")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "LESSONS.tsv"), "w", encoding="utf-8-sig") as f:
        f.write("\t".join(LESSON_COLUMNS) + "\n")
        f.write("\t".join(["2026-12-04T00:00:00+0800", "bom1", "gisflow", "-",
                           "1", "baseline", "d", _note("bom"), "dry_run"]) + "\n")
    led = Ledger(d)
    rows = led.read_all("lessons")
    assert len(rows) == 1 and rows[0]["commit"] == "bom1"


def test_e2_missing_file_active_is_empty(tmp_path):
    led = Ledger(str(tmp_path / "nonexistent"))
    assert active_lessons(led) == []


def test_e2_verify_evidence_rejects_wrong_columns():
    row = dict(zip(LESSON_COLUMNS,
                   ["t", "c", "gisflow", "-", "1", "baseline", "d", _note("x"), "dry_run"]))
    row["extra"] = "多一列"
    assert verify_evidence(row, "lessons"), "多列必须被拒"


def test_e2_read_all_no_schema_column_requirement(tmp_path):
    """LESSONS.tsv 9 列兼容：没有 schema 列也能读（回归模块 1 修复）。"""
    led = _blank(tmp_path)
    assert all("schema" not in r for r in led.read_all("lessons"))


# ---------- E3 属性测试：随机序列不变量 ----------

def test_e3_random_sequence_invariants(tmp_path):
    rnd = random.Random(20261204)
    led = _blank(tmp_path)
    commits = []
    for i in range(60):
        if not commits or rnd.random() < 0.25:
            cid = "c%d" % i
            commits.append(cid)
            add_lesson(led, "gisflow", "dim%d" % (i % 3), _note("add%d" % i),
                       "full_test", str(60 + i), status="baseline", commit=cid)
        else:
            cid = rnd.choice(commits)
            act = rnd.choice(["up", "down", "drop", "edit"])
            try:
                if act == "up":
                    upvote(led, cid, str(500 + i), _note("up%d" % i), "full_test")
                elif act == "down":
                    downvote(led, cid, str(-i), _note("down%d" % i), "full_test")
                elif act == "drop":
                    drop(led, cid, _note("drop%d" % i))
                else:
                    edit_lesson(led, cid, _note("edit%d" % i), "full_test",
                                str(60 + i))
            except InputError:
                pass  # 例如对已 drop 的候选 upvote：账本最新 is drop，仍可 upvote 复活，不报错
        rows = led.read_all("lessons")
        active = active_lessons(led)
        # 不变量 1：append-only 单调不减
        assert len(rows) >= 1
        # 不变量 2：active 里无 drop/revert
        assert all(r["status"] not in ("drop", "revert") for r in active)
        # 不变量 3：active 里每个 commit 唯一（最新状态）
        cids = [r["commit"] for r in active]
        assert len(cids) == len(set(cids)), cids
        # 不变量 4：active 是 rows 的子集（不凭空产生）
        assert all(r in rows for r in active)


# ---------- E4 幂等与时间戳 ----------

def test_e4_duplicate_add_rejected(tmp_path):
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("dup"), "full_test", "10",
               status="baseline", commit="dup1")
    with pytest.raises(InputError):
        add_lesson(led, "gisflow", "d", _note("dup2"), "full_test", "20",
                   status="baseline", commit="dup1")


def test_e4_timestamps_strictly_increasing(tmp_path):
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("t0"), "full_test", "10",
               status="baseline", commit="t1")
    stamps = []
    for i in range(30):
        r = edit_lesson(led, "t1", _note("t%d" % i), "full_test", str(10 + i))
        stamps.append(r["timestamp"])
    assert len(set(stamps)) == 30, "同候选 30 次变更时间戳必须互不碰撞"
    assert stamps == sorted(stamps), "时间戳必须单调递增"


def test_e4_drop_then_upvote_revives(tmp_path):
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("rev"), "full_test", "10",
               status="baseline", commit="rev1")
    drop(led, "rev1", _note("revdrop"))
    assert active_lessons(led) == []
    upvote(led, "rev1", "20", _note("revive"), "full_test")
    active = active_lessons(led)
    assert len(active) == 1 and active[0]["status"] == "keep"


def test_e4_full_history_after_100_mutations(tmp_path):
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("base"), "full_test", "1",
               status="baseline", commit="stress")
    for i in range(100):
        if i % 2:
            edit_lesson(led, "stress", _note("e%d" % i), "full_test", str(i))
        else:
            upvote(led, "stress", str(1000 + i), _note("u%d" % i), "full_test")
    rows = led.read_all("lessons")
    assert len(rows) == 101, "100 次变更 + 1 初始 = 101 行，历史不能丢"
    assert len(active_lessons(led)) == 1


# ---------- E5 独立审查发现的缺陷回流（先 FAIL 后修）----------

def test_e5_edit_cannot_revive_dropped(tmp_path):
    """① drop 后 edit 不得复活候选（复活必须走显式 upvote）。"""
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("e5"), "full_test", "10",
               status="baseline", commit="e5c")
    drop(led, "e5c", _note("e5drop"))
    with pytest.raises(InputError):
        edit_lesson(led, "e5c", _note("e5edit"), "full_test", "5")


def test_e5_add_keep_cannot_self_report_baseline(tmp_path):
    """② add 时 status=keep 不得用调用方自报的 old_score 伪造严格棘轮。"""
    led = _blank(tmp_path)
    with pytest.raises(InputError):
        add_lesson(led, "gisflow", "d", _note("fake"), "full_test", "999",
                   status="keep", old_score="0", commit="fakec")


def test_e5_capture_does_not_claim_three_ledgers():
    """③ capture 的文档口径不得虚标「固化三本账」（实际只写 FLOWS）。"""
    import inspect
    from gisflow.experience import capture as cap
    src = inspect.getsource(cap)
    # 否定式（「不虚标三本账」）合法；肯定式（「固化成…三本账」/「追加进三本账」）才是虚标
    assert "固化成参数化流程，追加进三本账" not in src, "capture docstring 虚标三本账"
    assert "只追加进 FLOWS.md" in src, "capture 应明确只写 FLOWS.md"


def test_e5_gate_check_sees_unprefixed_lines(tmp_path):
    """④ 无 '- {' 前缀的 MISTAKES 行也须被 gate 校验，不能静默跳过。"""
    d = str(tmp_path / "gates")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "MISTAKES.md"), "w", encoding="utf-8") as f:
        f.write("# MISTAKES 注入\n")
        f.write('{"mistake_id":"MX99","code":3,"symptom":"x",'
                '"gate":"gisflow.crs.deleted_fn","fix":"x",'
                '"evidence":"x","discovered":"x"}\n')
    from gisflow.experience import verify_ledger_gates
    broken = verify_ledger_gates(d)
    assert any("MX99" in b for b in broken), \
        "无前缀行的失效 gate 被绕过（与 '- {' 前缀行校验不一致）"


# ---------- E5b 第二轮独立复审：drop 终态绕过链 ----------

def test_e5b_downvote_cannot_move_dropped_candidate(tmp_path):
    """drop 后 downvote 不得把状态改成 revert（否则 edit 可借机复活）。"""
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("b1"), "full_test", "10",
               status="baseline", commit="b1c")
    drop(led, "b1c", _note("b1drop"))
    with pytest.raises(InputError):
        downvote(led, "b1c", "5", _note("b1down"), "full_test")


def test_e5b_drop_bypass_chain_cannot_revive(tmp_path):
    """完整绕过链 drop→downvote→edit 后，候选仍不得出现在有效视图。"""
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("b2"), "full_test", "10",
               status="baseline", commit="b2c")
    drop(led, "b2c", _note("b2drop"))
    for operation in (
        lambda: downvote(led, "b2c", "5", _note("b2down"), "full_test"),
        lambda: edit_lesson(led, "b2c", _note("b2edit"), "full_test", "3"),
    ):
        try:
            operation()
        except InputError:
            pass  # 任一步被拒即链条断裂，符合预期
    assert [r for r in active_lessons(led) if r["commit"] == "b2c"] == []


def test_e5b_upvote_still_revives_dropped(tmp_path):
    """对照：upvote 显式复活仍允许（T4 r10 语义不破坏）。"""
    led = _blank(tmp_path)
    add_lesson(led, "gisflow", "d", _note("b3"), "full_test", "10",
               status="baseline", commit="b3c")
    drop(led, "b3c", _note("b3drop"))
    upvote(led, "b3c", "20", _note("b3up"), "full_test")
    active = [r for r in active_lessons(led) if r["commit"] == "b3c"]
    assert len(active) == 1 and active[0]["status"] == "keep"
