# -*- coding: utf-8 -*-
"""T4 模块 3：LESSONS 棘轮淘汰闭环（方案 4.2 验收口径 3）。

规格真源：ARCHITECTURE.md §6（LESSON 9 列、稳定键 timestamp+commit）、
§6.1 INV-1（append-only 含 drop 老行可读）、方案 4.2(3)（keep 严格优于基线、
drop 无残留）、ADR-11（操作人显式触发、禁止自改自评）。

血缘设计：LESSONS.tsv 保持 9 列 darwin 兼容，不能加 parent 列。
用 commit 列作候选 ID、timestamp 区分同一候选的多次状态变更；
add/upvote/downvote/edit/drop 一律追加新行，active_lessons() 取每个 commit
的最新行并排除 drop/revert——历史可读、有效视图干净（drop 无残留）。

先 RED，再 GREEN。末尾保留不依赖新接口的对照组。
"""
import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from gisflow.errors import InputError  # noqa: E402
from gisflow.experience import Ledger  # noqa: E402


def _api():
    import gisflow.experience as e
    return e


NEEDED = ("add_lesson", "edit_lesson", "upvote", "downvote", "drop",
          "active_lessons")


def _led(tmp_path):
    return Ledger(str(tmp_path / "experience"))


def _active_for(e, led, commit):
    """按 commit 取有效视图条目（账本含 seed 的 baseline 行，不能假设唯一）。"""
    return [r for r in e.active_lessons(led) if r.get("commit") == commit]


def _seed(tmp_path):
    """先 add 一个 baseline 候选，返回 commit。"""
    e = _api()
    led = _led(tmp_path)
    e.add_lesson(led, skill="gisflow", dimension="整体架构",
                 note="pytest 全套回归", eval_mode="full_test",
                 new_score="76.6", status="baseline", commit="cand1")
    return led


# ---------- RED：接口存在 ----------

def test_t4_r1_api_exists():
    e = _api()
    for name in NEEDED:
        assert hasattr(e, name), "experience.py 缺 %s（T4 未实现）" % name


# ---------- RED：add / active ----------

def test_t4_r2_add_then_active(tmp_path):
    e = _api()
    assert hasattr(e, "add_lesson"), "前提接口不存在"
    led = _seed(tmp_path)
    active = _active_for(e, led, "cand1")
    assert len(active) == 1
    assert active[0]["status"] == "baseline"


def test_t4_r3_add_requires_evidence_note(tmp_path):
    e = _api()
    lead = _led(tmp_path)
    with pytest.raises(InputError):
        e.add_lesson(lead, skill="gisflow", dimension="x", note="感觉变好了",
                     eval_mode="full_test", new_score="80", status="baseline",
                     commit="c1")


# ---------- RED：upvote 严格棘轮 ----------

def test_t4_r4_upvote_strict_ratchet(tmp_path):
    e = _api()
    led = _seed(tmp_path)
    e.upvote(led, commit="cand1", new_score="82.0",
             note="tests/test_x.py RED→GREEN", eval_mode="full_test")
    active = _active_for(e, led, "cand1")
    assert len(active) == 1
    assert active[0]["status"] == "keep"
    assert float(active[0]["new_score"]) == 82.0
    assert float(active[0]["old_score"]) == 76.6


def test_t4_r5_upvote_equal_or_lower_rejected(tmp_path):
    e = _api()
    led = _seed(tmp_path)
    with pytest.raises(InputError):
        e.upvote(led, commit="cand1", new_score="76.6",
                 note="tests/x.py", eval_mode="full_test")
    with pytest.raises(InputError):
        e.upvote(led, commit="cand1", new_score="70.0",
                 note="tests/x.py", eval_mode="full_test")


def test_t4_r6_upvote_rejects_self_reported_old_score(tmp_path):
    """old_score 必须取账本最新值，不能由调用方自报（防自改自评）。"""
    e = _api()
    led = _seed(tmp_path)
    with pytest.raises(TypeError):
        # 接口不接受 old_score 参数；若接受则调用方可能伪造基线
        e.upvote(led, commit="cand1", new_score="82", old_score="10",
                 note="tests/x.py", eval_mode="full_test")


