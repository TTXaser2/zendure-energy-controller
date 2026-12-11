#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared deployment-state, endpoint and preflight helpers for ZEC V16.

This module is intentionally stdlib-only.  Installer, uninstaller, diagnostics and
server-side WEB_PORT validation share these semantics so CLEAN_FRESH_INSTALL is a
single contract instead of several slightly different shell interpretations.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import subprocess
import stat
import unicodedata
import sys
from zipfile import BadZipFile
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple

STATE_SUPPORTED_UPDATE = "SUPPORTED_UPDATE"
STATE_CLEAN_FRESH_INSTALL = "CLEAN_FRESH_INSTALL"
STATE_AMBIGUOUS = "AMBIGUOUS_OR_PARTIAL_INSTALL"

TARGET = "/opt/zendure-controller"
BOOTSTRAP_NAME = ".zec_first_install_bootstrap.json"
BOOTSTRAP_FORMAT = "ZEC_FIRST_INSTALL_BOOTSTRAP_V1"
DEFAULT_WEB_PORT = 8080
MIN_WEB_PORT = 1024
MAX_WEB_PORT = 65535

ACTIVE_ARTIFACTS: Tuple[str, ...] = (
    TARGET,
    "/etc/systemd/system/zendure-controller.service",
    "/etc/systemd/system/zendure-replay.service",
    "/etc/systemd/system/zendure-status-preview.service",
    "/usr/local/sbin/zendure-controller-restart",
    "/etc/sudoers.d/zendure-controller",
)
ACTIVE_UNITS: Tuple[str, ...] = (
    "zendure-controller.service",
    "zendure-replay.service",
    "zendure-status-preview.service",
)
REQUIRED_TOOLS: Tuple[str, ...] = (
    "python3", "sudo", "systemctl", "unzip", "rsync", "tar", "curl",
    "sha256sum", "install", "find", "visudo", "flock",
)
PYTHON_IMPORTS: Tuple[Tuple[str, str], ...] = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("requests", "requests"),
    ("paho-mqtt", "paho.mqtt.client"),
    ("python-multipart", "multipart"),
)
APT_TOOL_PACKAGES = {
    "unzip": "unzip", "rsync": "rsync", "tar": "tar", "curl": "curl",
    "sha256sum": "coreutils", "install": "coreutils", "find": "findutils",
    "flock": "util-linux", "visudo": "sudo", "sudo": "sudo", "systemctl": "systemd", "python3": "python3",
}
APT_PYTHON_PACKAGES = {
    "fastapi": "python3-fastapi",
    "uvicorn": "python3-uvicorn",
    "requests": "python3-requests",
    "paho-mqtt": "python3-paho-mqtt",
    "python-multipart": "python3-multipart",
}

VOLATILE_RELEASE_DIR_NAMES = frozenset({
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox", "htmlcov",
})
VOLATILE_RELEASE_FILE_NAMES = frozenset({".coverage", ".DS_Store", "Thumbs.db"})
VOLATILE_RELEASE_SUFFIXES = (".pyc", ".pyo")
RUNTIME_DB_SUFFIXES = (".sqlite", ".sqlite3", ".db")


def _release_path_reason(relative_path: str) -> str:
    raw = str(relative_path).replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    path = Path(raw)
    if not raw or path.is_absolute() or ".." in path.parts:
        return "UNSAFE_PATH"
    for part in path.parts:
        if part in VOLATILE_RELEASE_DIR_NAMES:
            return f"VOLATILE_DIR:{part}"
    name = path.name
    if any(part.casefold() == ".zec_command_continuity.json" or part.casefold().startswith(".zec_command_continuity.json.")
           for part in path.parts):
        return "PRIVATE_COMMAND_CONTINUITY"
    if any(part.casefold() == ".zec_protection_history.json" or part.casefold().startswith(".zec_protection_history.json.")
           for part in path.parts):
        return "PRIVATE_PROTECTION_HISTORY"
    if name in VOLATILE_RELEASE_FILE_NAMES:
        return f"VOLATILE_FILE:{name}"
    if name.endswith(VOLATILE_RELEASE_SUFFIXES):
        return "PYTHON_BYTECODE"
    if name.lower().endswith(RUNTIME_DB_SUFFIXES):
        return "RUNTIME_DATABASE"
    return ""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_source_manifest(root: Path, manifest_name: str) -> tuple[list[tuple[str, str]], list[dict[str, str]]]:
    manifest = root / manifest_name
    errors: list[dict[str, str]] = []
    entries: list[tuple[str, str]] = []
    if not manifest.is_file():
        return entries, [{"path": manifest_name, "reason": "MANIFEST_MISSING"}]
    seen: set[str] = set()
    for line_no, raw_line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip("\n")
        if not line:
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
        if not match:
            errors.append({"path": manifest_name, "reason": f"MALFORMED_LINE:{line_no}"})
            continue
        digest, rel = match.group(1).lower(), match.group(2)
        while rel.startswith("./"):
            rel = rel[2:]
        reason = _release_path_reason(rel)
        if reason:
            errors.append({"path": rel, "reason": f"FORBIDDEN_MANIFEST_ENTRY:{reason}"})
            continue
        if rel in seen:
            errors.append({"path": rel, "reason": "DUPLICATE_MANIFEST_ENTRY"})
            continue
        seen.add(rel)
        entries.append((digest, rel))
    return entries, errors


def _complete_manifest_required(manifest_name: str) -> bool:
    match = re.fullmatch(r"V([0-9]+)_([0-9]+)_([0-9]+)_SOURCE_MANIFEST\.sha256", manifest_name)
    return bool(match and tuple(map(int, match.groups())) >= (18, 3, 0))


