#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gh_push.py —— 通过 GitHub API 把本地 HEAD 推到 origin（当 github.com 的 git 通道被网络拦截时使用）

用法：
  python tools/gh_push.py --dir .                  # 在仓库根目录执行
  python tools/gh_push.py --dir DeepResearch      # 或在上级目录执行
  （脚本只依赖 git 与标准库；凭据取自 git credential，不会写入 remote URL）

做的事：
  1. 从 git credential（GCM）取 github.com 凭据（不打印）
  2. 读取 origin 的 owner/repo、远端 main 当前提交（作为 parent）
  3. 用 `git ls-files` + `git cat-file HEAD:<path>` 构建 tree（内容取索引里的 LF 版本，避免 CRLF 差异）
  4. 用本地 HEAD 的作者/时间/信息创建 commit（parent=远端 main）
  5. 更新 refs/heads/main，并校验远端 blob 与本地 HEAD 完全一致
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def git(args, cwd):
    return subprocess.check_output(["git"] + args, cwd=cwd)


def parse_repo(url: str):
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+?)(?:\.git)?/?$", url.strip())
    if not m:
        raise SystemExit(f"[错误] 无法从 origin 解析 owner/repo: {url}")
    return m.group(1), m.group(2)


def ident_from_head(head_raw: str, prefix: str):
    line = [l for l in head_raw.split("\n") if l.startswith(prefix + " ")][0][len(prefix) + 1:]
    m = re.match(r"(.+) <(.+)> (\d+) ([+-]\d{4})$", line)
    name, email, ts, tz = m.groups()
    off = timedelta(hours=int(tz[:3]), minutes=int(tz[3:]) * (1 if tz[0] == "+" else -1))
    dt = datetime.fromtimestamp(int(ts), timezone(off))
    return {"name": name, "email": email, "date": dt.isoformat()}


