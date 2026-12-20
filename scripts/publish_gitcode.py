"""Publish/refresh a GitCode mirror release for the update fallback.

The GitCode source archive is NOT byte-identical to the GitHub release asset.
This script downloads the archive GitCode serves for the version tag, computes
its SHA-256, verifies the archive layout, and writes the digest into the
GitCode release body as:

    SHA256SUMS: <64hex>  fiw2-v<version>.zip

The workbench reads that marker when falling back from GitHub. Run this after
pushing the version tag to the GitCode repository.

Usage (token is read from FIW2_GITCODE_TOKEN, never from arguments):
    python scripts/publish_gitcode.py --version 0.5.5
    python scripts/publish_gitcode.py --version 0.5.5 --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.gitcode.com/api/v5"
UA = "fiw2-gitcode-publisher/1.0"


def _headers(token: str = "", json_body: bool = False) -> dict[str, str]:
    headers = {"User-Agent": UA, "Accept": "application/json" if json_body else "*/*"}
    if json_body:
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request(url: str, token: str = "", method: str = "GET", payload: dict | None = None) -> tuple[int, bytes]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=_headers(token, json_body=payload is not None))
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _changelog_section(version: str) -> str:
    try:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(rf"(?ms)^##\s+(?:\[)?v?{re.escape(version)}(?:\])?.*?(?=^##\s+|\Z)", text)
    return m.group(0).strip() if m else ""


def _release_body(version: str, sha256: str) -> str:
    section = _changelog_section(version)
    if section:
        # Keep the marker easy to find and easy for the updater to parse.
        section = re.sub(r"(?im)^\s*##\s+", "## ", section, count=1)
    lines = [
        f"## 固收工作台 v{version}（GitCode 镜像）",
        "",
        section or "GitCode 镜像发布。",
        "",
        "---",
        "GitCode 源码归档校验（更新备用源使用）：",
        f"SHA256SUMS: {sha256}  fiw2-v{version}.zip",
        "",
        f"GitHub 发布页：https://github.com/Bobby9527137/fixed-income-workbench-v2/releases/tag/v{version}",
    ]
    return "\n".join(lines)


def _download_archive(repo: str, tag: str, dest: Path, token: str = "") -> tuple[str, Path]:
    url = f"https://raw.gitcode.com/{repo}/archive/refs/heads/{tag}.zip"
    # GitCode only serves an anonymous tag archive after the Release exists;
    # authenticated downloads work before that, which lets us compute the
    # archive SHA-256 and put it into the new Release body in one pass.
    headers = _headers(token)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as fh:
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            fh.write(chunk)
    return url, dest


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default=(ROOT / "VERSION").read_text(encoding="utf-8").strip())
    parser.add_argument("--repo", default="")
    parser.add_argument("--dry-run", action="store_true", help="download + verify + show hash, do not create release")
    args = parser.parse_args()
    version = str(args.version).strip().lstrip("v")
    tag = "v" + version
    tools = json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))
    repo = str(args.repo or tools.get("update", {}).get("gitcodeRepo") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        print("无效或未配置 GitCode 仓库（tools.json update.gitcodeRepo）", file=sys.stderr)
        return 2
    token = os.environ.get("FIW2_GITCODE_TOKEN", "").strip()
    if not args.dry_run and not token:
        print("缺少环境变量 FIW2_GITCODE_TOKEN（GitCode 访问令牌）", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as td:
        dest = Path(td) / f"{tag}.zip"
        try:
            url, _ = _download_archive(repo, tag, dest, token)
        except Exception as exc:  # noqa: BLE001
            print(f"下载 GitCode 源码归档失败（确认标签 {tag} 已推送）: {exc}", file=sys.stderr)
            return 1
        sha = hashlib.sha256(dest.read_bytes()).hexdigest()
        try:
            with zipfile.ZipFile(dest) as zf:
                names = zf.namelist()
                version_files = [n for n in names if n.count("/") == 1 and n.endswith("/VERSION")]
                app_mains = [n for n in names if n.endswith("/app/main.py")]
                if not version_files or not app_mains:
                    raise RuntimeError("归档缺少 app/main.py 或 VERSION")
                got = zf.read(version_files[0]).decode("utf-8", "replace").strip()
                if got != version:
                    raise RuntimeError(f"归档 VERSION 不匹配：期望 {version}，实际 {got}")
        except Exception as exc:  # noqa: BLE001
            print(f"GitCode 源码归档结构校验失败: {exc}", file=sys.stderr)
            return 1
        print(f"archive: {url}")
        print(f"archive_sha256: {sha}")
        if args.dry_run:
            print(f"body marker: SHA256SUMS: {sha}  fiw2-v{version}.zip")
            return 0

        api_repo = f"{API}/repos/{repo}"
        release_url = f"{api_repo}/releases/tags/{tag}"
        status, raw = _request(release_url, token)
        body = _release_body(version, sha)
        if status == 200:
            try:
                current = json.loads(raw.decode("utf-8"))
            except Exception:  # noqa: BLE001
                current = {}
            current_body = str(current.get("body") or "")
            if f"SHA256SUMS: {sha}" in current_body:
                print("GitCode release 已存在且校验标记已是最新")
                print(f"release: https://gitcode.com/{repo}/releases/tag/{tag}")
                return 0
            # Try common update shapes; GitCode's public API may not expose a
            # release PATCH for every account/version.
            updated = False
            for method in ("PATCH", "PUT"):
                code, resp = _request(release_url, token, method=method, payload={"name": tag, "body": body})
                if code in (200, 201):
                    updated = True
                    break
            if not updated:
                print("GitCode release 已存在，但当前 API 未允许更新发行说明。请删除旧 Release 后重跑本脚本，或手动追加 SHA256SUMS 行。", file=sys.stderr)
                return 1
        elif status == 404:
            payload = {"tag_name": tag, "name": tag, "body": body, "prerelease": False,
                       "draft": False, "target_commitish": "main"}
            code, resp = _request(f"{api_repo}/releases", token, method="POST", payload=payload)
            if code not in (200, 201):
                print(f"创建 GitCode release 失败: HTTP {code} {resp[:300]!r}", file=sys.stderr)
                return 1
        else:
            print(f"查询 GitCode release 失败: HTTP {status} {raw[:300]!r}", file=sys.stderr)
            return 1

        status, raw = _request(release_url, token)
        try:
            saved = json.loads(raw.decode("utf-8")) if status == 200 else {}
        except Exception:  # noqa: BLE001
            saved = {}
        if f"SHA256SUMS: {sha}" not in str(saved.get("body") or ""):
            print("发布后校验失败：GitCode release 说明中没有写入 SHA256SUMS 标记", file=sys.stderr)
            return 1
        print(f"GitCode release: https://gitcode.com/{repo}/releases/tag/{tag}")
        print(f"SHA256SUMS: {sha}  fiw2-v{version}.zip")
        return 0


if __name__ == "__main__":
    sys.exit(main())
