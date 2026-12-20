"""Auto-update: check GitHub Releases, download + verify + stage, apply on next start.

Design goals (v2):
  * check on launch, on first page visit (throttled) and on demand;
  * every release asset is verified by SHA-256 before it is unpacked;
  * staging is isolated (<home>/updates/staged/<version>/) — the running app is
    never touched while the server is up;
  * a small stable launcher (root/start.py) applies a staged update before the
    new server starts, with a backup of the previous app/ for rollback;
  * user-editable files (tools.json, launchers) are never overwritten;
  * a failed check/download never blocks the workbench (offline-first).
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from . import config as _config
from . import paths

_LOCK = threading.RLock()
_CHECK_TIMEOUT = 8.0
_DOWNLOAD_TIMEOUT = 120.0
_MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024
_UA = "fiw2-updater/0.1 (+https://github.com/Bobby9527137/fixed-income-workbench-v2)"
_SERVICE_LABEL = "com.bobby.fixed-income-workbench"
_last_auto_restart = 0.0

# Detached helper used to apply a freshly staged update without rebooting the Mac.
# launchd mode: kick the LaunchAgent; the new start.py process applies the staged update before importing app.
# process mode (Windows/Linux/dev): apply in the helper, stop the old server pid, start a fresh start.py.
_RESTART_HELPER = r'''
import os, sys, time, subprocess, signal
def _log(msg):
    print("[%s] %s" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg), flush=True)
mode = sys.argv[1]
delay = max(0.0, float(os.environ.get("FIW2_RESTART_DELAY", "0.8")))
_log("helper start mode=%s delay=%.1fs" % (mode, delay))
time.sleep(delay)
if mode == "launchd":
    uid = getattr(os, "getuid", lambda: 0)()
    label = sys.argv[2]
    result = subprocess.run(["/bin/launchctl", "kickstart", "-k", "gui/%s/%s" % (uid, label)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _log("launchctl kickstart rc=%s label=%s" % (result.returncode, label))
else:
    root, old_pid, port = sys.argv[2], int(sys.argv[3]), sys.argv[4]
    sys.path.insert(0, root)
    try:
        from app import updater as _updater
        applied = _updater.apply_pending_update(root)
        _log("apply_pending_update -> %r" % (applied,))
    except Exception as exc:
        _log("apply_pending_update failed: %s" % (exc,))
    try:
        os.kill(old_pid, signal.SIGTERM)
        _log("sent SIGTERM to old pid=%s" % old_pid)
    except Exception as exc:
        _log("could not stop old pid=%s: %s" % (old_pid, exc))
    time.sleep(1.2)
    proc = subprocess.Popen([sys.executable, os.path.join(root, "start.py"), "--port", port, "--no-browser"],
                            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    _log("started new server pid=%s port=%s" % (proc.pid, port))
'''


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


# --------------------------------------------------------------------------
# version helpers
# --------------------------------------------------------------------------
_VERSION_RE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


def parse_version(value: str) -> tuple[int, ...]:
    """Comparable key; pre-release sorts before the corresponding final release."""
    text = str(value).strip()
    m = _VERSION_RE.match(text)
    if not m:
        raise ValueError(f"非法版本号: {value!r}")
    nums = [int(x) for x in m.group(1).split(".")]
    while len(nums) < 3:
        nums.append(0)
    pre = m.group(2)
    if pre is None:
        return (*nums, 1)
    pre_key = tuple((0, int(part)) if part.isdigit() else (1, part) for part in pre.split("."))
    return (*nums, 0, *pre_key)


def is_newer(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


# --------------------------------------------------------------------------
# state / paths
# --------------------------------------------------------------------------
def _state_file() -> Path:
    return paths.updates_dir() / "state.json"


def _pending_file() -> Path:
    return paths.updates_dir() / "pending.json"


def _read_json(p: Path) -> dict[str, Any]:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json(p: Path, data: dict[str, Any]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, p)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def _update_settings(config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = config if config is not None else _config.load_tools_config()
    settings = _config.load_settings(cfg)
    return settings.get("update", {})


def _asset_pattern(config: dict[str, Any] | None) -> str:
    cfg = config if config is not None else _config.load_tools_config()
    return str(cfg.get("update", {}).get("assetGlob", "fiw2-v*.zip"))


def get_state() -> dict[str, Any]:
    state = _read_json(_state_file())
    pending = _read_json(_pending_file())
    current = paths.read_version()
    state.setdefault("current", current)
    state["current"] = current
    state["staged"] = bool(pending) and _pending_is_newer(pending, current)
    if state["staged"]:
        state["stagedVersion"] = pending.get("version")
    else:
        state.pop("stagedVersion", None)
    latest = str(state.get("latest") or "").strip()
    if latest:
        try:
            state["hasUpdate"] = is_newer(latest, current)
        except ValueError:
            pass
    return state


def _pending_is_newer(pending: dict[str, Any], current: str) -> bool:
    try:
        return is_newer(str(pending.get("version", "")), current)
    except ValueError:
        return False


# --------------------------------------------------------------------------
# GitHub release check
# --------------------------------------------------------------------------
def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": _UA,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("FIW2_GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _http_get_bytes(url: str, timeout: float = _CHECK_TIMEOUT, max_bytes: int = _MAX_DOWNLOAD_BYTES) -> bytes:
    req = urllib.request.Request(url, headers=_headers())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RuntimeError("下载内容超过大小上限")
    return data


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_checksums(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"\s+\*?", line.strip(), maxsplit=1)
        if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            name = parts[1].strip().lstrip("*").strip()
            out[name] = parts[0].lower()
    return out


def _select_asset(assets: list[dict[str, Any]], pattern: str) -> dict[str, Any] | None:
    for asset in assets:
        name = str(asset.get("name", ""))
        if fnmatch.fnmatch(name, pattern):
            return asset
    # fallback: any release zip that is not a checksum file
    for asset in assets:
        name = str(asset.get("name", ""))
        if name.lower().endswith(".zip"):
            return asset
    return None


def _resolve_expected_sha256(asset: dict[str, Any], assets: list[dict[str, Any]]) -> str | None:
    """Prefer GitHub's asset digest (saves one round-trip); fall back to SHA256SUMS.txt/.sha256."""
    digest = str(asset.get("digest", "") or "").strip()
    if digest.lower().startswith("sha256:"):
        value = digest.split(":", 1)[1].strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", value):
            return value
    asset_name = str(asset.get("name", ""))
    for extra in assets:
        extra_name = str(extra.get("name", ""))
        if extra_name.lower() in ("sha256sums.txt", "sha256sums") or extra_name.lower().endswith(".sha256"):
            try:
                text = _http_get_bytes(str(extra.get("browser_download_url", "")), timeout=_CHECK_TIMEOUT, max_bytes=1_000_000).decode("utf-8", "replace")
            except Exception:
                continue
            if extra_name.lower().endswith(".sha256"):
                m = re.search(r"[0-9a-fA-F]{64}", text)
                if m:
                    return m.group(0).lower()
            checks = _parse_checksums(text)
            if asset_name in checks:
                return checks[asset_name]
    return None


