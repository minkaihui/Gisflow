# -*- coding: utf-8 -*-
"""回归契约：README 首页必须对「不写代码的人」友好，且技术内容不被删掉。

背景：README 一度是 303 行纯开发者视角，GitHub 首页第一屏就把非技术用户挡在外面。
本测试把「顶层大白话 + 技术内容折叠保留 + 自包含启动卡」钉成机器可校验的约束，
防止以后有人为图省事把首页改回命令行大全、或直接删掉折叠区的技术文档。
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _readme():
    return (REPO / "README.md").read_text(encoding="utf-8")


def test_top_starts_with_plain_language_not_commands():
    """第一屏（<details> 之前）不许出现代码命令/参数，必须是人话。"""
    head = _readme().split("<details>", 1)[0]
    # 顶层唯一的命令是「发给 AI 的那句话」里的安装命令，允许出现 pip/READY；
    # 但禁止出现 CLI 参数、算子 ID、路径占位符这类开发者符号。
    for banned in ("--input-a", "--op erase", "--backend", "native:difference",
                   "xfail", "EXIT_", "assert_invariants"):
        assert banned not in head, "首页混入了开发者符号: %s" % banned
    for needed in ("先看这里（不用懂代码）", "你只要做 3 件事",
                   "发给 AI", "不写代码的人", "START-HERE.md", "怎么知道真的做成了"):
        assert needed in head, "首页大白话引导缺失: %s" % needed


def test_tech_docs_are_folded_not_deleted():
    """技术内容必须保留在折叠区，不能为了『简单』把信息删掉。"""
    txt = _readme()
    assert txt.count("<details>") == 1, "必须有且只有一个折叠区"
    assert txt.count("</details>") == 1, "折叠区必须闭合"
    assert txt.index("<details>") < txt.index("</details>")
    body = txt.split("<details>", 1)[1]
    for section in ("## 快速开始", "## 安装", "## 用户怎么用", "## AI 怎么用",
                    "## 三档方案", "## 四类证据与失败分流", "## 边界与诚实说明"):
        assert section in body, "折叠区技术章节被删: %s" % section


def test_start_here_card_is_self_contained_and_ships():
    """启动卡必须自包含（内联完整命令），且随 sdist / GitHub 仓库分发。"""
    p = REPO / "START-HERE.md"
    assert p.is_file() and p.stat().st_size > 0, "START-HERE.md 缺失或为空"
    txt = p.read_text(encoding="utf-8")
    for needed in ("发给 AI 的整段", "复制到这里结束", "python -m gisflow doctor",
                   "--dry-run", "PROBE", "manifest_xxx.json", "常见问题",
                   "github.com/minkaihui/Gisflow"):
        assert needed in txt, "启动卡缺关键内容: %s" % needed
    assert "不要自己偷偷调参数" in txt, "启动卡缺『被语义门禁拦下时不得绕过』纪律"
    assert "include" in (REPO / "MANIFEST.in").read_text(encoding="utf-8")
    assert "START-HERE.md" in (REPO / "MANIFEST.in").read_text(encoding="utf-8"), \
        "MANIFEST.in 未纳入启动卡，sdist 会漏发"


def test_local_card_matches_repo_card():
    """/workspace 那份交付卡与仓库卡字节一致，避免两份说明漂移。"""
    local = Path("/workspace/新对话启动卡.md")
    if not local.exists():
        return  # 换机器 clone 后本地卡不存在，跳过
    assert local.read_bytes() == (REPO / "START-HERE.md").read_bytes(), \
        "本地交付卡与仓库卡不一致，请重新同步"