def _strict_relative_path(value: str) -> bool:
    p = PurePosixPath(value)
    return bool(p.parts and not p.is_absolute() and p.as_posix() == value
                and '..' not in p.parts and '.' not in p.parts and '\\' not in value and ':' not in value
                and all(ord(c) >= 32 and ord(c) != 127 for c in value)
                and unicodedata.normalize('NFC', value) == value
                and not any(part.endswith((' ', '.')) for part in p.parts))


def _verify_strict_source_manifest(*, root: str | os.PathLike[str], manifest_name: str,
                                   complete_inventory: bool) -> Dict[str, Any]:
    """Exact package or installed immutable-file verification (distinct scopes).

    Installed scope intentionally does not enumerate/read unlisted runtime data.
    Both scopes verify listed bytes and reject symlink ancestors. The external
    release ZIP/manifest SHA remains a separate trust anchor.
    """
    root_path = Path(root); errors = []; inventory = set(); spellings = {}; entries = {}; checked = 0
    def error(path, reason):
        errors.append({'path': str(path), 'reason': reason})
    def record_path(rel):
        if not _strict_relative_path(rel):
            error(rel, 'UNSAFE_PATH'); return False
        for parent in (*reversed(PurePosixPath(rel).parents), PurePosixPath(rel)):
            spelling = parent.as_posix()
            key = spelling.casefold()
            if key in spellings and spellings[key] != spelling:
                error(rel, 'CASE_COLLISION'); return False
            spellings[key] = spelling
        reason = _release_path_reason(rel)
        if reason:
            error(rel, reason); return False
        return True
    def regular_file(rel):
        # lstat every component before reading bytes; never follow a listed
        # path through a symlink, including intermediate directories.
        p = root_path
        parts = PurePosixPath(rel).parts
        try:
            for index, part in enumerate(parts):
                p = p / part
                mode = p.lstat().st_mode
                if index == len(parts)-1:
                    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) & 0o7000:
                        error(rel, 'NON_REGULAR_OR_UNSAFE_MODE'); return False
                elif not stat.S_ISDIR(mode):
                    error(rel, 'NON_DIRECTORY_OR_SYMLINK_ANCESTOR'); return False
        except OSError:
            error(rel, 'MANIFEST_FILE_MISSING_OR_NOT_REGULAR'); return False
        return True
    if not root_path.is_dir() or root_path.is_symlink():
        error(root_path, 'ROOT_MISSING_OR_SYMLINK')
    elif not _strict_relative_path(manifest_name) or '/' in manifest_name:
        error(manifest_name, 'UNSAFE_MANIFEST_NAME')
    else:
        try:
            if complete_inventory:
                def walk_error(exc):
                    raise exc
                for directory, dirs, files in os.walk(root_path, followlinks=False, onerror=walk_error):
                    for name in sorted(dirs + files):
                        p = Path(directory)/name; rel = p.relative_to(root_path).as_posix()
                        st = p.lstat()
                        if not record_path(rel):
                            continue
                        if stat.S_ISREG(st.st_mode):
                            if stat.S_IMODE(st.st_mode) & 0o7000:
                                error(rel, 'UNSAFE_MODE')
                            inventory.add(rel)
                        elif not stat.S_ISDIR(st.st_mode):
                            error(rel, 'NON_REGULAR_OR_SYMLINK')
            if record_path(manifest_name) and regular_file(manifest_name) and not errors:
                manifest = root_path / manifest_name
                for line_no, line in enumerate(manifest.read_text(encoding='utf-8').splitlines(),1):
                    match = re.fullmatch(r'([0-9a-f]{64})  (?:\./)?(.+)', line)
                    if not match:
                        error(manifest_name, f'MALFORMED_LINE:{line_no}'); continue
                    digest, rel = match.groups()
                    if not record_path(rel):
                        error(rel, 'UNSAFE_OR_FORBIDDEN_MANIFEST_ENTRY'); continue
                    if rel in entries or rel == manifest_name:
                        error(rel, 'DUPLICATE_OR_SELF_MANIFEST_ENTRY'); continue
                    entries[rel] = digest
                if complete_inventory:
                    expected = inventory - {manifest_name}
                    for rel in sorted(expected - set(entries)):
                        error(rel, 'UNLISTED_PACKAGE_FILE')
                    for rel in sorted(set(entries) - expected):
                        error(rel, 'MANIFEST_FILE_MISSING_OR_NOT_REGULAR')
                if not errors:
                    for rel, digest in entries.items():
                        if not regular_file(rel):
                            continue
                        if _sha256_file(root_path/rel) != digest:
                            error(rel, 'SHA256_MISMATCH')
                        else:
                            checked += 1
        except (OSError, UnicodeError) as exc:
            error(manifest_name, 'MANIFEST_OR_INVENTORY_READ_ERROR:' + type(exc).__name__)
    return {'ok': bool(entries) and not errors and checked == len(entries), 'root': str(root_path),
            'manifest': manifest_name, 'entry_count': len(entries), 'checked_count': checked,
            'scope': 'COMPLETE_PACKAGE' if complete_inventory else 'INSTALLED_IMMUTABLE_FILES',
            'complete_inventory_required': complete_inventory, 'errors': errors}


def verify_complete_source_manifest(*, root: str | os.PathLike[str], manifest_name: str) -> Dict[str, Any]:
    return _verify_strict_source_manifest(root=root, manifest_name=manifest_name, complete_inventory=True)


