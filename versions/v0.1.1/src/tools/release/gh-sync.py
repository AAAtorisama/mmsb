#!/usr/bin/env python
"""把咩咩书编(fnmmeb)发布到 GitHub：根目录最新源码 + versions/<ver>/ 快照 + tag + Release + 附件。

与 alicesw / 咩咩书阁 的 gh-sync 一致的发版法：
- 凭据来自 Windows 凭据管理器(gh-get-token.py)，仅内存，不打印不落盘；
- Git Data API（blobs → tree → commit → ref），不 force push；
- versions/<ver>/ 只增不改（已发布且内容不同则拒绝）；
- tag / Release / 同名附件已存在则跳过（幂等）；
- 支持**空仓库**：无 main 分支时自动用首个提交 bootstrap；
- 上传后回读递归 tree，用本地 git blob sha 逐字节校验。

用法：
    python tools/release/gh-sync.py --owner AAAtorisama --repo mmsb
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
EXCLUDED_PREFIXES = ("versions/",)
REPO_ROOT = Path(__file__).resolve().parents[2]


def die(message: str) -> "None":
    sys.stderr.write(f"[gh-sync] 失败：{message}\n")
    raise SystemExit(1)


def read_token() -> str:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    script = Path(__file__).with_name("gh-get-token.py")
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    token = (result.stdout or "").strip()
    if result.returncode != 0 or not token:
        die("无法从凭据管理器读取 GitHub token（可用环境变量 GITHUB_TOKEN）")
    return token


class Client:
    def __init__(self, token, owner, repo):
        self.token = token
        self.owner = owner
        self.repo = repo

    def request(self, method, url, payload=None, raw=None, content_type="application/json", retries=4):
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
        last = ""
        for attempt in range(retries):
            req = urllib.request.Request(url, data=body, method=method)
            req.add_header("Authorization", f"Bearer {self.token}")
            req.add_header("Accept", "application/vnd.github+json")
            req.add_header("X-GitHub-Api-Version", "2022-11-28")
            req.add_header("User-Agent", "fnmmeb-release-sync")
            req.add_header("Content-Type", content_type)
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = resp.read()
                    return json.loads(data) if data else {}
            except urllib.error.HTTPError as error:
                text = error.read().decode("utf-8", "ignore")
                last = f"HTTP {error.code}: {text[:200]}"
                if error.code in (403, 429) and attempt + 1 < retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                if error.code in (404, 409):
                    return {"__status": error.code, "__body": text}
                die(f"{method} {url} -> {last}")
            except urllib.error.URLError as error:
                last = f"network: {error}"
                if attempt + 1 < retries:
                    time.sleep(1 + attempt)
                    continue
                die(f"{method} {url} {last}")
        die(f"{method} {url} 重试耗尽 {last}")


def git(*args):
    return subprocess.check_output(["git", "-c", "core.quotepath=false", *args], cwd=REPO_ROOT)


def tracked_files():
    """[(mode, path)]，来自 git 索引，排除 versions/。"""
    out = []
    raw = git("ls-files", "-s", "-z")
    for item in raw.split(b"\0"):
        if not item:
            continue
        meta, path = item.split(b"\t", 1)
        mode = meta.split()[0].decode()
        p = path.decode("utf-8", "surrogateescape")
        if p.startswith(EXCLUDED_PREFIXES):
            continue
        out.append((mode, p))
    return out


def blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def version_from_manifest() -> str:
    text = (REPO_ROOT / "manifest").read_text(encoding="utf-8")
    m = re.search(r"^version=(.+)$", text, re.MULTILINE)
    if not m:
        die("manifest 中找不到 version")
    return m.group(1).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", default="AAAtorisama")
    ap.add_argument("--repo", default="mmsb")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--version", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-assets", action="store_true")
    args = ap.parse_args()
    version = args.version or version_from_manifest()
    tag = f"v{version}"

    snapshot_prefix = f"versions/{tag}/src/"
    snap_readme = REPO_ROOT / "versions" / tag / "README.md"
    snap_manifest = REPO_ROOT / "versions" / tag / "MANIFEST.sha256"
    if not snap_readme.exists():
        die(f"缺少 {snap_readme.relative_to(REPO_ROOT)}")
    if not snap_manifest.exists():
        die(f"缺少 {snap_manifest.relative_to(REPO_ROOT)}")

    token = read_token()
    client = Client(token, args.owner, args.repo)

    local = {}
    for mode, path in tracked_files():
        full = REPO_ROOT / path
        if not full.is_file():
            die(f"文件缺失：{path}")
        local[path] = (mode, blob_sha(full))
    print(f"[gh-sync] 本地文件 {len(local)} 个 → {args.owner}/{args.repo}@{args.branch} :: {tag}")

    # base（空仓兼容）
    base_commit_sha = None
    base_tree_sha = None
    base_entries = {}
    ref = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/ref/heads/{args.branch}")
    if ref.get("__status") in (404, 409):
        print("[gh-sync] 空仓库：将以首个提交初始化分支")
    else:
        base_commit_sha = ref["object"]["sha"]
        base_commit = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/commits/{base_commit_sha}")
        base_tree_sha = base_commit["tree"]["sha"]
        base_tree = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/trees/{base_tree_sha}?recursive=1")
        base_entries = {it["path"]: it for it in base_tree.get("tree", [])}
        print(f"[gh-sync] base {base_commit_sha[:7]}")

    # 已发布快照不可覆盖
    conflicting = [snapshot_prefix + p for p, (_m, s) in local.items()
                   if base_entries.get(snapshot_prefix + p, {}).get("sha") not in (None, s)]
    if conflicting:
        tag_probe = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/ref/tags/{tag}")
        rel_probe = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/releases/tags/{tag}")
        if tag_probe.get("__status") not in (404, 409) or rel_probe.get("__status") not in (404, 409):
            die(f"{tag} 已发布且快照不同，拒绝覆盖：{conflicting[0]}")
        print(f"[gh-sync] 草稿快照存在差异（{len(conflicting)}），允许修正")

    existing_blobs = {it["sha"] for it in base_entries.values() if it.get("type") == "blob"}
    created = {}

    def ensure_blob(path_or_bytes, is_path=True):
        if is_path:
            data = (REPO_ROOT / path_or_bytes).read_bytes()
        else:
            data = path_or_bytes
        sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        if sha in existing_blobs or sha in created:
            created.setdefault(sha, sha)
            return sha
        if args.dry_run:
            created[sha] = sha
            return sha
        res = client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/git/blobs",
                             {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
        created[sha] = res["sha"]
        return res["sha"]

    tree_entries = []
    for path, (mode, _sha) in local.items():
        b = ensure_blob(path)
        tree_entries.append({"path": path, "mode": mode, "type": "blob", "sha": b})
        tree_entries.append({"path": snapshot_prefix + path, "mode": mode, "type": "blob", "sha": b})

    extra = {f"versions/{tag}/README.md": snap_readme,
             f"versions/{tag}/MANIFEST.sha256": snap_manifest}
    for remote_path, fp in extra.items():
        b = ensure_blob(fp)
        tree_entries.append({"path": remote_path, "mode": "100644", "type": "blob", "sha": b})

    # versions/README 索引
    index_path = REPO_ROOT / "versions" / "README.md"
    idx = index_path.read_text(encoding="utf-8") if index_path.exists() else "# 版本快照索引\n\n| 版本 | 日期 | 说明 | Release |\n|---|---|---|---|\n"
    if f"| {tag} |" not in idx:
        idx = idx.rstrip("\n") + f"\n| {tag} | {time.strftime('%Y-%m-%d')} | versions/{tag}/README.md | [Release](https://github.com/{args.owner}/{args.repo}/releases/tag/{tag}) |\n"
    idx_sha = ensure_blob(idx.encode("utf-8"), is_path=False)
    tree_entries.append({"path": "versions/README.md", "mode": "100644", "type": "blob", "sha": idx_sha})

    if args.dry_run:
        print(f"[gh-sync] dry-run：{len(tree_entries)} 个条目，未提交")
        return 0

    tree_payload = {"tree": tree_entries}
    if base_tree_sha:
        tree_payload["base_tree"] = base_tree_sha
    new_tree = client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/git/trees", tree_payload)
    commit_payload = {"message": f"release: {tag}", "tree": new_tree["sha"], "parents": ([base_commit_sha] if base_commit_sha else [])}
    commit = client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/git/commits", commit_payload)
    if base_commit_sha:
        up = client.request("PATCH", f"{API}/repos/{args.owner}/{args.repo}/git/refs/heads/{args.branch}",
                            {"sha": commit["sha"], "force": False})
        if up.get("__status") == 404:
            die("更新分支失败")
    else:
        client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/git/refs",
                       {"ref": f"refs/heads/{args.branch}", "sha": commit["sha"]})
    print(f"[gh-sync] commit {commit['sha'][:7]}，分支 {args.branch} 就绪")

    # tag
    t = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/ref/tags/{tag}")
    if t.get("__status") in (404, 409):
        client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/git/refs",
                       {"ref": f"refs/tags/{tag}", "sha": commit["sha"]})
        print(f"[gh-sync] tag {tag} 已创建")
    else:
        print(f"[gh-sync] tag {tag} 已存在，跳过")

    # Release
    rel = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/releases/tags/{tag}")
    if rel.get("__status") in (404, 409):
        rel = client.request("POST", f"{API}/repos/{args.owner}/{args.repo}/releases",
                             {"tag_name": tag, "name": tag, "body": snap_readme.read_text(encoding="utf-8"),
                              "draft": False, "prerelease": False})
        print(f"[gh-sync] Release {tag} 已创建")
    else:
        print(f"[gh-sync] Release {tag} 已存在，保持原样")

    # 附件
    if not args.skip_assets and rel.get("upload_url"):
        assets = {
            f"fnmmeb-source-{version}.zip": REPO_ROOT / ".build/release" / f"fnmmeb-source-{version}.zip",
            f"fnmmeb-{version}.fpk": REPO_ROOT / ".build/nas-runtime/out/fnmmeb.fpk",
        }
        existing = {a["name"] for a in client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/releases/{rel['id']}/assets")}
        for name, path in assets.items():
            if name in existing:
                print(f"[gh-sync] 附件 {name} 已存在，跳过")
                continue
            if not path.exists():
                die(f"缺少附件：{path}")
            url = rel["upload_url"].split("{")[0] + f"?name={name}"
            client.request("POST", url, raw=path.read_bytes(), content_type="application/octet-stream")
            print(f"[gh-sync] 附件 {name} 已上传（{path.stat().st_size} bytes）")

    # 回读校验
    fc = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/commits/{commit['sha']}")
    ft = client.request("GET", f"{API}/repos/{args.owner}/{args.repo}/git/trees/{fc['tree']['sha']}?recursive=1")
    remote = {it["path"]: it.get("sha") for it in ft.get("tree", [])}
    expected = {}
    for path in local:
        expected[path] = local[path][1]
        expected[snapshot_prefix + path] = local[path][1]
    for rp, fp in extra.items():
        data = fp.read_bytes()
        expected[rp] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    _ib = idx.encode("utf-8")
    expected["versions/README.md"] = hashlib.sha1(b"blob %d\0" % len(_ib) + _ib).hexdigest()
    bad = [f"{p} 期望 {s[:7]} 实际 {(remote.get(p) or 'missing')[:7]}" for p, s in expected.items() if remote.get(p) != s]
    if bad:
        for line in bad[:20]:
            sys.stderr.write(f"[gh-sync] 校验不一致：{line}\n")
        die(f"{len(bad)} 个文件校验不一致")
    print(f"[gh-sync] 校验通过：根目录 {len(local)} 文件 + {snapshot_prefix} 快照 + 文档")
    print(f"[gh-sync] 完成：https://github.com/{args.owner}/{args.repo}/releases/tag/{tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
