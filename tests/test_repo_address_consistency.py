# -*- coding: utf-8 -*-
"""T5 模块 4：文档分发的仓库地址必须与远端真实 full_name 一致。

远端实测（匿名 GET api.github.com/repos/minkaihui/ceshi）：
  full_name = minkaihui/Gisflow（公开、main 分支）；`ceshi` 只是 301 跳转的旧名。
旧名会坑两处：① 国内镜像嵌套式写法 gitclone.com/github.com/minkaihui/ceshi
通常不跟随 301；② 文档自相矛盾（一处说 ceshi 一处说 Gisflow）。

本测试把所有对外分发的地址钉成 Gisflow，禁止裸 ceshi 残留（除 ARCHITECTURE
的任务历史行——那记录的是「从 ceshi 改成 Gisflow」这件事实本身）。
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# 对外分发、会被用户/AI 直接复制的文件
DISTRIBUTED = (
    "README.md", "START-HERE.md", "INDEX.md", "pyproject.toml",
    "docs/国内下载与安装.md", "scripts/publish_to_github.py",
)
# 注：本测试文件自身含 ceshi 字面（用于断言「不许残留 ceshi」），
# 不能列进被检查对象——那是自指误报，不是真的对外安装命令。


def test_all_distributed_files_point_to_gisflow():
    """对外文件不得残留裸 ceshi 仓库地址，且至少含真实名 Gisflow。"""
    offenders = []
    for rel in DISTRIBUTED:
        txt = (REPO / rel).read_text(encoding="utf-8")
        if "minkaihui/ceshi" in txt or "cd ceshi" in txt or "./ceshi" in txt:
            offenders.append(rel)
    assert not offenders, "对外文件仍残留旧仓库名 ceshi: %s" % offenders
    for rel in DISTRIBUTED:
        txt = (REPO / rel).read_text(encoding="utf-8")
        assert "minkaihui/Gisflow" in txt, "%s 缺真实仓库名 Gisflow" % rel


def test_publish_script_defaults_to_gisflow():
    """发布脚本默认目标仓库必须是 Gisflow，不是旧名。"""
    txt = (REPO / "scripts" / "publish_to_github.py").read_text(encoding="utf-8")
    assert 'default="minkaihui/Gisflow"' in txt, "发布脚本默认仓库未改为 Gisflow"
    assert 'default="minkaihui/ceshi"' not in txt


def test_mirror_url_uses_gisflow():
    """国内镜像的嵌套式写法必须指向 Gisflow，否则 301 不跟随会失效。"""
    txt = (REPO / "docs" / "国内下载与安装.md").read_text(encoding="utf-8")
    assert "gitclone.com/github.com/minkaihui/Gisflow" in txt, \
        "镜像回退链仍指向旧名 ceshi（代理通常不跟随 301）"
    bare = "gitclone.com/minkaihui/Gisflow"
    if bare in txt:
        assert "not found" in txt, "裸替换链接必须标注会失败"


def test_local_card_matches_repo_card_after_address_fix():
    """地址修复后本地启动卡仍须与仓库卡字节一致。"""
    local = Path("/workspace/新对话启动卡.md")
    if not local.exists():
        return
    assert local.read_bytes() == (REPO / "START-HERE.md").read_bytes(), \
        "本地交付卡与仓库卡不一致"