def verify_source_manifest(*, root: str | os.PathLike[str], manifest_name: str,
                           require_complete: bool = False, installed_tree: bool = False) -> Dict[str, Any]:
    if require_complete and installed_tree:
        raise ValueError('CONFLICTING_MANIFEST_SCOPES')
    if installed_tree:
        return _verify_strict_source_manifest(root=root, manifest_name=manifest_name, complete_inventory=False)
    if require_complete or _complete_manifest_required(manifest_name):
        return verify_complete_source_manifest(root=root, manifest_name=manifest_name)
    root_path = Path(root)
    entries, errors = _read_source_manifest(root_path, manifest_name)
    checked = 0
    for expected, rel in entries:
        path = root_path / rel
        if not path.is_file() or path.is_symlink():
            errors.append({"path": rel, "reason": "MANIFEST_FILE_MISSING_OR_NOT_REGULAR"})
            continue
        actual = _sha256_file(path)
        if actual != expected:
            errors.append({"path": rel, "reason": "SHA256_MISMATCH", "expected": expected, "actual": actual})
            continue
        checked += 1
    return {
        "ok": not errors and bool(entries),
        "root": str(root_path),
        "manifest": manifest_name,
        "entry_count": len(entries),
        "checked_count": checked,
        "errors": errors,
    }


def release_tree_hygiene(*, root: str | os.PathLike[str], manifest_name: str = "") -> Dict[str, Any]:
    root_path = Path(root)
    errors: list[dict[str, str]] = []
    if not root_path.is_dir():
        return {"ok": False, "root": str(root_path), "errors": [{"path": str(root_path), "reason": "ROOT_MISSING"}]}
    for path in sorted(root_path.rglob("*")):
        try:
            rel = path.relative_to(root_path).as_posix()
        except ValueError:
            continue
        reason = _release_path_reason(rel)
        if reason:
            errors.append({"path": rel, "reason": reason})
    manifest_errors: list[dict[str, str]] = []
    if manifest_name:
        _entries, manifest_errors = _read_source_manifest(root_path, manifest_name)
        errors.extend(manifest_errors)
    return {
        "ok": not errors,
        "root": str(root_path),
        "manifest": manifest_name,
        "errors": errors,
    }


BUILD_EVIDENCE_FORMAT = "ZEC_BUILD_EVIDENCE_V1"


def verify_build_evidence(
    *, root: str | os.PathLike[str], evidence_name: str, expected_version: str,
    expected_label: str, expected_build: str,
) -> Dict[str, Any]:
    root_path = Path(root)
    evidence_path = root_path / evidence_name
    errors: list[dict[str, str]] = []
    if not evidence_path.is_file():
        return {
            "ok": False, "root": str(root_path), "evidence": evidence_name,
            "errors": [{"path": evidence_name, "reason": "BUILD_EVIDENCE_MISSING"}],
        }
    try:
        payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "ok": False, "root": str(root_path), "evidence": evidence_name,
            "errors": [{"path": evidence_name, "reason": f"BUILD_EVIDENCE_INVALID_JSON:{exc.__class__.__name__}"}],
        }
    if not isinstance(payload, dict):
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_ROOT_NOT_OBJECT"})
        payload = {}
    if payload.get("format") != BUILD_EVIDENCE_FORMAT:
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_FORMAT_MISMATCH"})
    release = payload.get("release") if isinstance(payload.get("release"), dict) else {}
    expected = {"version": expected_version, "label": expected_label, "build_id": expected_build}
    for key, value in expected.items():
        if release.get(key) != value:
            errors.append({"path": evidence_name, "reason": f"BUILD_EVIDENCE_RELEASE_{key.upper()}_MISMATCH"})
    if payload.get("status") != "PASS":
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_STATUS_NOT_PASS"})
    test_files = payload.get("test_file_count")
    if not isinstance(test_files, int) or isinstance(test_files, bool) or test_files <= 0:
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_TEST_FILE_COUNT_INVALID"})

    def check_suite(name: str, *, require_resourcewarning: bool = False) -> tuple[int | None, int | None]:
        suite = payload.get(name) if isinstance(payload.get(name), dict) else {}
        if suite.get("status") != "PASS":
            errors.append({"path": evidence_name, "reason": f"BUILD_EVIDENCE_{name.upper()}_STATUS_NOT_PASS"})
        tests = suite.get("tests")
        subtests = suite.get("subtests")
        if not isinstance(tests, int) or isinstance(tests, bool) or tests <= 0:
            errors.append({"path": evidence_name, "reason": f"BUILD_EVIDENCE_{name.upper()}_TESTS_INVALID"})
            tests = None
        if not isinstance(subtests, int) or isinstance(subtests, bool) or subtests < 0:
            errors.append({"path": evidence_name, "reason": f"BUILD_EVIDENCE_{name.upper()}_SUBTESTS_INVALID"})
            subtests = None
        if require_resourcewarning and suite.get("warnings_mode") != "error::ResourceWarning":
            errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_RESOURCEWARNING_MODE_MISMATCH"})
        return tests, subtests

    full_tests, full_subtests = check_suite("full_regression")
    rw_tests, rw_subtests = check_suite("resourcewarning_regression", require_resourcewarning=True)
    if full_tests is not None and rw_tests is not None and full_tests != rw_tests:
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_TEST_COUNT_MISMATCH"})
    if full_subtests is not None and rw_subtests is not None and full_subtests != rw_subtests:
        errors.append({"path": evidence_name, "reason": "BUILD_EVIDENCE_SUBTEST_COUNT_MISMATCH"})
    return {
        "ok": not errors, "root": str(root_path), "evidence": evidence_name,
        "release": release, "test_file_count": test_files, "errors": errors,
    }


