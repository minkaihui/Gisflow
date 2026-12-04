# -*- coding: utf-8 -*-
"""把本仓库文件树发布到 GitHub（REST Git Data API，不依赖 git push）。

适用场景：
  1. 当前环境的 GitHub App 授权缺 contents:write 时，用本机完整凭据的 PAT 发布；
  2. 换一台机器 / 换一个 AI 时，直接跑这个脚本，不靠任何对话记忆。

用法：
    export GITHUB_TOKEN=<你的 GitHub Personal Access Token，需 repo 权限>
    python scripts/publish_to_github.py --repo minkaihui/Gisflow
    python scripts/publish_to_github.py --repo minkaihui/Gisflow --dry-run

也可用 `gh auth token` 自动提供 token（等价于上面 export）。
脚本绝不打印 token、绝不把 token 写进任何文件。

为什么用 Git Data API 而不是 git push：
    git push over HTTPS 在部分网络环境不可用；REST API 走 api.github.com 通常可达。
    流程：逐文件 blob -> 全新 tree -> 无 parent 根 commit -> force 更新分支 ref。
    新 tree 不含旧文件，旧 commit 不可达，等价于把废弃仓库内容整体替换。
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("缺少 requests：先执行 pip install requests")

API = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]

EXCLUDE_PARTS = {"__pycache__", ".git", "data", "build", "dist",
                 ".pytest_cache", ".venv", ".egg-info"}
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".whl", ".gz")


def get_token(explicit=""):
    if explicit:
        return explicit.strip()
    env = os.environ.get("GITHUB_TOKEN", "").strip()
    if env:
        return env
    try:
        r = subprocess.run(["gh", "auth", "token"], capture_output=True,
                           text=True, timeout=15)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    sys.exit("未找到 GITHUB_TOKEN。请 export GITHUB_TOKEN=<PAT> 或先执行 gh auth login")


def make_session(token):
    s = requests.Session()
    s.headers.update({
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "gisflow-publisher",
    })
    return s


MAX_RETRY = 8


def call(s, method, path, **kw):
    url = path if path.startswith("http") else API + path
    last = None
    for attempt in range(MAX_RETRY):
        try:
            r = s.request(method, url, timeout=30, **kw)
        except requests.RequestException as e:
            last = "网络异常 %s" % type(e).__name__
            time.sleep(min(1.0 + attempt * 0.8, 5.0))  # 递增退避，弱网下不过早放弃
            continue
        if r.status_code in (200, 201, 202, 204):
            return r
        if r.status_code == 403 and "Resource not accessible by integration" in r.text:
            raise RuntimeError(
                "403 Resource not accessible by integration：当前 token 是 GitHub App "
                "user-to-server token，App 未被授予 contents:write。"
                "请改用具有 repo 权限的 PAT，或在连接器设置里重新授权并勾选仓库内容读写。")
        if r.status_code >= 500 or r.status_code == 429:
            last = "HTTP %s" % r.status_code
            time.sleep(min(2.0 + attempt, 6.0))
            continue
        raise RuntimeError("%s %s -> HTTP %s: %s" %
                           (method, url, r.status_code, r.text[:400]))
    raise RuntimeError("%s %s %d 次重试仍失败: %s" % (method, url, MAX_RETRY, last))


def collect_files():
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if set(rel.parts) & EXCLUDE_PARTS:
            continue
        if any(x.endswith(".egg-info") for x in rel.parts):
            continue
        if p.name.endswith(EXCLUDE_SUFFIX):
            continue
        out.append((rel.as_posix(), p))
    return out


def main():
    ap = argparse.ArgumentParser(description="发布 gisflow 仓库文件树到 GitHub")
    ap.add_argument("--repo", default="minkaihui/Gisflow", help="目标仓库 owner/name")
    ap.add_argument("--branch", default="", help="目标分支，默认用仓库现有默认分支")
    ap.add_argument("--token", default="", help="不推荐；优先用 GITHUB_TOKEN 环境变量")
    ap.add_argument("--dry-run", action="store_true", help="只列出文件并预检权限，不写任何内容")
    ns = ap.parse_args()

    token = get_token(ns.token)
    files = collect_files()
    print("文件数: %d（已排除运行产物与缓存）" % len(files))
    print("token: 已加载，长度 %d，前缀 %s（值不打印）" % (len(token), token[:4]))

    s = make_session(token)
    owner, name = ns.repo.split("/", 1)
    base = "/repos/%s/%s" % (owner, name)
    info = call(s, "GET", base).json()
    branch = ns.branch or info["default_branch"]
    print("目标: %s  分支: %s" % (info["full_name"], branch))
    print("仓库权限视图: %s" % info.get("permissions"))

    if ns.dry_run:
        print("\n[DRY-RUN] 待上传文件：")
        for rel, _ in files:
            print("   ", rel)
        print("[DRY-RUN] 未创建任何 blob / tree / commit / ref")
        return 0

    # 权限预检：先尝试一个极小的 blob，失败时给出明确原因，不留下半成品
    print("\n[0/4] 权限预检 ...")
    probe = call(s, "POST", base + "/git/blobs",
                 json={"content": base64.b64encode(b"").decode(), "encoding": "base64"})
    print("   contents:write 可用（blob=%s）" % probe.json()["sha"][:8])

    print("[1/4] 创建 blobs ...")
    tree = []
    for i, (rel, path) in enumerate(files, 1):
        content = base64.b64encode(path.read_bytes()).decode("ascii")
        sha = call(s, "POST", base + "/git/blobs",
                   json={"content": content, "encoding": "base64"}).json()["sha"]
        tree.append({"path": rel, "mode": "100644", "type": "blob", "sha": sha})
        if i % 10 == 0 or i == len(files):
            print("   %d/%d" % (i, len(files)))

    print("[2/4] 创建全新 tree ...")
    tree_sha = call(s, "POST", base + "/git/trees", json={"tree": tree}).json()["sha"]

    print("[3/4] 创建根 commit ...")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    who = {"name": owner, "email": owner + "@users.noreply.github.com", "date": now}
    commit_sha = call(s, "POST", base + "/git/commits", json={
        "message": "gisflow 3.5.0: 文档分发地址统一为 Gisflow（T5）\n\n"
                   "新增 capture 子命令与 experience/ 三本 append-only 账"
                   "（FLOWS/MISTAKES/LESSONS），把一次成功执行变成下次可读、"
                   "可复用的事实；规避规则绑定真实执行前门禁并有加载期校验，"
                   "否决在线归纳与自动固化（ADR-10/11）。落盘 ARCHITECTURE.md 唯一真理源。"
                   "对外安装地址统一为远端真实名 minkaihui/Gisflow（含国内镜像回退链）；含 3.4 棘轮淘汰、3.3 执行期门禁与 3.1 的 7 项语义修复。",
        "tree": tree_sha, "author": who, "committer": who, "parents": [],
    }).json()["sha"]

    print("[4/4] 更新 refs/heads/%s ..." % branch)
    ref = base + "/git/refs/heads/" + branch
    chk = s.get(API + ref, timeout=25)
    if chk.status_code == 200:
        call(s, "PATCH", ref, json={"sha": commit_sha, "force": True})
    else:
        call(s, "POST", base + "/git/refs",
             json={"ref": "refs/heads/" + branch, "sha": commit_sha})

    print("\n=== 验证 ===")
    d = call(s, "GET", base).json()
    print("仓库: %s | 默认分支: %s | URL: %s" %
          (d["full_name"], d["default_branch"], d["html_url"]))
    rd = call(s, "GET", base + "/contents/README.md").json()
    text = base64.b64decode(rd["content"]).decode("utf-8")
    print("README.md: %d 字节 | 首行: %s" % (len(text), text.splitlines()[0]))
    t = call(s, "GET", base + "/git/trees/" + commit_sha,
             params={"recursive": "1"}).json()
    remote = sorted(x["path"] for x in t.get("tree", []) if x["type"] == "blob")
    local = sorted(rel for rel, _ in files)
    missing = [x for x in local if x not in remote]
    extra = [x for x in remote if x not in local]
    print("远端 %d 个文件 | 本地 %d 个 | 缺失 %s | 多余 %s" %
          (len(remote), len(local), missing, extra))
    assert not missing and not extra, "文件树不一致"
    leaked = [rel for rel, p in files if token.encode() in p.read_bytes()]
    assert not leaked, "token 出现在待上传文件中: %s" % leaked
    print("token 泄漏检查: 通过")
    print("\n发布完成: %s" % d["html_url"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