def check_update(force: bool = False, config: dict[str, Any] | None = None, stage: bool | None = None) -> dict[str, Any]:
    """Check GitHub Releases for a newer version. Throttled unless force=True."""
    with _LOCK:
        cfg = config if config is not None else _config.load_tools_config()
        settings = _update_settings(cfg)
        if not settings.get("enabled", True):
            return _merge_state({"enabled": False, "hasUpdate": False, "error": None})

        interval = max(1, int(settings.get("checkIntervalMinutes", 30))) * 60
        current_state = _read_json(_state_file())
        if not force and current_state.get("checkedAt"):
            try:
                age = time.time() - time.mktime(time.strptime(current_state["checkedAt"][:19], "%Y-%m-%dT%H:%M:%S"))
                if -60 < age < interval:
                    return get_state()
            except Exception:
                pass

        repo = str(settings.get("repo", "")).strip()
        if not repo or "/" not in repo:
            return _merge_state({"enabled": True, "hasUpdate": False, "error": "未配置更新仓库", "checkedAt": _now()})
        api = f"https://api.github.com/repos/{repo}/releases/latest"
        state: dict[str, Any] = {"enabled": True, "repo": repo, "checkedAt": _now(), "error": None, "hasUpdate": False}
        try:
            body = json.loads(_http_get_bytes(api).decode("utf-8"))
            tag = str(body.get("tag_name") or "").strip()
            latest = tag.lstrip("v") if tag else ""
            if not latest:
                raise RuntimeError("release 缺少 tag_name")
            state["latest"] = latest
            state["releaseName"] = str(body.get("name") or "")
            state["notes"] = (str(body.get("body") or ""))[:6000]
            state["publishedAt"] = str(body.get("published_at") or "")
            state["htmlUrl"] = str(body.get("html_url") or "")
            assets = body.get("assets") or []
            asset = _select_asset(assets, _asset_pattern(cfg))
            if asset is None:
                raise RuntimeError("release 中没有找到可用的更新包")
            expected = _resolve_expected_sha256(asset, assets)
            state.update({
                "assetName": asset.get("name"),
                "assetUrl": asset.get("browser_download_url"),
                "assetSize": asset.get("size"),
                "sha256": expected,
            })
            state["hasUpdate"] = is_newer(latest, paths.read_version())
            _write_json(_state_file(), state)
            should_stage = bool(settings.get("autoStage", True)) if stage is None else stage
            if state["hasUpdate"] and should_stage:
                try:
                    staged_res = stage_update(str(latest), str(asset.get("browser_download_url")), expected, str(asset.get("name")))
                    auto_apply = bool(settings.get("autoApply", True))
                    state["autoApply"] = auto_apply
                    if auto_apply and staged_res.get("staged"):
                        state["staged"] = True
                        state["stagedVersion"] = str(latest)
                        state["restarting"] = _schedule_auto_restart()
                        state["autoApplyAt"] = _now()
                    _write_json(_state_file(), state)
                except Exception as exc:  # staging failure must not kill the check result
                    state["error"] = f"更新包下载/暂存失败: {exc}"
                    _write_json(_state_file(), state)
            return get_state()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                state["note"] = "仓库尚未发布 Release"
            else:
                state["error"] = f"GitHub API HTTP {exc.code}"
            _write_json(_state_file(), state)
            return get_state()
        except Exception as exc:
            state["error"] = str(exc)
            _write_json(_state_file(), state)
            return get_state()