def build_source_manifest(*, root: str | os.PathLike[str], manifest_name: str) -> Dict[str, Any]:
    root_path = Path(root)
    hygiene = release_tree_hygiene(root=root_path)
    if not hygiene.get("ok"):
        return {"ok": False, "root": str(root_path), "manifest": manifest_name, "errors": hygiene.get("errors", [])}
    manifest = root_path / manifest_name
    files: list[Path] = []
    for path in root_path.rglob("*"):
        if not path.is_file() or path.is_symlink() or path == manifest:
            continue
        files.append(path)
    files.sort(key=lambda item: item.relative_to(root_path).as_posix())
    lines = []
    for path in files:
        rel = path.relative_to(root_path).as_posix()
        reason = _release_path_reason(rel)
        if reason:
            return {"ok": False, "root": str(root_path), "manifest": manifest_name, "errors": [{"path": rel, "reason": reason}]}
        lines.append(f"{_sha256_file(path)}  ./{rel}")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = verify_source_manifest(root=root_path, manifest_name=manifest_name)
    result["generated"] = True
    return result


def rooted(root: str | os.PathLike[str], absolute_path: str) -> Path:
    r = Path(root)
    if str(r) == "/":
        return Path(absolute_path)
    return r / absolute_path.lstrip("/")


def _version_value(text: str, name: str) -> str:
    match = re.search(rf'^{re.escape(name)}\s*=\s*["\']([^"\']*)["\']', text, flags=re.M)
    return match.group(1) if match else ""


def read_identity(version_py: Path) -> Dict[str, str]:
    if not version_py.is_file():
        return {"version": "", "build_id": "", "label": ""}
    try:
        text = version_py.read_text(encoding="utf-8")
    except OSError:
        return {"version": "", "build_id": "", "label": ""}
    return {
        "version": _version_value(text, "APP_VERSION"),
        "build_id": _version_value(text, "APP_BUILD_ID"),
        "label": _version_value(text, "APP_VERSION_LABEL"),
    }


def verify_release_identity(
    version_py: Path, *, expected_version: str, expected_build: str,
) -> Dict[str, Any]:
    identity = read_identity(version_py)
    ok = bool(
        expected_version
        and expected_build
        and identity["version"] == expected_version
        and identity["build_id"] == expected_build
    )
    return {
        "ok": ok,
        "version_file": str(version_py),
        "expected_version": expected_version,
        "expected_build_id": expected_build,
        "identity": identity,
    }


def _unit_active(unit: str) -> bool:
    if not shutil.which("systemctl"):
        return False
    try:
        return subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3,
        ).returncode == 0
    except Exception:
        return False


def classify_installation(
    *, root: str = "/", expected_update_version: str = "", expected_update_build: str = "",
    check_active_units: bool = True,
) -> Dict[str, Any]:
    artifact_state = {path: rooted(root, path).exists() for path in ACTIVE_ARTIFACTS}
    target = rooted(root, TARGET)
    identity = read_identity(target / "version.py")
    config_exists = (target / "config.json").is_file()
    unit_active = {
        unit: (_unit_active(unit) if check_active_units and root == "/" else False)
        for unit in ACTIVE_UNITS
    }
    any_artifact = any(artifact_state.values()) or any(unit_active.values())
    if not any_artifact:
        state = STATE_CLEAN_FRESH_INSTALL
        reason = "NO_ACTIVE_ZEC_ARTIFACTS"
    else:
        required_update_artifacts = (
            artifact_state[TARGET]
            and artifact_state["/etc/systemd/system/zendure-controller.service"]
            and artifact_state["/usr/local/sbin/zendure-controller-restart"]
            and artifact_state["/etc/sudoers.d/zendure-controller"]
        )
        identity_ok = bool(
            expected_update_version
            and expected_update_build
            and identity["version"] == expected_update_version
            and identity["build_id"] == expected_update_build
        )
        if required_update_artifacts and config_exists and identity_ok:
            state = STATE_SUPPORTED_UPDATE
            reason = "EXACT_SUPPORTED_SOURCE"
        else:
            state = STATE_AMBIGUOUS
            reason = "PARTIAL_OR_UNSUPPORTED_ZEC_STATE"
    found = [path for path, present in artifact_state.items() if present]
    found += [f"unit-active:{unit}" for unit, active in unit_active.items() if active]
    return {
        "state": state,
        "reason": reason,
        "root": str(root),
        "identity": identity,
        "config_exists": config_exists,
        "artifacts": artifact_state,
        "active_units": unit_active,
        "found": found,
    }


