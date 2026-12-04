# -*- coding: utf-8 -*-
"""回归契约：国内下载/安装的镜像回退方案必须合规、可校验、随包分发。

背景：国内直连 github.com 常 502/超时，是「不懂代码的人」装不上的最大坑。
用 github-mirror-downloader 技能产出的能力固化成仓库内文档 + README 入口 +
启动卡提示。本测试把技能的红线（官方源优先、嵌套式镜像、先验证、下载后校验、
私有库禁用、可用性以实测为准）钉成机器可校验约束，防止以后被改坏或删除。
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "国内下载与安装.md"


def test_domestic_install_doc_exists_and_ships():
    """文档存在、非空，且 MANIFEST.in 会把 docs/*.md 打进 sdist。"""
    assert DOC.is_file() and DOC.stat().st_size > 0, "国内下载说明缺失或为空"
    manifest = (REPO / "MANIFEST.in").read_text(encoding="utf-8")
    assert "recursive-include docs *.md" in manifest, "docs 未纳入 sdist，国内用户拿不到备用说明"


def test_official_source_first_mirror_as_fallback_only():
    """官方源必须先出现；镜像必须明确标注为『回退』，不能当默认。"""
    txt = DOC.read_text(encoding="utf-8")
    i_official = txt.find("github.com/minkaihui/Gisflow")
    i_mirror = txt.find("gitclone.com")
    assert i_official != -1 and i_mirror != -1, "官方源或镜像串缺失"
    assert i_official < i_mirror, "官方源必须排在镜像之前"
    for phrase in ("仅当 A、B 都连不上", "官方源永远排第一", "不假设任何镜像一定可用"):
        assert phrase in txt, "缺少『官方优先/镜像仅回退/不假设可用』红线: %s" % phrase


def test_nested_mirror_url_and_no_bare_replacement():
    """镜像必须是嵌套式 gitclone.com/github.com/<path>；不能是简单域名替换。"""
    txt = DOC.read_text(encoding="utf-8")
    assert "https://gitclone.com/github.com/minkaihui/Gisflow" in txt, "缺正确的嵌套式镜像链接"
    # 错误形式只允许作为『会报错』的反例出现一次，且必须带 not found 说明
    bare = "https://gitclone.com/minkaihui/Gisflow"
    if bare in txt:
        assert "not found" in txt, "出现了裸替换链接却没说明它会失败"


def test_verify_before_download_and_checksum_after():
    """技能红线：先 git ls-remote 验证，下载后 commit 校验。"""
    txt = DOC.read_text(encoding="utf-8")
    assert "git ls-remote" in txt, "缺『使用前验证镜像存活』命令"
    assert "log -1 --format=%H" in txt, "缺『下载后 commit 完整性校验』命令"
    assert "私有 / 敏感仓库" in txt, "缺私有库禁用公开镜像的安全提示"
    assert "完整性校验" in txt


def test_offline_wheel_fallback_and_honest_measurement():
    """离线包兜底 + 本环境实测记录必须诚实标注（不把镜像说成保证可用）。"""
    txt = DOC.read_text(encoding="utf-8")
    assert "gisflow-3.5.0-py3-none-any.whl" in txt, "缺离线 .whl 兜底"
    assert "完全不碰网络" in txt or "零网络" in txt
    assert "502" in txt and "packfile" in txt, "缺本环境实测失败记录（诚实边界）"
    assert "以你本机实测为准" in txt or "取决于你本机的网络" in txt


def test_readme_and_card_point_to_the_doc():
    """大白话版 README 与发给 AI 的启动卡都要能走到这条备用路径。"""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    card = (REPO / "START-HERE.md").read_text(encoding="utf-8")
    assert "docs/国内下载与安装.md" in readme, "README 首页未指向国内下载说明"
    assert "docs/国内下载与安装.md" in card, "启动卡未告诉新对话的 AI 有镜像/离线回退"
    # 首页大白话区（折叠前）也要有引导，不能只藏在折叠技术区
    head = readme.split("<details>", 1)[0]
    assert "国内下载与安装" in head, "首页大白话区缺『国内装不上』的引导"