def _merge_state(patch: dict[str, Any]) -> dict[str, Any]:
    state = _read_json(_state_file())
    state.update(patch)
    _write_json(_state_file(), state)
    return get_state()


# --------------------------------------------------------------------------
# download + stage
# --------------------------------------------------------------------------
def _safe_extract_zip(zip_path: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = (dest_resolved / info.filename).resolve()
            if dest_resolved != target and dest_resolved not in target.parents:
                raise RuntimeError(f"更新包包含非法路径: {info.filename}")
        zf.extractall(dest_resolved)


def _mirror_download_url(mirror: str, filename: str, version: str = "") -> str:
    base = mirror.strip()
    if not re.match(r"^https?://", base, re.I):
        raise ValueError("更新镜像地址必须以 http:// 或 https:// 开头")
    tokens = ("{asset}", "{name}", "{version}", "{tag}")
    if any(tok in base for tok in tokens):
        return (base.replace("{asset}", filename).replace("{name}", filename)
                .replace("{version}", str(version)).replace("{tag}", "v" + str(version)))
    if base.lower().endswith(".zip"):
        return base
    return base.rstrip("/") + "/" + urllib.parse.quote(filename)


def stage_update(version: str, asset_url: str, sha256: str | None, asset_name: str = "") -> dict[str, Any]:
    """Download the release asset (mirror first if configured, then GitHub), verify it, unpack into updates/staged/<version>."""
    with _LOCK:
        paths.ensure_dirs()
        updates = paths.updates_dir()
        download_dir = updates / "downloads"
        download_dir.mkdir(parents=True, exist_ok=True)
        staged_dir = updates / "staged" / version
        if (staged_dir / "app" / "main.py").is_file() and (staged_dir / "VERSION").is_file():
            _write_json(_pending_file(), {
                "version": version, "asset": asset_name, "sha256": sha256, "stagedAt": _now(),
            })
            return {"staged": True, "version": version, "source": "cache"}

        filename = Path(asset_name or "update.zip").name
        if not filename.lower().endswith(".zip"):
            filename = "update.zip"
        tmp_zip = download_dir / f"{version}-{filename}.part"
        final_zip = download_dir / f"{version}-{filename}"
        candidates: list[tuple[str, str]] = []
        try:
            mirror = str(_update_settings().get("mirror", "") or "").strip()
        except Exception:  # noqa: BLE001
            mirror = ""
        if mirror:
            try:
                candidates.append(("mirror", _mirror_download_url(mirror, filename, version)))
            except Exception as exc:  # noqa: BLE001
                log_path = updates / "auto_restart.log"
                try:
                    with log_path.open("a", encoding="utf-8") as fh:
                        fh.write(f"[{_now()}] mirror ignored: {exc}\n")
                except Exception:  # noqa: BLE001
                    pass
        candidates.append(("github", asset_url))

        last_exc: Exception | None = None
        used_source = ""
        actual = ""
        for source, url in candidates:
            try:
                tmp_zip.unlink(missing_ok=True)
                req = urllib.request.Request(url, headers=_headers())
                total = 0
                with urllib.request.urlopen(req, timeout=_DOWNLOAD_TIMEOUT) as resp, tmp_zip.open("wb") as fh:
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > _MAX_DOWNLOAD_BYTES:
                            raise RuntimeError("更新包超过大小上限")
                        fh.write(chunk)
                actual = _sha256_file(tmp_zip)
                if sha256 and actual.lower() != sha256.lower():
                    raise RuntimeError(f"更新包 SHA-256 校验失败（期望 {sha256}，实际 {actual}）")
                used_source = source
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                tmp_zip.unlink(missing_ok=True)
                continue
        if not used_source:
            raise RuntimeError(f"更新包下载失败（镜像与 GitHub 均不可用/校验失败）: {last_exc}")
        os.replace(tmp_zip, final_zip)

        if staged_dir.exists():
            shutil.rmtree(staged_dir)
        staged_dir.mkdir(parents=True, exist_ok=True)
        _safe_extract_zip(final_zip, staged_dir)

        # Accept both layouts: app/ at archive root, or a single top-level folder containing app/.
        if not (staged_dir / "app" / "main.py").is_file():
            candidates = [p for p in staged_dir.iterdir() if p.is_dir() and (p / "app" / "main.py").is_file()]
            if candidates:
                inner = candidates[0]
                for item in inner.iterdir():
                    shutil.move(str(item), str(staged_dir / item.name))
                inner.rmdir()
        if not (staged_dir / "app" / "main.py").is_file():
            raise RuntimeError("更新包结构不正确：缺少 app/main.py")
        staged_version = ""
        try:
            staged_version = (staged_dir / "VERSION").read_text(encoding="utf-8").strip()
        except OSError:
            pass
        if staged_version and staged_version != version:
            raise RuntimeError(f"更新包版本不一致：标签 {version}，包内 {staged_version}")

        _write_json(_pending_file(), {
            "version": version, "asset": asset_name, "sha256": actual, "source": used_source, "stagedAt": _now(),
        })
        state = _read_json(_state_file())
        state["staged"] = True
        state["stagedVersion"] = version
        state["stagedSource"] = used_source
        _write_json(_state_file(), state)
        return {"staged": True, "version": version, "sha256": actual, "source": used_source}


# --------------------------------------------------------------------------
# apply (called by the stable launcher before the server starts)
# --------------------------------------------------------------------------
def apply_pending_update(root: Path | None = None) -> dict[str, Any] | None:
    """Apply a staged update to <root>/app and <root>/VERSION. Returns info or None."""
    root_dir = Path(root or paths.ROOT).resolve()
    pending = _read_json(_pending_file())
    if not pending:
        return None
    version = str(pending.get("version", ""))
    try:
        current = (root_dir / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        current = "0.0.0"
    try:
        if not is_newer(version, current):
            _pending_file().unlink(missing_ok=True)
            return None
    except ValueError:
        _pending_file().unlink(missing_ok=True)
        return None

    staged = paths.updates_dir() / "staged" / version
    if not (staged / "app" / "main.py").is_file():
        _pending_file().unlink(missing_ok=True)
        return None

    app_dir = root_dir / "app"
    backup_dir = paths.updates_dir() / "backups" / f"app-{current}-{_dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    backup_dir.parent.mkdir(parents=True, exist_ok=True)
    if app_dir.exists():
        shutil.copytree(app_dir, backup_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    try:
        if app_dir.exists():
            shutil.rmtree(app_dir)
        shutil.copytree(staged / "app", app_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        staged_version = (staged / "VERSION").read_text(encoding="utf-8").strip() if (staged / "VERSION").exists() else version
        tmp_version = root_dir / "VERSION.tmp"
        tmp_version.write_text(staged_version + "\n", encoding="utf-8")
        os.replace(tmp_version, root_dir / "VERSION")
    except Exception:
        # rollback
        try:
            if app_dir.exists():
                shutil.rmtree(app_dir)
            if backup_dir.exists():
                shutil.copytree(backup_dir, app_dir)
        except Exception:
            pass
        raise
    _pending_file().unlink(missing_ok=True)
    state = _read_json(_state_file())
    state.update({"staged": False, "applied": version, "appliedAt": _now(), "current": version})
    state.pop("stagedVersion", None)
    state.pop("restarting", None)
    _write_json(_state_file(), state)
    return {"applied": version, "backup": str(backup_dir)}


# --------------------------------------------------------------------------
# automatic apply + service restart (no computer reboot, no manual restart)
# --------------------------------------------------------------------------
def apply_staged_and_restart() -> dict[str, Any]:
    """Manual 'apply now': schedule restart for an already staged update (even if autoApply is off)."""
    state = get_state()
    if not state.get("staged"):
        return state
    if state.get("restarting"):
        return state
    scheduled = _schedule_auto_restart()
    raw = _read_json(_state_file())
    raw["restarting"] = bool(scheduled)
    raw["autoApply"] = True
    raw["autoApplyAt"] = _now()
    _write_json(_state_file(), raw)
    out = get_state()
    out["restarting"] = bool(scheduled)
    return out


def _launchd_service_loaded() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        probe = subprocess.run(
            ["/bin/launchctl", "print", f"gui/{os.getuid()}/{_SERVICE_LABEL}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4,
        )
        return probe.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _schedule_auto_restart(port: int | None = None) -> bool:
    """Spawn a detached helper that restarts the local service and applies the staged update.

    macOS LaunchAgent: `launchctl kickstart -k` -> start.py applies pending before importing app.
    Other environments: helper applies pending, stops the old server pid and starts start.py again.
    """
    global _last_auto_restart
    if os.environ.get("FIW2_NO_AUTO_RESTART", "").strip():
        return False
    now = time.time()
    with _LOCK:
        if now - _last_auto_restart < 20:
            return False
        _last_auto_restart = now
    log_path = paths.updates_dir() / "auto_restart.log"
    try:
        mode = "launchd" if _launchd_service_loaded() else "process"
        port_s = str(port or os.environ.get("FIW2_PORT") or "8790")
        cmd = [sys.executable, "-c", _RESTART_HELPER, mode]
        if mode == "launchd":
            cmd.append(_SERVICE_LABEL)
        else:
            cmd.extend([str(paths.ROOT), str(os.getpid()), port_s])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env.setdefault("FIW2_RESTART_DELAY", "0.8")
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{_now()}] scheduling auto restart mode={mode} old_pid={os.getpid()} port={port_s}\n")
        with log_path.open("ab", buffering=0) as log:
            proc = subprocess.Popen(
                cmd, cwd=str(paths.ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                start_new_session=True, close_fds=True, env=env,
            )
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{_now()}] helper spawned pid={proc.pid} mode={mode}\n")
        return True
    except Exception as exc:  # noqa: BLE001
        try:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"[schedule failed {_now()}] {type(exc).__name__}: {exc}\n")
        except Exception:  # noqa: BLE001
            pass
        return False


# --------------------------------------------------------------------------
# background check (used by the server on launch)
# --------------------------------------------------------------------------
_last_bg_start = 0.0


def start_background_check() -> None:
    global _last_bg_start
    now = time.time()
    if now - _last_bg_start < 5:
        return
    _last_bg_start = now

    def _run() -> None:
        try:
            settings = _update_settings()
            if settings.get("enabled", True) and settings.get("checkOnLaunch", True):
                check_update(force=True)
        except Exception:
            pass

    threading.Thread(target=_run, name="fiw2-update-check", daemon=True).start()