def cleanup_obsolete_python_caches(
    *, target: str | os.PathLike[str], staged_root: str | os.PathLike[str], apply: bool = False,
    include_active: bool = False, require_empty: bool = False,
) -> Dict[str, Any]:
    """Validate and remove regenerable bytecode caches inside the deployment tree.

    The legacy default only removes orphaned caches. A release update MUST use
    include_active=True: reproducible archive timestamps and equal source lengths
    can make *old* timestamp-based bytecode appear valid for new source bytes.
    Validate the entire selected inventory before any removal; never traverse
    symlinks or protected user-data directories. require_empty is a read-only
    post-copy barrier, including legacy adjacent/sourceless bytecode.
    """
    target_path = Path(target)
    staged_path = Path(staged_root)
    result: Dict[str, Any] = {
        "ok": True,
        "target": str(target_path),
        "staged_root": str(staged_path),
        "apply": bool(apply),
        "include_active": bool(include_active),
        "require_empty": bool(require_empty),
        "candidates": [],
        "removed": [],
        "blocked": [],
        "skipped_active": [],
    }
    if require_empty and (apply or not include_active):
        result.update(ok=False, error="INVALID_CACHE_VERIFICATION_MODE")
        return result
    if target_path.is_symlink() or staged_path.is_symlink():
        result.update(ok=False, error="CACHE_ROOT_SYMLINK")
        return result
    if not target_path.is_dir():
        if include_active or require_empty:
            result.update(ok=False, error="TARGET_ROOT_MISSING")
        return result
    if not staged_path.is_dir():
        result.update(ok=False, error="STAGED_ROOT_MISSING")
        return result

    def walk_error(exc):
        result["blocked"].append({"path": str(exc.filename), "reason": "CACHE_WALK_ERROR"})

    # These directories are excluded by the existing rsync user-data/cache
    # contract; none is a program import root. Do not touch their contents.
    preserved_dirs = {"logs", "config-states", ".pytest_cache"}
    for dirpath, dirnames, filenames in os.walk(target_path, topdown=True,
                                                followlinks=False, onerror=walk_error):
        if include_active:
            dirnames[:] = [name for name in dirnames if name not in preserved_dirs]
        if require_empty:
            for name in filenames:
                if name.endswith(VOLATILE_RELEASE_SUFFIXES):
                    result["blocked"].append({"path": str(Path(dirpath) / name),
                                              "reason": "ADJACENT_BYTECODE_PRESENT"})
        if "__pycache__" not in dirnames and "__pycache__" not in filenames:
            continue
        cache = Path(dirpath) / "__pycache__"
        if "__pycache__" in dirnames:
            dirnames.remove("__pycache__")
        parent_rel = cache.parent.relative_to(target_path)
        if not include_active and (staged_path / parent_rel).exists():
            result["skipped_active"].append(str(cache))
            continue
        if cache.is_symlink():
            result["blocked"].append({"path": str(cache), "reason": "CACHE_SYMLINK"})
            continue
        if not cache.is_dir():
            result["blocked"].append({"path": str(cache), "reason": "CACHE_NOT_DIRECTORY"})
            continue
        unsafe: list[str] = []
        try:
            for child in cache.iterdir():
                if not stat.S_ISREG(child.lstat().st_mode) or child.suffix not in {".pyc", ".pyo"}:
                    unsafe.append(str(child))
        except OSError as exc:
            result["blocked"].append({"path": str(cache), "reason": f"CACHE_READ_ERROR:{exc}"})
            continue
        if unsafe:
            result["blocked"].append({
                "path": str(cache), "reason": "NON_CACHE_CONTENT", "entries": unsafe,
            })
            continue
        result["candidates"].append(str(cache))
        if require_empty:
            result["blocked"].append({"path": str(cache), "reason": "CACHE_PRESENT_AFTER_COPY"})

    if result["blocked"]:
        result["ok"] = False
        result["error"] = "PYTHON_CACHE_CHECK_BLOCKED" if include_active else "OBSOLETE_CACHE_CLEANUP_BLOCKED"
        return result

    if apply:
        try:
            for item in result["candidates"]:
                shutil.rmtree(item)
                result["removed"].append(item)
        except OSError as exc:
            result["ok"] = False
            result["error"] = f"CACHE_REMOVE_ERROR:{exc}"
    return result


def validate_web_port(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("WEB_PORT_BOOL_INVALID")
    try:
        port = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("WEB_PORT_NOT_INTEGER") from exc
    if not MIN_WEB_PORT <= port <= MAX_WEB_PORT:
        raise ValueError(f"WEB_PORT_OUT_OF_RANGE:{MIN_WEB_PORT}..{MAX_WEB_PORT}")
    return port


def is_tcp_port_available(port: int, host: str = "0.0.0.0") -> bool:
    port = validate_web_port(port)
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.settimeout(1.0)
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def load_bootstrap(path: str | os.PathLike[str]) -> Dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("FIRST_INSTALL_BOOTSTRAP_INVALID_JSON") from exc
    if not isinstance(data, dict) or set(data) != {"format", "values"}:
        raise ValueError("FIRST_INSTALL_BOOTSTRAP_INVALID_ROOT")
    if data.get("format") != BOOTSTRAP_FORMAT or not isinstance(data.get("values"), dict):
        raise ValueError("FIRST_INSTALL_BOOTSTRAP_INVALID_FORMAT")
    values = dict(data["values"])
    if set(values) - {"WEB_PORT"}:
        raise ValueError("FIRST_INSTALL_BOOTSTRAP_KEY_NOT_ALLOWED")
    if "WEB_PORT" in values:
        values["WEB_PORT"] = validate_web_port(values["WEB_PORT"])
    return values


def write_bootstrap(path: str | os.PathLike[str], web_port: int) -> None:
    port = validate_web_port(web_port)
    p = Path(path)
    payload = {"format": BOOTSTRAP_FORMAT, "values": {"WEB_PORT": port}}
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _read_config_port(config_path: Path) -> Optional[int]:
    if not config_path.is_file():
        return None
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        return validate_web_port(data.get("WEB_PORT", DEFAULT_WEB_PORT))
    except Exception:
        return None


def effective_local_web_endpoint(
    *, target: str = TARGET, config_path: Optional[str] = None, bootstrap_path: Optional[str] = None,
) -> Dict[str, Any]:
    target_path = Path(target)
    cfg = Path(config_path) if config_path else target_path / "config.json"
    bootstrap = Path(bootstrap_path) if bootstrap_path else target_path / BOOTSTRAP_NAME
    port = _read_config_port(cfg)
    source = "config"
    if port is None:
        try:
            values = load_bootstrap(bootstrap)
            port = values.get("WEB_PORT")
        except ValueError:
            port = None
        source = "first_install_bootstrap" if port is not None else "default"
    if port is None:
        port = DEFAULT_WEB_PORT
    return {"host": "127.0.0.1", "port": int(port), "base_url": f"http://127.0.0.1:{int(port)}", "source": source}


def dependency_matrix(*, tool_lookup=None, module_lookup=None) -> Dict[str, Any]:
    tool_lookup = tool_lookup or (lambda name: bool(shutil.which(name)))
    def default_module_lookup(label: str, module: str) -> bool:
        try:
            return importlib.util.find_spec(module) is not None
        except (ImportError, AttributeError, ValueError):
            return False
    module_lookup = module_lookup or default_module_lookup
    tools = {name: bool(tool_lookup(name)) for name in REQUIRED_TOOLS}
    python = {}
    for label, module in PYTHON_IMPORTS:
        try:
            ok = bool(module_lookup(label, module))
        except Exception:
            ok = False
        python[label] = ok
    missing_tools = [k for k, ok in tools.items() if not ok]
    missing_python = [k for k, ok in python.items() if not ok]
    packages = []
    for name in missing_tools:
        pkg = APT_TOOL_PACKAGES.get(name)
        if pkg and pkg not in packages:
            packages.append(pkg)
    for name in missing_python:
        pkg = APT_PYTHON_PACKAGES.get(name)
        if pkg and pkg not in packages:
            packages.append(pkg)
    command = ""
    if packages:
        command = "sudo apt update && sudo apt install -y " + " ".join(packages)
    return {
        "tools": tools,
        "python_imports": python,
        "missing_tools": missing_tools,
        "missing_python": missing_python,
        "install_hint": command,
        "ok": not missing_tools and not missing_python,
    }


# DEP-003: Conservative additional-space budget; no credit for deletions,
# compression, sparse files, hard links, or pre-existing rollback trees.
SPACE_MIB = 1024 * 1024
SPACE_RESERVE_MIN = 128 * SPACE_MIB


def _space_location(path: Path) -> tuple[Path, int, int, int, Optional[int]]:
    """Existing ancestor of a destination, using user-available blocks."""
    path = path.absolute()
    while True:
        try:
            info = path.stat()
            break
        except FileNotFoundError:
            if path.is_symlink() or path == path.parent:
                raise ValueError(f"UNRESOLVED_PATH:{path}")
            path = path.parent
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"DESTINATION_NOT_DIRECTORY:{path}")
    resolved = path.resolve(strict=True)
    fs = os.statvfs(resolved)
    if fs.f_frsize <= 0 or fs.f_bavail < 0 or fs.f_blocks <= 0:
        raise ValueError(f"UNKNOWN_CAPACITY:{resolved}")
    if fs.f_flag & getattr(os, "ST_RDONLY", 1):
        raise ValueError(f"READ_ONLY_FILESYSTEM:{resolved}")
    # Filesystems without a meaningful fixed inode count expose f_files=0.
    inodes = fs.f_favail if fs.f_files > 0 else None
    if inodes is not None and inodes < 0:
        raise ValueError(f"UNKNOWN_INODES:{resolved}")
    return resolved, info.st_dev, fs.f_frsize, fs.f_bavail * fs.f_frsize, inodes