# ---------- RED：downvote / drop 无残留 ----------

def test_t4_r7_downvote_not_in_active(tmp_path):
    e = _api()
    led = _seed(tmp_path)
    e.downvote(led, commit="cand1", new_score="70.0",
               note="tests/x.py 变慢", eval_mode="full_test")
    assert _active_for(e, led, "cand1") == [], "revert 不应进有效视图"


def test_t4_r8_drop_keeps_history_but_removes_from_active(tmp_path):
    e = _api()
    led = _seed(tmp_path)
    e.drop(led, commit="cand1", note="重复候选，合并到 cand2")
    all_rows = led.read_all("lessons")
    assert any(r["status"] == "drop" for r in all_rows), "drop 行必须仍可读（INV-1）"
    assert any(r["status"] == "baseline" for r in all_rows), "老行不能被覆盖"
    assert _active_for(e, led, "cand1") == [], "drop 后该候选有效视图必须无残留"


def test_t4_r9_drop_unknown_commit_rejected(tmp_path):
    e = _api()
    led = _led(tmp_path)
    with pytest.raises(InputError):
        e.drop(led, commit="never-existed", note="x")


def test_t4_r10_drop_then_re_add_is_new_lineage(tmp_path):
    """drop 后重加同名 commit 应作为新 lineage 复活，不残留旧 drop 状态。"""
    e = _api()
    led = _seed(tmp_path)
    e.drop(led, commit="cand1", note="丢弃")
    e.upvote(led, commit="cand1", new_score="85.0",
             note="tests/x.py 复活", eval_mode="full_test")
    active = _active_for(e, led, "cand1")
    assert len(active) == 1 and active[0]["status"] == "keep", active


# ---------- RED：edit 不覆盖历史 ----------

def test_t4_r11_edit_appends_not_overwrites(tmp_path):
    e = _api()
    led = _seed(tmp_path)
    before = len(led.read_all("lessons"))
    e.edit_lesson(led, commit="cand1", dimension="整体架构",
                  note="修正证据：补 with/without 对照", eval_mode="full_test",
                  new_score="76.6", status="baseline")
    rows = led.read_all("lessons")
    assert len(rows) == before + 1, "edit 必须追加新行"
    assert any(r["note"] == "pytest 全套回归" for r in rows), "历史 note 被覆盖"


# ---------- RED：CLI 子命令 ----------

def test_t4_r12_cli_lesson_subcommand():
    from gisflow.cli import build_parser
    p = build_parser()
    ns = p.parse_args(["lesson", "--action", "drop", "--commit", "cand1",
                       "--experience", "/tmp/exp", "--note", "重复候选"])
    assert ns.action == "drop" and ns.commit == "cand1"


# ---------- 对照组：不依赖新接口，RED 阶段就应 PASS ----------

def test_control_read_all_still_returns_all_history(tmp_path):
    e = _api()
    led = _led(tmp_path)
    row = dict(zip(e.LESSON_COLUMNS,
                   ["2026-12-04T00:00:00+0800", "c0", "gisflow", "-", "76.6",
                    "drop", "维度", "pytest 全套回归", "dry_run"]))
    assert led.append("lessons", row) is True
    rows = led.read_all("lessons")
    assert any(r["commit"] == "c0" for r in rows), "老接口 read_all 不该被破坏"
    assert any(r["commit"] == "baseline" for r in rows), "seed 历史行必须仍在"


def test_control_verify_evidence_unchanged():
    e = _api()
    good = dict(zip(e.LESSON_COLUMNS,
                    ["2026-12-04T00:00:00+0800", "c1", "gisflow", "-", "76.6",
                     "baseline", "维度", "pytest 全套回归", "dry_run"]))
    assert e.verify_evidence(good, "lessons") == []