def _rebuild_commit(c):
    """按 GitHub API 返回的提交信息重建 commit 原始对象（GitHub 存的 message 不含末尾换行）。"""
    a, cm = c["author"], c["committer"]

    def ts(iso):
        return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())

    for atz in ("+0800", "+0000"):
        for ctz in ("+0800", "+0000"):
            for trail in ("", "\n"):
                body = (f"tree {c['tree']['sha']}\n" + "".join(f"parent {p['sha']}\n" for p in c.get("parents", [])) +
                        f"author {a['name']} <{a['email']}> {ts(a['date'])} {atz}\n"
                        f"committer {cm['name']} <{cm['email']}> {ts(cm['date'])} {ctz}\n\n"
                        f"{c['message'].rstrip(chr(10))}{trail}")
                raw = body.encode("utf-8")
                if hashlib.sha1(b"commit %d\0" % len(raw) + raw).hexdigest() == c["sha"]:
                    return body
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".", help="git 仓库目录")
    args = ap.parse_args()
    cwd = str(Path(args.dir).resolve())

    origin = git(["remote", "get-url", "origin"], cwd).decode().strip()
    owner, repo = parse_repo(origin)
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=20,
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), cwd=cwd)
    creds = dict(l.split("=", 1) for l in p.stdout.splitlines() if "=" in l)
    tok = creds.get("password")
    if not tok:
        raise SystemExit("[错误] 未能从凭据管理器取得 github.com 凭据")
    H = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
         "User-Agent": "wb", "Content-Type": "application/json"}

    def req(method, path, data=None):
        r = urllib.request.Request("https://api.github.com" + path, method=method,
                                   data=json.dumps(data).encode() if data is not None else None, headers=H)
        try:
            with urllib.request.urlopen(r, timeout=120) as resp:
                body = resp.read().decode()
                return resp.status, json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()[:400]

    local_sha = git(["rev-parse", "HEAD"], cwd).decode().strip()
    s, ref = req("GET", f"/repos/{owner}/{repo}/git/ref/heads/main")
    parent = ref["object"]["sha"] if s == 200 else None
    print(f"[i] {owner}/{repo} | local HEAD {local_sha[:10]} | remote main {(parent or 'none')[:10]}")
    if parent == local_sha:
        print("[i] 远端已是最新，无需推送"); return
    if parent:
        local_parent = git(["rev-parse", "HEAD~1"], cwd).decode().strip() if _has_parent(cwd) else None
        if local_parent != parent:
            raise SystemExit(f"[错误] 本地父提交 {local_parent} 与远端 main {parent} 不一致，请先同步历史")
        parent_list = [parent]
    else:
        parent_list = []

    files = [f for f in git(["ls-files", "-z"], cwd).decode().split("\0") if f]
    items = []
    for f in files:
        raw = git(["cat-file", "-p", f"HEAD:{f}"], cwd)
        items.append({"path": f, "mode": "100644", "type": "blob", "content": raw.decode("utf-8")})
    s, t = req("POST", f"/repos/{owner}/{repo}/git/trees", {"tree": items})
    if s != 201:
        raise SystemExit(f"[错误] 创建 tree 失败: {s} {t}")

    head_raw = git(["cat-file", "-p", "HEAD"], cwd).decode("utf-8")
    msg = head_raw.split("\n\n", 1)[1].rstrip("\n")
    s, c = req("POST", f"/repos/{owner}/{repo}/git/commits", {
        "message": msg, "tree": t["sha"], "parents": parent_list,
        "author": ident_from_head(head_raw, "author"), "committer": ident_from_head(head_raw, "committer")})
    if s != 201:
        raise SystemExit(f"[错误] 创建 commit 失败: {s} {c}")

    s, r = req("PATCH", f"/repos/{owner}/{repo}/git/refs/heads/main", {"sha": c["sha"], "force": False})
    if s != 200:
        raise SystemExit(f"[错误] 更新 main 失败: {s} {r}")
    print(f"[ok] remote main -> {c['sha'][:10]}（{len(items)} 个文件）")

    # GitHub 存的 commit message 不含末尾换行，本地 git commit 会带 → 把本地 HEAD 归一化为远端对象，保持 SHA 一致
    if c["sha"] != local_sha:
        s, rc = req("GET", f"/repos/{owner}/{repo}/git/commits/{c['sha']}")
        rebuilt = _rebuild_commit(rc) if s == 200 else None
        if rebuilt:
            obj = subprocess.check_output(["git", "hash-object", "-t", "commit", "-w", "--stdin"],
                                          input=rebuilt.encode(), cwd=cwd).decode().strip()
            if obj == c["sha"]:
                subprocess.call(["git", "update-ref", "refs/heads/main", obj], cwd=cwd)
                subprocess.call(["git", "reset", "--hard", "-q", obj], cwd=cwd)
                local_sha = obj
                print(f"[i] 本地 HEAD 已归一化为远端提交 {obj[:10]}")
        if local_sha != c["sha"]:
            print("[警告] 本地与远端提交 SHA 仍不一致（内容一致），下次推送前需对齐历史")

    # 校验：远端 blob 与本地 HEAD 完全一致
    s, rt = req("GET", f"/repos/{owner}/{repo}/git/trees/main?recursive=1")
    remote = {e["path"]: (e["mode"], e["sha"]) for e in rt["tree"] if e["type"] == "blob"}
    local = {}
    for line in git(["ls-tree", "-r", "-z", "HEAD"], cwd).decode("utf-8").split("\0"):
        if line.strip():
            meta, path = line.split("\t", 1); mode, _, sha = meta.split(); local[path] = (mode, sha)
    print(f"[check] remote blobs {len(remote)} | local {len(local)} | identical: {remote == local}")
    if remote != local:
        raise SystemExit("[错误] 远端内容与本地不一致")
    subprocess.call(["git", "update-ref", "refs/remotes/origin/main", local_sha], cwd=cwd)


def _has_parent(cwd):
    try:
        git(["rev-parse", "HEAD~1"], cwd); return True
    except subprocess.CalledProcessError:
        return False


if __name__ == "__main__":
    main()