def _space_tree(path: Path, *, require_directory: bool = True) -> tuple[int, int]:
    """Apparent bytes and object count, without following symlinks.

    Read errors and nested devices are not silently ignored. In particular,
    tar/rsync/rename cannot safely implement our restore across nested mounts.
    """
    first = path.lstat()
    if require_directory and not stat.S_ISDIR(first.st_mode):
        raise ValueError(f"NOT_REAL_DIRECTORY:{path}")
    total = count = 0
    pending = [path]
    while pending:
        item = pending.pop()
        st = item.lstat()
        if st.st_dev != first.st_dev:
            raise ValueError(f"NESTED_FILESYSTEM:{item}")
        count += 1
        if stat.S_ISDIR(st.st_mode):
            with os.scandir(item) as entries:
                pending.extend(Path(entry.path) for entry in entries)
        elif stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            total += st.st_size
        else:
            raise ValueError(f"UNSUPPORTED_FILE_TYPE:{item}")
    return total, count


def _space_reject_mounts(target: Path) -> None:
    """Linux mountinfo also detects same-device bind mounts (rename EBUSY)."""
    target = target.resolve(strict=False)
    with open("/proc/self/mountinfo", encoding="utf-8") as fh:
        for line in fh:
            fields = line.split()
            if len(fields) < 10 or "-" not in fields:
                raise ValueError("INVALID_MOUNTINFO")
            raw = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
            mount = Path(raw)
            if mount == target or target in mount.parents:
                raise ValueError(f"UNSUPPORTED_TARGET_MOUNT:{mount}")


def _space_zip(path: Path) -> tuple[int, int]:
    from zipfile import ZipFile
    names = set()
    dirs = set()
    total = 0
    count = 0
    with ZipFile(path) as archive:
        for entry in archive.infolist():
            name = PurePosixPath(entry.filename)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (name.is_absolute() or ".." in name.parts or not name.parts
                    or "\\" in entry.filename or entry.filename in names
                    or mode not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise ValueError(f"UNSUPPORTED_ZIP_MEMBER:{entry.filename}")
            names.add(entry.filename)
            dirs.update(p for p in name.parents if p != PurePosixPath("."))
            if entry.is_dir():
                dirs.add(name)
            else:
                count += 1
                total += entry.file_size
    if not count:
        raise ValueError("EMPTY_PACKAGE")
    return total, count + len(dirs)


def _space_budget(items: Sequence[tuple[str, Path, int, int]]) -> Dict[str, Any]:
    devices: Dict[int, Any] = {}
    for label, destination, size, objects in items:
        if size < 0 or objects < 0:
            raise ValueError("INVALID_ESTIMATE")
        ancestor, dev, block, available, inodes = _space_location(destination)
        # Per-object allocation/metadata allowance; apparent bytes deliberately
        # overestimate compressed/sparse/hardlinked objects.
        needed = size + objects * max(2 * block, 8192)
        group = devices.setdefault(dev, {"device": dev, "available_bytes": available,
            "available_inodes": inodes, "required_bytes": 0, "required_inodes": 0, "items": []})
        group["available_bytes"] = min(group["available_bytes"], available)
        previous = group["available_inodes"]
        group["available_inodes"] = inodes if previous is None else previous if inodes is None else min(previous, inodes)
        group["required_bytes"] += needed
        group["required_inodes"] += objects
        group["items"].append({"purpose": label, "path": str(destination), "existing_ancestor": str(ancestor),
                               "bytes": needed, "objects": objects})
    for group in devices.values():
        group["reserve_bytes"] = max(SPACE_RESERVE_MIN, (group["required_bytes"] + 9) // 10)
        group["total_required_bytes"] = group["required_bytes"] + group["reserve_bytes"]
        group["total_required_inodes"] = group["required_inodes"] + max(128, (group["required_inodes"] + 9) // 10)
        group["ok"] = (group["available_bytes"] >= group["total_required_bytes"] and
                       (group["available_inodes"] is None or group["available_inodes"] >= group["total_required_inodes"]))
    return {"ok": bool(devices) and all(g["ok"] for g in devices.values()), "devices": list(devices.values()),
            "basis": "ADDITIONAL_CONCURRENT_BYTES_NO_RECLAIM_CREDIT", "capacity_is_snapshot": True}


def installation_space_preflight(*, phase: str, stage: Path, archive: Optional[Path] = None,
                                 staged_root: Optional[Path] = None, target: Optional[Path] = None,
                                 mode: str = "", download: Optional[Path] = None,
                                 root_backup: Optional[Path] = None, root_artifacts: Sequence[Path] = (),
                                 graph_db: Optional[Path] = None) -> Dict[str, Any]:
    """Read-only estimate of concurrent install/restore allocations.

    The second phase runs after extraction: already allocated staging space
    is reflected in f_bavail and not charged again. Live writers/quota changes
    after the observation are not guarantees of future capacity.
    """
    try:
        if phase == "stage":
            if archive is None:
                raise ValueError("MISSING_ARCHIVE")
            if stage.exists() or stage.is_symlink():
                raise ValueError(f"STAGE_ALREADY_EXISTS:{stage}")
            size, count = _space_zip(archive)
            items = [("package_extract_compile_smoke", stage, 3 * size + 32 * SPACE_MIB, 3 * count + 128)]
        elif phase == "transaction":
            if (staged_root is None or target is None or download is None or root_backup is None
                    or not root_artifacts or mode not in (STATE_SUPPORTED_UPDATE, STATE_CLEAN_FRESH_INSTALL)):
                raise ValueError("MISSING_TRANSACTION_INPUT")
            if target.is_symlink():
                raise ValueError(f"SYMLINK_TARGET:{target}")
            _space_reject_mounts(target)
            new_bytes, new_count = _space_tree(staged_root)
            # rsync temporary files, bytecode, initial small runtime writes,
            # plus installer evidence and support capture. No credit for rsync deletions.
            items = [("install_copy_compile_runtime", target, 2 * new_bytes + 32 * SPACE_MIB, 2 * new_count + 128),
                     ("stage_reports", stage, 16 * SPACE_MIB, 128),
                     ("installer_reports_support", download, 64 * SPACE_MIB, 256),
                     ("root_backup_metadata", root_backup, SPACE_MIB, 64)]
            if mode == STATE_SUPPORTED_UPDATE:
                old_bytes, old_count = _space_tree(target)
                config_bytes = (target / "config.json").stat().st_size
                # Tar headers/PAX, compression expansion, backup growth while
                # services are stopping. Restore creates a full sibling tree.
                growth = max(16 * SPACE_MIB, (old_bytes + 9) // 10)
                items.extend([("complete_backup_tar_and_config", download,
                               old_bytes + growth + old_count * 4096 + config_bytes, 2),
                              ("complete_rollback_sibling_tree", target.parent,
                               old_bytes + growth, old_count + 16),
                              ("config_migration_copies", target, 4 * config_bytes, 16)])
                if graph_db is None or not graph_db.is_absolute():
                    raise ValueError("UNKNOWN_GRAPH_DATABASE_PATH")
                db_path = graph_db.resolve(strict=True)
                # Explicit external measurement DB is not copied by installer;
                # account for startup/WAL headroom on its actual filesystem.
                # Do not claim external-data rollback coverage.
                if target.resolve() not in db_path.parents:
                    db_bytes = db_path.stat().st_size
                    items.append(("external_graph_runtime_headroom", db_path.parent,
                                  max(32 * SPACE_MIB, db_bytes), 16))
            elif target.exists():
                raise ValueError(f"FRESH_TARGET_EXISTS:{target}")
            for path in root_artifacts:
                try:
                    size, count = _space_tree(path, require_directory=False)
                except FileNotFoundError:
                    size = count = 0
                # Privileged files are installed and individually restored via
                # temporary siblings. Include old copies and new unit/helper.
                items.extend([("root_artifact_backup", root_backup, size, count + 8),
                              ("root_artifact_install_restore", path.parent, size + SPACE_MIB, count + 8)])
        else:
            raise ValueError("UNKNOWN_SPACE_PHASE")
        return {"phase": phase, **_space_budget(items)}
    except (OSError, ValueError, RuntimeError, BadZipFile) as exc:
        return {"phase": phase, "ok": False, "error": f"CAPACITY_NOT_ESTABLISHED:{exc}", "devices": []}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p_class = sub.add_parser("classify")
    p_class.add_argument("--root", default="/")
    p_class.add_argument("--expected-version", default="")
    p_class.add_argument("--expected-build", default="")
    p_class.add_argument("--no-active-unit-check", action="store_true")
    p_class.add_argument("--json", action="store_true")
    p_ep = sub.add_parser("endpoint")
    p_ep.add_argument("--target", default=TARGET)
    p_ep.add_argument("--json", action="store_true")
    p_dep = sub.add_parser("dependencies")
    p_dep.add_argument("--json", action="store_true")
    p_identity = sub.add_parser("identity")
    p_identity.add_argument("--version-file", required=True)
    p_identity.add_argument("--expected-version", required=True)
    p_identity.add_argument("--expected-build", required=True)
    p_identity.add_argument("--json", action="store_true")
    p_cache = sub.add_parser("cleanup-obsolete-caches")
    p_cache.add_argument("--target", required=True)
    p_cache.add_argument("--staged-root", required=True)
    p_cache.add_argument("--apply", action="store_true")
    p_cache.add_argument("--include-active", action="store_true")
    p_cache.add_argument("--require-empty", action="store_true")
    p_cache.add_argument("--json", action="store_true")
    p_verify_manifest = sub.add_parser("verify-manifest")
    p_verify_manifest.add_argument("--root", required=True)
    p_verify_manifest.add_argument("--manifest", required=True)
    p_verify_manifest.add_argument("--json", action="store_true")
    manifest_scope = p_verify_manifest.add_mutually_exclusive_group()
    manifest_scope.add_argument("--require-complete", action="store_true")
    manifest_scope.add_argument("--installed-tree", action="store_true")
    p_release_hygiene = sub.add_parser("release-hygiene")
    p_release_hygiene.add_argument("--root", required=True)
    p_release_hygiene.add_argument("--manifest", default="")
    p_release_hygiene.add_argument("--json", action="store_true")
    p_manifest_build = sub.add_parser("manifest-build")
    p_manifest_build.add_argument("--root", required=True)
    p_manifest_build.add_argument("--manifest", required=True)
    p_manifest_build.add_argument("--json", action="store_true")
    p_build_evidence = sub.add_parser("verify-build-evidence")
    p_build_evidence.add_argument("--root", required=True)
    p_build_evidence.add_argument("--evidence", required=True)
    p_build_evidence.add_argument("--expected-version", required=True)
    p_build_evidence.add_argument("--expected-label", required=True)
    p_build_evidence.add_argument("--expected-build", required=True)
    p_build_evidence.add_argument("--json", action="store_true")
    p_port = sub.add_parser("port-check")
    p_port.add_argument("port", type=int)
    p_port.add_argument("--host", default="0.0.0.0")
    p_port.add_argument("--json", action="store_true")
    p_bw = sub.add_parser("bootstrap-write")
    p_bw.add_argument("--path", required=True)
    p_bw.add_argument("--web-port", type=int, required=True)
    p_bw.add_argument("--json", action="store_true")
    p_space = sub.add_parser("space-preflight")
    p_space.add_argument("--phase", required=True, choices=("stage", "transaction"))
    p_space.add_argument("--stage", required=True, type=Path)
    for name in ("archive", "staged-root", "target", "download", "root-backup", "graph-db"):
        p_space.add_argument("--" + name, type=Path)
    p_space.add_argument("--root-artifact", action="append", type=Path, default=[])
    p_space.add_argument("--mode", default="")
    p_space.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "space-preflight":
        result = installation_space_preflight(phase=args.phase, stage=args.stage, archive=args.archive,
            staged_root=args.staged_root, target=args.target, mode=args.mode, download=args.download,
            root_backup=args.root_backup, root_artifacts=args.root_artifact, graph_db=args.graph_db)
    elif args.command == "classify":
        result = classify_installation(
            root=args.root, expected_update_version=args.expected_version,
            expected_update_build=args.expected_build,
            check_active_units=not args.no_active_unit_check,
        )
    elif args.command == "endpoint":
        result = effective_local_web_endpoint(target=args.target)
    elif args.command == "dependencies":
        result = dependency_matrix()
    elif args.command == "identity":
        result = verify_release_identity(
            Path(args.version_file), expected_version=args.expected_version,
            expected_build=args.expected_build,
        )
    elif args.command == "cleanup-obsolete-caches":
        result = cleanup_obsolete_python_caches(
            target=args.target, staged_root=args.staged_root, apply=args.apply,
            include_active=args.include_active, require_empty=args.require_empty,
        )
    elif args.command == "verify-manifest":
        result = verify_source_manifest(root=args.root, manifest_name=args.manifest, require_complete=args.require_complete, installed_tree=args.installed_tree)
    elif args.command == "release-hygiene":
        result = release_tree_hygiene(root=args.root, manifest_name=args.manifest)
    elif args.command == "manifest-build":
        result = build_source_manifest(root=args.root, manifest_name=args.manifest)
    elif args.command == "verify-build-evidence":
        result = verify_build_evidence(
            root=args.root, evidence_name=args.evidence,
            expected_version=args.expected_version, expected_label=args.expected_label,
            expected_build=args.expected_build,
        )
    elif args.command == "bootstrap-write":
        try:
            write_bootstrap(args.path, args.web_port)
            result = {"ok": True, "path": args.path, "WEB_PORT": validate_web_port(args.web_port)}
        except (OSError, ValueError) as exc:
            result = {"ok": False, "path": args.path, "error": str(exc)}
    else:
        try:
            port = validate_web_port(args.port)
            available = is_tcp_port_available(port, args.host)
            result = {"port": port, "host": args.host, "available": available, "ok": available}
        except ValueError as exc:
            result = {"port": args.port, "host": args.host, "available": False, "ok": False, "error": str(exc)}

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for key, value in result.items():
            print(f"{key}={value}")
    return 0 if result.get("ok", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
