#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared deployment-state, endpoint and preflight helpers for ZEC V16.

This module is intentionally stdlib-only.  Installer, uninstaller, diagnostics and
server-side WEB_PORT validation share these semantics so CLEAN_FRESH_INSTALL is a
single contract instead of several slightly different shell interpretations.
"""
from __future__ import annotations

import argparse
import csv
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
import tempfile
import time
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


def active_program_root(data: Path) -> Path:
    """Resolve the installed program under the deployment lock, preserving the data root.

    A partial service switch never falls through to the legacy version.py.
    The service plan pins the exact manifests verified before the first stop.
    """
    slots = data.parent / "zec-programs"
    if not os.path.lexists(slots):
        return data
    if not data.is_dir() or data.is_symlink() or slots.resolve(strict=True) != slots:
        raise ValueError("SLOT_PATH")
    def record(p):
        info = p.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
            raise ValueError("SLOT_RECORD")
        obj = json.loads(p.read_bytes())
        if not isinstance(obj, dict):
            raise ValueError("SLOT_RECORD")
        return obj
    tx = record(slots / "transaction.json")
    target, previous = tx["target"], tx["previous"]
    if (previous == target or any(not re.fullmatch(r"v\d+\.\d+\.\d+-\d{8}", n)
                                   for n in (target, previous))):
        raise ValueError("SLOT_BUILD")
    plan = record(slots / ("services-" + target + ".json"))
    name = {"COMMITTED": target, "REVERTED": previous}.get(tx["phase"])
    if (not name or name != plan.get("routed") or name != tx["active"] or name != os.readlink(slots / "current")
            or plan["previous"] != previous or plan["schema"] != tx["schema"]
            or not tx["schema"] or set(plan["pins"]) != {target, previous}):
        raise ValueError("SLOT_UNCONFIRMED")
    program = slots / name
    manifest = name.split("-")[0].upper().replace(".", "_") + "_SOURCE_MANIFEST.sha256"
    # Only the original migration used the data directory as executable root.
    legacy = name == previous and previous == "v18.5.0-20261222"
    for tree in ([program, data] if legacy else [program]):
        path = tree / manifest
        if (tree.resolve(strict=True) != tree or not stat.S_ISREG(path.lstat().st_mode)
                or _sha256_file(path) != plan["pins"][name]
                or not verify_source_manifest(root=tree, manifest_name=manifest,
                    require_complete=tree != data, installed_tree=tree == data)["ok"]
                or read_identity(tree / "version.py")["build_id"] != name):
            raise ValueError("SLOT_IDENTITY")
    return data if legacy else program


def classify_installation(
    *, root: str = "/", expected_update_version: str = "", expected_update_build: str = "",
    check_active_units: bool = True,
) -> Dict[str, Any]:
    artifact_state = {path: rooted(root, path).exists() for path in ACTIVE_ARTIFACTS}
    target = rooted(root, TARGET)
    slot_conflict = False
    try:
        identity = read_identity(active_program_root(target) / "version.py")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        identity = {"version": "", "build_id": "", "label": ""}
        slot_conflict = True
    config_exists = (target / "config.json").is_file()
    unit_active = {
        unit: (_unit_active(unit) if check_active_units and root == "/" else False)
        for unit in ACTIVE_UNITS
    }
    any_artifact = any(artifact_state.values()) or any(unit_active.values())
    if slot_conflict:
        state, reason = STATE_AMBIGUOUS, "SLOT_IDENTITY_UNCONFIRMED"
    elif not any_artifact:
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


# Single bounded transaction record; no per-run full-tree archive or scan.
# This records deployment evidence, never device command/effect completion.
LIFECYCLE_FORMAT = "ZEC_DEPLOYMENT_LIFECYCLE_V1"
LIFECYCLE_TERMINAL = frozenset({"ROLLBACK_REVIEWED_RETAINED", "COMMITTED", "ABORTED_BEFORE_MUTATION", "UNINSTALL_COMMITTED", "ROLLBACK_VERIFIED_NO_TREE", "ROLLBACK_DISPOSITION_CONFIRMED"})
LIFECYCLE_TRANSITIONS = {
    "PREPARING": {"PREPARED", "ABORTED_BEFORE_MUTATION", "ROLLBACK_IN_PROGRESS", "NEEDS_REVIEW"},
    "PREPARED": {"TREE_MUTATED", "ROLLBACK_IN_PROGRESS", "NEEDS_REVIEW"},
    "TREE_MUTATED": {"COMMITTED", "UNINSTALL_COMMITTED", "ROLLBACK_IN_PROGRESS", "NEEDS_REVIEW"},
    "ROLLBACK_IN_PROGRESS": {"ROLLBACK_EXTRACTING", "ROLLBACK_FRESH_RETAIN_INTENT", "ROLLBACK_VERIFIED_NO_TREE", "NEEDS_REVIEW"},
    "ROLLBACK_FRESH_RETAIN_INTENT": {"ROLLBACK_FRESH_TREE_RETAINED", "NEEDS_REVIEW"},
    "ROLLBACK_FRESH_TREE_RETAINED": {"ROLLBACK_RESTORED", "NEEDS_REVIEW"},
    "ROLLBACK_EXTRACTING": {"ROLLBACK_RENAME_INTENT", "NEEDS_REVIEW"},
    "ROLLBACK_RENAME_INTENT": {"ROLLBACK_TARGET_RESCUED", "NEEDS_REVIEW"},
    "ROLLBACK_TARGET_RESCUED": {"ROLLBACK_TREE_RESTORED", "NEEDS_REVIEW"},
    "ROLLBACK_TREE_RESTORED": {"ROLLBACK_RESTORED", "NEEDS_REVIEW"},
}


def _lifecycle_identity(path: Path) -> Optional[Dict[str, int]]:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"not a real directory: {path}")
    return {"device": info.st_dev, "inode": info.st_ino}


def _lifecycle_load(path: Path, *, owner_uid: Optional[int] = None) -> Optional[Dict[str, Any]]:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                info.st_uid != (os.getuid() if owner_uid is None else owner_uid) or
                stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 65536):
            raise ValueError("unsafe deployment record")
        value = json.loads(fh.read(65537))
    if (not isinstance(value, dict) or value.get("format") != LIFECYCLE_FORMAT or
            value.get("phase") not in set(LIFECYCLE_TRANSITIONS) | LIFECYCLE_TERMINAL | {"ROLLBACK_RESTORED", "NEEDS_REVIEW"} or
            not isinstance(value.get("transaction_id"), str) or not isinstance(value.get("target"), str)):
        raise ValueError("unrecognized deployment record")
    return value


def inspect_rollback_lifecycle(*, target: Path, record: Path) -> Dict[str, Any]:
    """Shallow metadata only. Legacy roots are review candidates, not deletion evidence."""
    result: Dict[str, Any] = {"ok": False, "retained_roots": [], "record": str(record)}
    try:
        target_identity = _lifecycle_identity(target)
        if _lifecycle_identity(target.parent) is None or _lifecycle_identity(record.parent) is None:
            raise ValueError("deployment parent missing")
        previous = _lifecycle_load(record)
        roots = []
        with os.scandir(target.parent) as entries:
            for entry in entries:
                if not entry.name.startswith(".zec-rollback."):
                    continue
                if len(roots) >= 128:
                    raise ValueError("retained-root inventory limit exceeded; review required")
                identity = _lifecycle_identity(Path(entry.path))
                if identity is None or os.path.ismount(entry.path):
                    raise ValueError("rollback root changed or is a mount")
                roots.append({"path": entry.path, **identity, "disposition": "REVIEW_REQUIRED"})
        result["retained_roots"] = sorted(roots, key=lambda x: x["path"])
        if previous is not None:
            if previous["target"] != str(target):
                raise ValueError("deployment record target mismatch")
            result["phase"] = previous["phase"]
            result["transaction_id"] = previous["transaction_id"]
            if previous["phase"] == "ROLLBACK_REVIEWED_RETAINED":
                stage = previous.get("rollback_stage")
                if (not target_identity or target_identity != previous.get("target_identity")
                        or not any({k: item[k] for k in ("path", "device", "inode")} == stage for item in roots)
                        or previous.get("verification") not in {"ROLLBACK_COMPLETED_WITH_WARNINGS", "ROLLBACK_VERIFIED"}
                        or not re.fullmatch(r"[a-f0-9]{64}", str(previous.get("review_sha256")))):
                    raise ValueError("reviewed restore evidence changed")
            if previous["phase"] == "ROLLBACK_DISPOSITION_CONFIRMED":
                stage = previous.get("rollback_stage")
                if (not isinstance(stage, dict) or not isinstance(stage.get("path"), str) or
                        target_identity != previous.get("target_identity")):
                    raise ValueError("confirmed rollback target identity changed")
                stage_path = Path(stage["path"])
                if stage_path.parent != target.parent or not _ROLLBACK_ROOT_NAME.fullmatch(stage_path.name):
                    raise ValueError("invalid confirmed rollback stage")
                if not _deployment_path_absent(stage_path):
                    raise ValueError("previously disposed rollback path reappeared; review required")
            if previous["phase"] not in LIFECYCLE_TERMINAL:
                # Expose only transaction metadata, not configuration contents.
                result["recovery"] = {
                    "last_recorded_phase": previous.get("last_recorded_phase", previous["phase"]),
                    "target_identity_now": target_identity,
                    "target_identity_recorded": previous.get("target_identity"),
                    "original_target_identity": previous.get("original_target_identity"),
                    "rollback_stage": previous.get("rollback_stage"),
                    "backup": previous.get("backup"),
                    "verification": previous.get("verification"),
                    "install_log": previous.get("install_log"),
                }
                raise ValueError("unresolved deployment transaction; do not retry before recovery/disposition")
        if roots and target_identity is None:
            raise ValueError("retained rollback roots with absent target; recovery review required")
        result.update(ok=True, reason="LEGACY_ROLLBACK_REVIEW_REQUIRED" if roots else "CLEAR")
    except (OSError, ValueError, TypeError) as exc:
        result["reason"] = str(exc)
    return result


def _persist_deployment_record(record: Path, data: Dict[str, Any], *,
                               owner: Optional[Tuple[int, int]] = None) -> None:
    # A same-directory temporary file, fsync, atomic replace and directory fsync.
    fd, name = tempfile.mkstemp(prefix=".zec-deployment-state-", dir=record.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            if owner is not None:
                os.fchown(fh.fileno(), *owner)
            json.dump(data, fh, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(name, record)
        dir_fd = os.open(record.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def record_deployment_phase(*, record: Path, target: Path, transaction_id: str,
                            phase: str, operation: str, package_sha256: str = "",
                            source_build: str = "", target_build: str = "",
                            backup: str = "", backup_sha256: str = "", backup_size: int = 0,
                            root_backup: str = "", install_log: str = "", install_report: str = "",
                            stage: str = "", verification: str = "",
                            restore_identity: str = "") -> Dict[str, Any]:
    """Persist intent before mutation and results after it; callers hold the stable lock."""
    try:
        old = _lifecycle_load(record)
        if phase == "PREPARING":
            gate = inspect_rollback_lifecycle(target=target, record=record)
            if not gate["ok"]:
                raise ValueError(gate["reason"])
            if operation not in {"INSTALL", "UNINSTALL"} or not transaction_id:
                raise ValueError("invalid transaction identity")
            if operation == "INSTALL" and not re.fullmatch(r"[0-9a-f]{64}", package_sha256):
                raise ValueError("missing package identity")
            data = {"format": LIFECYCLE_FORMAT, "transaction_id": transaction_id,
                    "operation": operation, "target": str(target), "source_build": source_build,
                    "target_build": target_build, "package_sha256": package_sha256,
                    "original_target_identity": _lifecycle_identity(target),
                    "root_backup": root_backup, "install_log": install_log,
                    "install_report": install_report, "started_epoch_s": time.time()}
        else:
            if (old is None or old["transaction_id"] != transaction_id or old["target"] != str(target) or
                    old.get("operation") != operation or phase not in LIFECYCLE_TRANSITIONS.get(old["phase"], set())):
                raise ValueError("invalid deployment phase transition")
            data = dict(old)
        if backup_sha256 or backup_size:
            if not re.fullmatch(r"[0-9a-f]{64}", backup_sha256) or backup_size <= 0 or not backup:
                raise ValueError("invalid verified backup identity")
            identity = {"path": backup, "sha256": backup_sha256, "size": backup_size}
            if "backup" in data and data["backup"] != identity:
                raise ValueError("backup identity changed")
            data["backup"] = identity
        if stage:
            stage_path = Path(stage)
            if stage_path.parent != target.parent or not stage_path.name.startswith(".zec-rollback."):
                raise ValueError("invalid rollback stage path")
            identity = _lifecycle_identity(stage_path)
            if identity is None or os.path.ismount(stage_path):
                raise ValueError("rollback stage not available")
            stage_info = {"path": stage, **identity}
            if "rollback_stage" in data and data["rollback_stage"] != stage_info:
                raise ValueError("rollback stage identity changed")
            data["rollback_stage"] = stage_info
        if restore_identity:
            # The privileged restore helper observes the prepared tree before
            # either rename. Older journals without this proof are not resumable.
            if phase != "ROLLBACK_RENAME_INTENT" or not re.fullmatch(r"[0-9]+:[1-9][0-9]*", restore_identity):
                raise ValueError("invalid prepared restore identity")
            device, inode = (int(value) for value in restore_identity.split(":"))
            original = _lifecycle_identity(target)
            staged = data.get("rollback_stage")
            if (not isinstance(staged, dict) or original is None or
                    device != staged.get("device") or device != original["device"] or
                    original["inode"] == inode or staged.get("inode") == inode):
                raise ValueError("prepared restore identity conflicts with deployment trees")
            data["restore_rename_identity"] = {"device": device, "inode": inode}
            data["rescue_rename_identity"] = original
        if phase in {"COMMITTED", "UNINSTALL_COMMITTED", "ROLLBACK_VERIFIED_NO_TREE"} and "rollback_stage" in data:
            raise ValueError("retained rollback stage requires disposition")
        if phase == "COMMITTED" and operation != "INSTALL" or phase == "UNINSTALL_COMMITTED" and operation != "UNINSTALL":
            raise ValueError("completion does not match operation")
        if phase == "ROLLBACK_RESTORED" and ("rollback_stage" not in data or verification != "ROLLBACK_VERIFIED"):
            raise ValueError("rollback completion requires verified restore and stage identity")
        if phase == "ROLLBACK_VERIFIED_NO_TREE" and verification != "ROLLBACK_VERIFIED":
            raise ValueError("rollback verification missing")
        if phase == "NEEDS_REVIEW" and old is not None:
            data["last_recorded_phase"] = old["phase"]
        data.update(phase=phase, target_identity=_lifecycle_identity(target), updated_epoch_s=time.time(),
                    verification=verification)
        _persist_deployment_record(record, data)
        return {"ok": True, "phase": phase, "record": str(record)}
    except (OSError, ValueError, TypeError) as exc:
        return {"ok": False, "phase": phase, "reason": str(exc)}


# Deliberately narrow recovery operation: one explicitly named historical V4
# file, not a whole-tree copy or a new import/retention authority. A successful
# rescue never authorizes deleting a rollback stage or completing its journal.
ROLLBACK_CSV_LIMIT = 16 * 1024 * 1024
_ROLLBACK_CSV_NAME = re.compile(r"zendure_measurements_v4_\d{8}T\d{6}Z\.csv\Z")
_ROLLBACK_ROOT_NAME = re.compile(r"\.zec-rollback\.[A-Za-z0-9]{8}\Z")


def _open_real_directory(path: Path) -> int:
    """Open every component without following links; callers own the fd."""
    if not path.is_absolute() or ".." in path.parts or path.anchor != "/":
        raise ValueError("absolute canonical directory required")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise



def _deployment_path_absent(path: Path) -> bool:
    # Only ENOENT is absence. Access errors and dangling links are not.
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _read_disposition_receipt(path: Path, expected_sha256: str) -> Dict[str, Any]:
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("explicit receipt SHA256 required")
    parent_fd = _open_real_directory(path.parent)
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
        with os.fdopen(fd, "rb") as fh:
            info = os.fstat(fh.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                    info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600 or
                    not 0 < info.st_size <= 16384):
                raise ValueError("receipt must be a bounded private ordinary file")
            raw = fh.read(16385)
            if len(raw) != info.st_size or hashlib.sha256(raw).hexdigest() != expected_sha256:
                raise ValueError("receipt digest mismatch")
            if _file_signature(os.fstat(fh.fileno())) != _file_signature(info):
                raise ValueError("receipt changed during read")
    finally:
        os.close(parent_fd)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("receipt is not an object")
    return value


def confirm_rollback_disposition(*, target: Path, record: Path, receipt: Path,
                                 receipt_sha256: str) -> Dict[str, Any]:
    """Record *externally completed*, operator-approved data disposition.

    This is not a deletion tool and cannot certify the semantic completeness of
    an operator's data evidence. Only a previously verified restore, an exact
    bound receipt, the same restored target and absence of the recorded stage
    may complete the lifecycle. Interrupted or unverified restores stay held.
    """
    result: Dict[str, Any] = {"ok": False, "record": str(record),
                              "production_modified": False, "deletes_files": False}
    lock_fd = None
    try:
        import fcntl
        if target.name != "zendure-controller":
            raise ValueError("invalid target")
        lock_fd = _open_real_directory(target.parent)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if target.parent in receipt.parents or receipt == target.parent:
            raise ValueError("receipt must remain outside deployment trees")
        old = _lifecycle_load(record)
        if (old is None or old.get("phase") not in {"ROLLBACK_RESTORED", "ROLLBACK_DISPOSITION_CONFIRMED"} or
                old.get("operation") != "INSTALL" or old.get("verification") != "ROLLBACK_VERIFIED" or old.get("target") != str(target)):
            raise ValueError("verified restored rollback required; no disposition of interrupted restore")
        stage = old.get("rollback_stage")
        if (not isinstance(stage, dict) or not isinstance(stage.get("path"), str) or
                type(stage.get("device")) is not int or type(stage.get("inode")) is not int):
            raise ValueError("missing recorded stage identity")
        stage_path = Path(stage["path"])
        if stage_path.parent != target.parent or not _ROLLBACK_ROOT_NAME.fullmatch(stage_path.name):
            raise ValueError("invalid recorded stage path")
        if not _deployment_path_absent(stage_path):
            raise ValueError("recorded rollback stage still present; no automatic cleanup")
        actual_target = _lifecycle_identity(target)
        if actual_target != old.get("target_identity"):
            raise ValueError("restored target identity changed")
        proof = _read_disposition_receipt(receipt, receipt_sha256)
        if (proof.get("format") != "ZEC_ROLLBACK_DISPOSITION_RECEIPT_V1" or
                proof.get("transaction_id") != old["transaction_id"] or
                proof.get("target") != str(target) or proof.get("rollback_stage") != stage or
                "target_identity" not in proof or proof["target_identity"] != actual_target or
                proof.get("cleanup_status") != "REMOVED_AFTER_APPROVAL" or
                proof.get("data_disposition") not in {"NO_EXCLUSIVE_DATA", "EXCLUSIVE_DATA_INTEGRATED"} or
                not isinstance(proof.get("approval_reference"), str) or
                not 0 < len(proof["approval_reference"].strip()) <= 256 or
                not isinstance(proof.get("data_evidence_sha256"), str) or
                not re.fullmatch(r"[0-9a-f]{64}", proof["data_evidence_sha256"])):
            raise ValueError("receipt does not bind exact transaction and explicit operator disposition")
        # Recheck filesystem identities immediately before persisting. The
        # maintenance lock serializes cooperating deployment processes only.
        if not _deployment_path_absent(stage_path) or _lifecycle_identity(target) != actual_target:
            raise ValueError("deployment identities changed during disposition")
        if old["phase"] == "ROLLBACK_DISPOSITION_CONFIRMED":
            previous_receipt = old.get("disposition_receipt")
            if not isinstance(previous_receipt, dict) or previous_receipt.get("sha256") != receipt_sha256:
                raise ValueError("different receipt for completed disposition")
            result.update(ok=True, phase=old["phase"], already_confirmed=True,
                          evidence_authority="EXTERNAL_OPERATOR_ATTESTATION")
            return result
        data = dict(old)
        data.update(phase="ROLLBACK_DISPOSITION_CONFIRMED", updated_epoch_s=time.time(),
                    disposition_receipt={"path": str(receipt), "sha256": receipt_sha256,
                                         "approval_reference": proof["approval_reference"],
                                         "data_disposition": proof["data_disposition"],
                                         "data_evidence_sha256": proof["data_evidence_sha256"],
                                         "evidence_authority": "EXTERNAL_OPERATOR_ATTESTATION"})
        _persist_deployment_record(record, data)
        result.update(ok=True, phase=data["phase"], evidence_authority="EXTERNAL_OPERATOR_ATTESTATION")
    except (OSError, ValueError, TypeError, ImportError) as exc:
        result["reason"] = str(exc)
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
    return result


def _verify_recovery_units_stopped() -> None:
    for unit in ACTIVE_UNITS:
        result = subprocess.run(["systemctl", "show", unit, "--property=ActiveState",
                                 "--property=MainPID"], capture_output=True, text=True,
                                timeout=10, check=True)
        fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if fields.get("ActiveState") != "inactive" or fields.get("MainPID") != "0":
            raise ValueError(f"unit not confirmed stopped: {unit}")


def _lock_recovery_owner(tree: Path, *, require_no_command_history: bool = True) -> int:
    import fcntl
    directory = _open_real_directory(tree)
    try:
        # Do not create a missing lock or normalize any command marker.
        fd = os.open("zendure_controller.instance.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("unsafe owner lock")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            actual = os.stat("zendure_controller.instance.lock", dir_fd=directory, follow_symlinks=False)
            if (actual.st_dev, actual.st_ino) != (info.st_dev, info.st_ino):
                raise ValueError("owner lock changed")
            if require_no_command_history:
                # Observe negative evidence only while holding the same owner
                # lock as the controller; a just-stopped owner may have written it.
                with os.scandir(directory) as entries:
                    for entry in entries:
                        name = entry.name.casefold()
                        if name == ".zec_command_continuity.json" or name.startswith(".zec_command_continuity.json."):
                            raise ValueError("command history present; recovery review required")
            return fd
        except BaseException:
            os.close(fd)
            raise
    finally:
        os.close(directory)


def _sync_recovery_directories(*paths: Path) -> None:
    for path in paths:
        fd = _open_real_directory(path)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def reconcile_rollback_tree(*, target: Path, record: Path, transaction_id: str,
                            apply: bool = False) -> Dict[str, Any]:
    """Resume only the identified second rename, or record its observed result.

    This is filesystem recovery, not root-artifact restoration, service start,
    readback or readiness. Even success deliberately retains the install HOLD.
    Run as a trusted administrator with the ordinary deployment quiescence
    requirements; the shared lock cannot serialize unrelated administrators.
    """
    result: Dict[str, Any] = {"ok": False, "apply": apply, "activation_authorized": False,
                              "installation_hold": True, "deletes_files": False}
    fds = []
    try:
        import fcntl
        if (target.name != "zendure-controller" or record.name != ".zec-deployment-state.json" or
                target.parent in record.parents or not transaction_id):
            raise ValueError("explicit transaction and external deployment record required")
        parent_fd = _open_real_directory(target.parent)
        fds.append(parent_fd)
        fcntl.flock(parent_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record_parent = _open_real_directory(record.parent)
        fds.append(record_parent)
        record_info = record.lstat()
        parent_info = os.fstat(record_parent)
        # A privileged recovery of the original user's private journal must not
        # silently replace it with a root-owned journal unreadable by the installer.
        owner = (record_info.st_uid, record_info.st_gid)
        if owner[0] != parent_info.st_uid or (os.getuid() not in (0, owner[0])):
            raise ValueError("deployment journal owner mismatch")
        old = _lifecycle_load(record, owner_uid=owner[0])
        if (old is None or old.get("target") != str(target) or old.get("transaction_id") != transaction_id or
                old.get("operation") != "INSTALL" or old.get("phase") not in {
                    "ROLLBACK_RENAME_INTENT", "ROLLBACK_TARGET_RESCUED", "ROLLBACK_TREE_RESTORED"}):
            raise ValueError("no eligible interrupted update restore")
        stage_info = old.get("rollback_stage")
        if not isinstance(stage_info, dict) or not isinstance(stage_info.get("path"), str):
            raise ValueError("missing stage identity")
        stage = Path(stage_info["path"])
        if stage.parent != target.parent or not _ROLLBACK_ROOT_NAME.fullmatch(stage.name):
            raise ValueError("invalid stage path")
        stage_identity = _lifecycle_identity(stage)
        if stage_identity is None or stage_info != {"path": str(stage), **stage_identity}:
            raise ValueError("stage identity changed")
        _check_rollback_mounts(target, stage)
        candidate, rescued = stage / target.name, stage / "failed-tree"
        prepared_identity = old.get("restore_rename_identity")
        failed_identity = old.get("rescue_rename_identity")
        if (not isinstance(prepared_identity, dict) or not isinstance(failed_identity, dict) or
                prepared_identity == failed_identity or failed_identity != old.get("original_target_identity")):
            raise ValueError("missing exact pre-rename identities; manual review required")
        def observed():
            return (_lifecycle_identity(target), _lifecycle_identity(candidate), _lifecycle_identity(rescued))
        positions = observed()
        if positions == (None, prepared_identity, failed_identity):
            if old["phase"] == "ROLLBACK_TREE_RESTORED":
                raise ValueError("recorded restored tree disappeared")
            action = "RESUME_SECOND_RENAME"
        elif positions == (prepared_identity, None, failed_identity):
            action = "RECORD_ALREADY_RESTORED"
        else:
            raise ValueError("tree positions do not prove an unambiguous recovery")
        result.update(action=action, transaction_id=transaction_id, phase=old["phase"],
                      stage=str(stage), next_required="ROOT_ARTIFACT_AND_RUNTIME_VERIFICATION")
        if not apply:
            result["ok"] = True
            return result
        _verify_recovery_units_stopped()
        fds.append(_lock_recovery_owner(rescued))
        fds.append(_lock_recovery_owner(candidate if action == "RESUME_SECOND_RENAME" else target))
        _verify_recovery_units_stopped()
        _check_rollback_mounts(target, stage)
        if observed() != positions or _lifecycle_identity(stage) != stage_identity or _lifecycle_load(record, owner_uid=owner[0]) != old:
            raise ValueError("recovery evidence changed before mutation")
        data = dict(old)
        if action == "RESUME_SECOND_RENAME":
            # Persist the observed first rename before attempting the second.
            _sync_recovery_directories(stage, target.parent)
            data.update(phase="ROLLBACK_TARGET_RESCUED", target_identity=None,
                        verification="", updated_epoch_s=time.time())
            _persist_deployment_record(record, data, owner=owner)
            if observed() != positions:
                raise ValueError("tree positions changed before second rename")
            # Under the shared deployment/owner locks. No clobber and no copy;
            # even if mv refuses the operation, verify actual positions below.
            subprocess.run(["mv", "-T", "--no-clobber", "--", str(candidate), str(target)],
                           check=True, timeout=30)
        if observed() != (prepared_identity, None, failed_identity):
            raise ValueError("second rename not established")
        _sync_recovery_directories(stage, target.parent)
        if old["phase"] != "ROLLBACK_TREE_RESTORED" or old.get("target_identity") != prepared_identity:
            data.update(phase="ROLLBACK_TREE_RESTORED", target_identity=prepared_identity,
                        verification="", updated_epoch_s=time.time())
            _persist_deployment_record(record, data, owner=owner)
        result.update(ok=True, phase="ROLLBACK_TREE_RESTORED")
    except (OSError, ValueError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        result["reason"] = str(exc)
    finally:
        for fd in reversed(fds):
            os.close(fd)
    return result


def _check_rollback_mounts(target: Path, stage: Path, *, destination: Optional[Path] = None) -> None:
    # st_dev alone misses bind mounts. Check the current namespace, without
    # scanning any log content or assuming visibility into other namespaces.
    with open("/proc/self/mountinfo", encoding="utf-8") as fh:
        for line in fh:
            fields = line.split()
            if len(fields) < 6:
                raise ValueError("mount inventory unreadable")
            mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4]))
            if any(mount == root or root in mount.parents for root in (target, stage)):
                raise ValueError("mount within recovery tree; review required")
            if destination is not None and (mount == destination or mount in destination.parents) and mount != Path("/"):
                # Reject destination aliases even through a mounted ancestor.
                # Explicit separate-volume support is outside this narrow rescue.
                raise ValueError("mounted extraction destination; review required")


def _file_signature(st: os.stat_result) -> Tuple[int, ...]:
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_nlink)


# Exact operator-approved removal only. Metadata fingerprint detects changes
# after disposition; it is deliberately not a measurement-equivalence proof.
def _rollback_cleanup_inventory(stage: Path) -> Dict[str, Any]:
    root = stage.lstat()
    if not stat.S_ISDIR(root.st_mode):
        raise ValueError("rollback root is not a real directory")
    with os.scandir(stage) as entries:
        first = next(entries, None)
        if first is None or first.name != "failed-tree" or next(entries, None) is not None:
            raise ValueError("rollback root must contain only the failed tree")
    deadline = time.monotonic() + 60
    digest = hashlib.sha256()
    pending = [stage]
    count = allocated = 0
    while pending:
        path = pending.pop()
        info = path.lstat()
        if count >= 100000 or time.monotonic() > deadline:
            raise ValueError("rollback inventory budget exhausted")
        if info.st_dev != root.st_dev:
            raise ValueError("rollback filesystem boundary")
        if stat.S_ISDIR(info.st_mode):
            with os.scandir(path) as entries:
                children = []
                for entry in entries:
                    if count + len(pending) + len(children) >= 100000 or time.monotonic() > deadline:
                        raise ValueError("rollback inventory budget exhausted")
                    children.append(Path(entry.path))
            pending.extend(sorted(children, reverse=True))
            if _file_signature(path.lstat()) != _file_signature(info):
                raise ValueError("rollback directory changed during inventory")
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("rollback link or special file requires review")
        if path == stage / "failed-tree" and not stat.S_ISDIR(info.st_mode):
            raise ValueError("failed tree must be a real directory")
        digest.update((json.dumps([str(path.relative_to(stage)), info.st_mode, info.st_uid,
                                    info.st_gid, *_file_signature(info)], ensure_ascii=True) + "\n").encode())
        count += 1
        allocated += info.st_blocks * 512
    if _file_signature(stage.lstat()) != _file_signature(root):
        raise ValueError("rollback root changed during inventory")
    return {"metadata_sha256": digest.hexdigest(), "entries": count, "allocated_bytes": allocated}


def _verify_no_stage_process_references(stage: Path, *, ignored_fd: Optional[int] = None) -> None:
    """Local procfs observation; administrator must exclude other namespaces/activity."""
    if os.geteuid() != 0:
        raise ValueError("privileged process-reference observation required")
    prefix = str(stage)
    deadline = time.monotonic() + 30
    count = 0
    def check(link: Path) -> None:
        nonlocal count
        if ignored_fd is not None and link == Path(f"/proc/{os.getpid()}/fd/{ignored_fd}"):
            return  # the intentionally acquired failed-tree owner lock
        count += 1
        if count > 100000 or time.monotonic() > deadline:
            raise ValueError("process reference observation budget exhausted")
        try:
            value = os.readlink(link)
        except FileNotFoundError:
            return  # process/fd exited during observation
        if value == prefix or value.startswith(prefix + "/") or value == prefix + " (deleted)":
            raise ValueError("live reference to rollback root")
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        for name in ("cwd", "root", "exe"):
            check(proc / name)
        try:
            with os.scandir(proc / "fd") as entries:
                for entry in entries:
                    check(Path(entry.path))
            # mmap can retain a file after its descriptor was closed.
            with (proc / "maps").open(encoding="utf-8", errors="replace") as maps:
                for line in maps:
                    count += 1
                    if count > 100000 or time.monotonic() > deadline:
                        raise ValueError("process reference observation budget exhausted")
                    fields = line.rstrip("\n").split(maxsplit=5)
                    if len(fields) == 6 and (fields[5] == prefix or fields[5].startswith(prefix + "/")):
                        raise ValueError("mapped rollback file in use")
        except (FileNotFoundError, ProcessLookupError):
            continue


def cleanup_disposed_rollback(*, target: Path, record: Path, stage: Path,
                              receipt: Optional[Path] = None, receipt_sha256: str = "",
                              apply: bool = False) -> Dict[str, Any]:
    """Inventory one root, or remove it offline with exact preapproved evidence.

    This is not a data-equivalence analyzer. The operator must first establish
    current recovery health, data disposition and quiescence. It does not
    activate services or change the journal; managed restore completion remains
    the existing post-removal receipt path. Partial removal requires review.
    """
    result: Dict[str, Any] = {"ok": False, "apply": apply, "stage": str(stage),
                              "deletion_started": False, "removed": False}
    fds = []
    try:
        import fcntl
        if (target.name != "zendure-controller" or stage.parent != target.parent or
                not _ROLLBACK_ROOT_NAME.fullmatch(stage.name) or
                record.name != ".zec-deployment-state.json" or
                target.parent in record.parents or record == target.parent):
            raise ValueError("invalid explicit rollback root or external journal")
        if target == Path(TARGET) and record != Path("/home/pi/.zec-deployment-state.json"):
            raise ValueError("canonical production deployment journal required")
        parent_fd = _open_real_directory(target.parent)
        fds.append(parent_fd)
        fcntl.flock(parent_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record_parent = _open_real_directory(record.parent)
        fds.append(record_parent)
        try:
            owner_uid = record.lstat().st_uid
        except FileNotFoundError:
            owner_uid = os.fstat(record_parent).st_uid
        if owner_uid != os.fstat(record_parent).st_uid:
            raise ValueError("deployment journal owner mismatch")
        old = _lifecycle_load(record, owner_uid=owner_uid)
        target_id = _lifecycle_identity(target)
        stage_id = _lifecycle_identity(stage)
        if stage_id is None:
            raise ValueError("rollback root absent; use disposition confirmation if applicable")
        stage_identity = {"path": str(stage), **stage_id}
        managed = old is not None and old.get("phase") == "ROLLBACK_RESTORED"
        if old is not None:
            if old.get("target") != str(target) or old.get("target_identity") != target_id:
                raise ValueError("deployment target identity changed")
            if managed:
                if (old.get("operation") != "INSTALL" or old.get("verification") != "ROLLBACK_VERIFIED" or
                        old.get("rollback_stage") != stage_identity):
                    raise ValueError("different or unverified managed restore")
            elif old["phase"] not in LIFECYCLE_TERMINAL:
                raise ValueError("unresolved deployment transaction")
            elif isinstance(old.get("rollback_stage"), dict) and old["rollback_stage"].get("path") == str(stage):
                raise ValueError("previously disposed rollback path reappeared")
        if target_id is None and not managed:
            raise ValueError("missing active recovery baseline")
        _check_rollback_mounts(target, stage)
        if stage_id["device"] != os.fstat(parent_fd).st_dev:
            raise ValueError("rollback filesystem boundary")
        inventory = _rollback_cleanup_inventory(stage)
        binding = {"target": str(target), "target_identity": target_id, "rollback_stage": stage_identity,
                   "transaction_id": old["transaction_id"] if managed else "LEGACY", **inventory}
        result.update(binding=binding, managed=managed)
        if not apply:
            if receipt is not None or receipt_sha256:
                raise ValueError("receipt only valid with explicit apply")
            result.update(ok=True, next_required="OPERATOR_DATA_DISPOSITION_AND_APPROVAL")
            return result
        if receipt is None or target.parent in receipt.parents or receipt == target.parent:
            raise ValueError("external approval receipt required")
        proof = _read_disposition_receipt(receipt, receipt_sha256)
        if (proof.get("format") != "ZEC_ROLLBACK_CLEANUP_APPROVAL_V1" or
                any(key not in proof or proof[key] != value for key, value in binding.items()) or
                proof.get("data_disposition") not in {"NO_EXCLUSIVE_DATA", "EXCLUSIVE_DATA_INTEGRATED"} or
                proof.get("recovery_baseline_verified") is not True or
                proof.get("maintenance_quiescence_confirmed") is not True or
                not isinstance(proof.get("approval_reference"), str) or
                not 0 < len(proof["approval_reference"].strip()) <= 256 or
                not isinstance(proof.get("data_evidence_sha256"), str) or
                not re.fullmatch(r"[0-9a-f]{64}", proof["data_evidence_sha256"])):
            raise ValueError("approval does not bind exact root, inventory and data disposition")
        _verify_recovery_units_stopped()
        if target_id is not None:
            fds.append(_lock_recovery_owner(target, require_no_command_history=False))
        # Do not create a missing failed-tree owner lock: old failed fresh trees
        # may predate startup. If present, acquire it before deletion.
        failed_owner_fd = None
        if not _deployment_path_absent(stage / "failed-tree/zendure_controller.instance.lock"):
            failed_owner_fd = _lock_recovery_owner(stage / "failed-tree", require_no_command_history=False)
            fds.append(failed_owner_fd)
        _verify_recovery_units_stopped()
        _check_rollback_mounts(target, stage)
        _verify_no_stage_process_references(stage, ignored_fd=failed_owner_fd)
        if (_lifecycle_identity(target) != target_id or _lifecycle_identity(stage) != stage_id or
                _lifecycle_load(record, owner_uid=owner_uid) != old or
                _rollback_cleanup_inventory(stage) != inventory):
            raise ValueError("cleanup evidence changed before removal")
        if not shutil.rmtree.avoids_symlink_attacks:
            raise ValueError("descriptor-safe tree removal unavailable")
        result["deletion_started"] = True
        shutil.rmtree(stage)
        _sync_recovery_directories(target.parent)
        if not _deployment_path_absent(stage) or _lifecycle_identity(target) != target_id:
            raise ValueError("post-removal identity verification failed")
        result.update(ok=True, removed=True, approval_sha256=receipt_sha256,
                      next_required="ROLLBACK_CONFIRM_DISPOSITION" if managed else "POST_CLEANUP_FIELD_VERIFICATION")
    except (OSError, ValueError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        result["reason"] = str(exc)
        if result["deletion_started"]:
            result["next_required"] = "REVIEW_PARTIAL_OR_UNVERIFIED_REMOVAL"
    finally:
        for fd in reversed(fds):
            os.close(fd)
    return result


# Only newly created, journal-confirmed successful update backups enter this
# policy. Historical/failed/unclassified sets are never admitted by filename.
SUCCESSFUL_BACKUP_KEEP = 2
_SUCCESS_REPORT_NAME = re.compile(r"zec_v(\d+_\d+_\d+)_install_report_(\d{8}_\d{6})\.json\Z")
_SUCCESS_BACKUP_FORMAT = "ZEC_SUCCESSFUL_UPDATE_BACKUP_V1"


def successful_backup_file_signature(path: Path) -> list[int]:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            stat.S_IMODE(info.st_mode) != 0o600 or info.st_size <= 0 or info.st_uid != os.getuid()):
        raise ValueError("unsafe private backup file")
    return [*_file_signature(info), info.st_mode, info.st_uid, info.st_gid]


def _read_success_report(path: Path) -> Dict[str, Any]:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid() or
                stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 65536):
            raise ValueError("unsafe installer report")
        raw = fh.read(65537)
        if len(raw) != info.st_size or _file_signature(os.fstat(fh.fileno())) != _file_signature(info):
            raise ValueError("installer report changed")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("invalid installer report")
    return value


def _successful_backup_paths(report: Path, data: Dict[str, Any], download: Path) -> Tuple[Path, Path]:
    match = _SUCCESS_REPORT_NAME.fullmatch(report.name)
    if match is None or report.parent != download:
        raise ValueError("unexpected install report path")
    version, stamp = match.group(1).replace("_", "."), match.group(2)
    archive = download / ("zendure-controller-backup-" + stamp + ".tar.gz")
    config = download / ("config.pre-v" + version + "." + stamp + ".json")
    release = data.get("release_backup")
    target = data.get("target")
    if (data.get("format") != "ZEC_V16_2_0_INSTALL_REPORT_V1" or data.get("status") != "ok" or
            data.get("install_mode") != "SUPPORTED_UPDATE" or not isinstance(target, dict) or
            target.get("version") != version or not isinstance(release, dict) or
            release.get("path") != str(archive) or type(release.get("size")) is not int or release["size"] <= 0 or
            not isinstance(release.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", release["sha256"]) or
            data.get("config_backup") != str(config)):
        raise ValueError("report does not describe exact successful update backup pair")
    return archive, config


def _successful_backup_pair_signature(paths: Tuple[Path, Path]) -> Dict[str, Any]:
    return {"archive": successful_backup_file_signature(paths[0]),
            "config": successful_backup_file_signature(paths[1])}


def retain_successful_update_backups(*, target: Path, record: Path, report: Path,
                                     download: Path, lock_fd: int) -> Dict[str, Any]:
    """Called after COMMITTED, under the installer's stable inherited lock.

    Retain two exact managed archive/config pairs; never infer disposition of
    older unmarked, failed, changed or unknown backups. Existing root-artifact
    snapshots and reports remain separate recovery/evidence assets. No full
    backup rereads: signatures were captured immediately after creation/hash.
    """
    result: Dict[str, Any] = {"ok": False, "keep": SUCCESSFUL_BACKUP_KEEP, "removed": [],
                              "review_required": [], "legacy_reports": 0}
    fds = []
    try:
        import fcntl
        if (target.name != "zendure-controller" or record != download.parent / ".zec-deployment-state.json" or
                report.parent != download or target.parent in download.parents or download == target.parent):
            raise ValueError("invalid successful backup retention paths")
        if target == Path(TARGET) and download != Path("/home/pi/Downloads"):
            raise ValueError("canonical production Downloads required")
        parent_fd = _open_real_directory(target.parent)
        fds.append(parent_fd)
        if not os.path.samestat(os.fstat(parent_fd), os.fstat(lock_fd)):
            raise ValueError("inherited deployment lock identity mismatch")
        # Same open file description as the shell. A separate conflicting
        # lock fails closed. Never unlock the caller's lock here.
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        download_fd = _open_real_directory(download)
        fds.append(download_fd)
        journal = _lifecycle_load(record)
        current = _read_success_report(report)
        current_paths = _successful_backup_paths(report, current, download)
        if (journal is None or journal.get("phase") != "COMMITTED" or journal.get("operation") != "INSTALL" or
                journal.get("target") != str(target) or journal.get("target_identity") != _lifecycle_identity(target) or
                journal.get("install_report") != str(report) or journal.get("backup") != current.get("release_backup") or
                journal.get("package_sha256") != current.get("package_sha256") or
                not isinstance(current.get("source"), dict) or
                journal.get("source_build") != current["source"].get("build_id") or
                journal.get("target_build") != current["target"].get("build_id")):
            raise ValueError("exact committed update required before retention")
        current_signature = _successful_backup_pair_signature(current_paths)
        if (current.get("backup_file_signatures") != current_signature or
                current_paths[0].lstat().st_size != current["release_backup"]["size"]):
            raise ValueError("new backup pair changed since creation")
        managed = {"format": _SUCCESS_BACKUP_FORMAT, "state": "RETAINED", "transaction_id": journal["transaction_id"]}
        if current.get("managed_backup_retention") not in (None, managed):
            raise ValueError("current backup retention marker mismatch")
        if current.get("managed_backup_retention") is None:
            current = dict(current, managed_backup_retention=managed)
            _persist_deployment_record(report, current)
        # Enumerate bounded report metadata only; unknown archive files are not
        # touched. Duplicate report stamps make shared backup paths ambiguous.
        candidates = []
        stamp_counts: Dict[str, int] = {}
        current_match = _SUCCESS_REPORT_NAME.fullmatch(report.name)
        assert current_match is not None
        with os.scandir(download_fd) as entries:
            for index, entry in enumerate(entries):
                if index >= 10000:
                    raise ValueError("Downloads inventory limit; retention review required")
                match = _SUCCESS_REPORT_NAME.fullmatch(entry.name)
                if match is None:
                    continue
                stamp = match.group(2)
                stamp_counts[stamp] = stamp_counts.get(stamp, 0) + 1
                path = download / entry.name
                if path == report:
                    continue
                try:
                    data = _read_success_report(path)
                    marker = data.get("managed_backup_retention")
                    if not isinstance(marker, dict) or marker.get("format") != _SUCCESS_BACKUP_FORMAT:
                        result["legacy_reports"] += 1
                        continue
                    if marker.get("state") == "REMOVED":
                        continue
                    if marker.get("state") != "RETAINED" or not isinstance(marker.get("transaction_id"), str):
                        raise ValueError("incomplete retention marker")
                    pair = _successful_backup_paths(path, data, download)
                    if data.get("backup_file_signatures") != _successful_backup_pair_signature(pair):
                        raise ValueError("backup pair changed or missing")
                    candidates.append((stamp, path, data, pair))
                except (OSError, ValueError, TypeError) as exc:
                    result["review_required"].append({"report": entry.name, "reason": str(exc)})
        if stamp_counts.get(current_match.group(2)) != 1:
            raise ValueError("current backup timestamp is shared or absent")
        candidates.sort(key=lambda item: item[0], reverse=True)
        # An abnormal wall clock or duplicate stamp cannot choose an older
        # rollback baseline. Preserve all candidates in these cases.
        if any(stamp >= current_match.group(2) or stamp_counts[stamp] != 1 for stamp, *_ in candidates):
            raise ValueError("ambiguous successful backup chronology/identity")
        # Protect the current and next newest managed pair unconditionally.
        protected = candidates[:SUCCESSFUL_BACKUP_KEEP-1]
        result["retained"] = [str(report)] + [str(item[1]) for item in protected]
        for _, path, data, pair in candidates[SUCCESSFUL_BACKUP_KEEP-1:]:
            # Never delete in a changed or unclassifiable transaction. Keep
            # the old report (including original hash) as historical evidence.
            if (_lifecycle_load(record) != journal or _lifecycle_identity(target) != journal["target_identity"] or
                    _read_success_report(report) != current or _successful_backup_pair_signature(current_paths) != current_signature or
                    _read_success_report(path) != data or data["backup_file_signatures"] != _successful_backup_pair_signature(pair) or
                    any(_read_success_report(kept_path) != kept_data or
                        kept_data["backup_file_signatures"] != _successful_backup_pair_signature(kept_pair)
                        for _, kept_path, kept_data, kept_pair in protected)):
                raise ValueError("retention evidence changed before removal")
            # No recursion, no filename-derived wildcard deletion. If an
            # interruption removes only one file, the next run reports review.
            for file in pair:
                file.unlink()
            os.fsync(download_fd)
            _persist_deployment_record(path, dict(data, managed_backup_retention=dict(
                data["managed_backup_retention"], state="REMOVED", removed_by=journal["transaction_id"])))
            result["removed"].append(str(path))
        result["ok"] = not result["review_required"]
        result["status"] = "PASS" if result["ok"] else "REVIEW_REQUIRED"
    except (OSError, ValueError, TypeError, ImportError) as exc:
        result.update(status="REVIEW_REQUIRED", reason=str(exc))
    finally:
        for fd in reversed(fds):
            os.close(fd)
    return result


def _read_recovery_csv(directory_fd: int, name: str) -> Tuple[bytes, os.stat_result]:
    before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError("CSV is not an ordinary single-link file")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as fh:
        initial = os.fstat(fh.fileno())
        if (_file_signature(initial) != _file_signature(before) or
                not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1 or
                not 0 < initial.st_size <= ROLLBACK_CSV_LIMIT):
            raise ValueError("CSV is not a bounded ordinary single-link file")
        data = fh.read(ROLLBACK_CSV_LIMIT + 1)
        if (len(data) != initial.st_size or
                _file_signature(os.fstat(fh.fileno())) != _file_signature(initial) or
                _file_signature(os.stat(name, dir_fd=directory_fd, follow_symlinks=False)) != _file_signature(initial)):
            raise ValueError("CSV changed during read")
    return data, initial


_MEASUREMENT_MANIFEST = "zec_measurement_manifest.json"
_CONFIG_SNAPSHOTS = "zec_config_snapshots.json"


def _decode_recovery_metadata(raw: bytes, array_key: str) -> Dict[str, Any]:
    def unique(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise ValueError("duplicate key in historical metadata")
            data[key] = value
        return data
    value = json.loads(raw, object_pairs_hook=unique)
    if (not isinstance(value, dict) or type(value.get("schema_version")) is not int or
            value["schema_version"] != 4 or not isinstance(value.get(array_key), list) or
            not all(isinstance(item, dict) for item in value[array_key])):
        raise ValueError("invalid V4 historical metadata")
    # Reject non-finite numbers anywhere in the metadata before publishing.
    json.dumps(value, allow_nan=False)
    return value


def _matching_measurement_entry(manifest: Dict[str, Any], name: str,
                                file_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    matches = [item for item in manifest["files"] if
               item.get("file_name") == name or item.get("relative_path") == name or
               (file_id is not None and item.get("measurement_file_id") == file_id)]
    if len(matches) > 1:
        raise ValueError("ambiguous measurement manifest identity")
    return matches[0] if matches else None


def _validate_recovered_measurement(data: bytes, entry: Dict[str, Any], name: str) -> set[str]:
    import io
    if (entry.get("file_name") != name or entry.get("relative_path") != name or
            type(entry.get("schema_version")) is not int or entry["schema_version"] != 4 or
            not isinstance(entry.get("measurement_file_id"), str) or not entry["measurement_file_id"] or
            not isinstance(entry.get("logical_stream_id"), str) or not entry["logical_stream_id"] or
            entry.get("file_role") not in {"primary_measurement", "fallback_measurement"} or
            entry.get("profile") not in {"standard", "extended"}):
        raise ValueError("invalid recovered measurement identity")
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
    fields = next(reader, [])
    required = {"schema_version", "measurement_epoch_ms", "config_control_hash"}
    if (len(fields) != len(set(fields)) or not required.issubset(fields) or
            hashlib.sha256(";".join(fields).encode("utf-8")).hexdigest()[:16] != entry.get("header_hash")):
        raise ValueError("recovered CSV header/manifest mismatch")
    schema, epoch, config = (fields.index(key) for key in ("schema_version", "measurement_epoch_ms", "config_control_hash"))
    count = 0
    first = last = None
    hashes = set()
    for row in reader:
        if len(row) != len(fields) or row[schema] != "4" or not re.fullmatch(r"[1-9][0-9]{0,15}", row[epoch]) or not row[config]:
            raise ValueError("invalid recovered V4 row; review required")
        current = int(row[epoch])
        if first is None:
            first = current
        last = current
        count += 1
        hashes.add(row[config])
    if (count == 0 or type(entry.get("row_count")) is not int or entry["row_count"] != count or
            entry.get("first_measurement_epoch_ms") != first or entry.get("last_measurement_epoch_ms") != last):
        raise ValueError("recovered CSV coverage/manifest mismatch")
    return hashes


def _write_recovery_temp(directory: int, data: bytes, *, owner: Tuple[int, int], mode: int,
                         times: Optional[Tuple[int, int]] = None) -> str:
    name = ".zec-rescue-" + os.urandom(16).hex()
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            info = os.fstat(fh.fileno())
            if (info.st_uid, info.st_gid) != owner:
                os.fchown(fh.fileno(), *owner)
            os.fchmod(fh.fileno(), mode)
            if times is not None:
                os.utime(fh.fileno(), ns=times)
            os.fsync(fh.fileno())
        return name
    except BaseException:
        os.unlink(name, dir_fd=directory)
        raise


def _integrate_rollback_measurement(*, target: Path, stage: Path, source_fd: int, active_fd: int,
                                    name: str, original: bytes, original_stat: os.stat_result,
                                    existing: Optional[bytes], result: Dict[str, Any]) -> None:
    """Append exactly one verified raw CSV and its original manifest entry.

    Requires an offline maintenance window and owner lock held by caller.
    No SQLite/journal write, no new historical config, no retention override.
    CSV first, manifest second: retry an interrupted append without overwrites.
    """
    if existing is not None and existing != original:
        raise ValueError("active CSV content conflict")
    source_raw, source_meta = _read_recovery_csv(source_fd, _MEASUREMENT_MANIFEST)
    active_raw, active_meta = _read_recovery_csv(active_fd, _MEASUREMENT_MANIFEST)
    config_raw, config_meta = _read_recovery_csv(active_fd, _CONFIG_SNAPSHOTS)
    source_manifest = _decode_recovery_metadata(source_raw, "files")
    active_manifest = _decode_recovery_metadata(active_raw, "files")
    snapshots = _decode_recovery_metadata(config_raw, "snapshots")
    entry = _matching_measurement_entry(source_manifest, name)
    if entry is None:
        raise ValueError("missing original measurement manifest entry")
    # Also disallow a second source entry carrying the same measurement ID.
    if _matching_measurement_entry(source_manifest, name, entry.get("measurement_file_id")) != entry:
        raise ValueError("ambiguous source identity")
    hashes = _validate_recovered_measurement(original, entry, name)
    available = {item.get("config_control_hash") for item in snapshots["snapshots"]
                 if isinstance(item.get("config_control_hash"), str)}
    if not hashes.issubset(available):
        raise ValueError("missing historical config snapshot; manual data review required")
    match = _matching_measurement_entry(active_manifest, name, entry["measurement_file_id"])
    if match is not None and match != entry:
        raise ValueError("active measurement manifest conflict")
    needs_manifest = match is None
    if needs_manifest:
        active_manifest["files"].append(entry)
    payload = (json.dumps(active_manifest, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(payload) > ROLLBACK_CSV_LIMIT:
        raise ValueError("integrated manifest exceeds bounded maintenance limit")
    checks = [(source_fd, name, original_stat), (source_fd, _MEASUREMENT_MANIFEST, source_meta),
              (active_fd, _MEASUREMENT_MANIFEST, active_meta), (active_fd, _CONFIG_SNAPSHOTS, config_meta)]
    def recheck():
        _check_rollback_mounts(target, stage)
        for fd, path in ((source_fd, stage / "failed-tree" / "logs"), (active_fd, target / "logs")):
            now = path.lstat()
            before = os.fstat(fd)
            if not stat.S_ISDIR(now.st_mode) or (now.st_dev, now.st_ino) != (before.st_dev, before.st_ino):
                raise ValueError("recovery directory identity changed")
        for fd, path, before in checks:
            if _file_signature(os.stat(path, dir_fd=fd, follow_symlinks=False)) != _file_signature(before):
                raise ValueError("historical integration input changed")
    recheck()
    owner = (active_meta.st_uid, active_meta.st_gid)
    csv_temp = manifest_temp = None
    try:
        if existing is None:
            csv_temp = _write_recovery_temp(active_fd, original, owner=owner,
                                            mode=stat.S_IMODE(original_stat.st_mode) & 0o666,
                                            times=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        if needs_manifest:
            manifest_temp = _write_recovery_temp(active_fd, payload, owner=owner,
                                                 mode=stat.S_IMODE(active_meta.st_mode))
        recheck()
        if csv_temp is not None:
            os.link(csv_temp, name, src_dir_fd=active_fd, dst_dir_fd=active_fd, follow_symlinks=False)
            result.update(production_modified=True, disposition="RAW_PRESENT_MANIFEST_PENDING")
            os.unlink(csv_temp, dir_fd=active_fd)
            csv_temp = None
            os.fsync(active_fd)
        if _read_recovery_csv(active_fd, name)[0] != original:
            raise ValueError("active measurement readback mismatch")
        if manifest_temp is not None:
            recheck()
            os.replace(manifest_temp, _MEASUREMENT_MANIFEST, src_dir_fd=active_fd, dst_dir_fd=active_fd)
            manifest_temp = None
            result["production_modified"] = True
            os.fsync(active_fd)
        verified = _decode_recovery_metadata(_read_recovery_csv(active_fd, _MEASUREMENT_MANIFEST)[0], "files")
        if _matching_measurement_entry(verified, name, entry["measurement_file_id"]) != entry:
            raise ValueError("integrated measurement manifest readback mismatch")
        result.update(disposition="RAW_AND_MANIFEST_INTEGRATED" if result["production_modified"] else "ALREADY_INTEGRATED",
                      measurement_file_id=entry["measurement_file_id"], rows=entry["row_count"],
                      sqlite_modified=False, journal_modified=False, cleanup_authorized=False)
    finally:
        for temp in (csv_temp, manifest_temp):
            if temp is not None:
                try:
                    os.unlink(temp, dir_fd=active_fd)
                except FileNotFoundError:
                    pass


def rollback_csv_recovery(*, target: Path, stage: Path, name: str,
                          expected_sha256: str = "", destination: Optional[Path] = None,
                          integrate: bool = False) -> Dict[str, Any]:
    """Inspect or explicitly rescue one missing CSV to a private staging dir.

    Default inspection/extraction never writes production. Explicit integration
    adds only the verified raw file and original manifest entry while all units
    are stopped. No database or journal write, overwrite of existing measurement,
    source deletion or cleanup authorization. Remaining user data is separate.
    """
    result: Dict[str, Any] = {"ok": False, "name": name, "stage": str(stage),
                              "cleanup_authorized": False, "production_modified": False}
    fds = []
    try:
        import fcntl  # Linux maintenance operation only; keep build-side imports portable.
        if (target.name != "zendure-controller" or stage.parent != target.parent or
                not _ROLLBACK_ROOT_NAME.fullmatch(stage.name) or not _ROLLBACK_CSV_NAME.fullmatch(name)):
            raise ValueError("invalid explicit rollback root or V4 CSV name")
        parent_fd = _open_real_directory(target.parent)
        fds.append(parent_fd)
        fcntl.flock(parent_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _check_rollback_mounts(target, stage)
        source_fd = _open_real_directory(stage / "failed-tree" / "logs")
        fds.append(source_fd)
        active_fd = _open_real_directory(target / "logs")
        fds.append(active_fd)
        if os.fstat(source_fd).st_dev != os.fstat(parent_fd).st_dev or os.fstat(active_fd).st_dev != os.fstat(parent_fd).st_dev:
            raise ValueError("different recovery filesystem; review required")
        original, original_stat = _read_recovery_csv(source_fd, name)
        digest = hashlib.sha256(original).hexdigest()
        result.update(source_sha256=digest, source_size=len(original), source_inode=original_stat.st_ino)
        try:
            existing, _ = _read_recovery_csv(active_fd, name)
        except FileNotFoundError:
            existing = None
        result["disposition"] = ("MISSING_FROM_ACTIVE" if existing is None else
                                 "BYTE_IDENTICAL" if original == existing else "CONTENT_CONFLICT")
        if existing is not None:
            result["active_sha256"] = hashlib.sha256(existing).hexdigest()
        if integrate:
            if destination is not None or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or digest != expected_sha256:
                raise ValueError("integration requires exact source SHA256 and no extraction destination")
            _verify_recovery_units_stopped()
            # Raw history integration does not activate or alter command state.
            fds.append(_lock_recovery_owner(target, require_no_command_history=False))
            _verify_recovery_units_stopped()
            _integrate_rollback_measurement(target=target, stage=stage, source_fd=source_fd,
                                            active_fd=active_fd, name=name, original=original,
                                            original_stat=original_stat, existing=existing, result=result)
        elif destination is not None:
            if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or digest != expected_sha256:
                raise ValueError("explicit expected source SHA256 required and must match")
            if existing is not None:
                raise ValueError("active filename already present; no extraction or replacement")
            # Output cannot be inside the install/rollback parent (including a
            # different rollback root). Use an existing private staging dir.
            if (destination == target.parent or target.parent in destination.parents or
                    destination in target.parent.parents):
                raise ValueError("destination must be separate from deployment trees")
            _check_rollback_mounts(target, stage, destination=destination)
            _check_rollback_mounts(destination, stage)
            output_fd = _open_real_directory(destination)
            fds.append(output_fd)
            info = os.fstat(output_fd)
            if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("destination must be owned private mode 0700 directory")
            # Descriptor-relative exclusive creation; a hidden temp file is
            # never published as a recovered CSV until bytes are durable.
            temp = ".zec-rescue-" + os.urandom(16).hex()
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=output_fd)
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(original)
                    fh.flush()
                    os.fsync(fh.fileno())
                # Revalidate source and absence of live name immediately before
                # publication. link() refuses an existing output atomically.
                if _file_signature(os.stat(name, dir_fd=source_fd, follow_symlinks=False)) != _file_signature(original_stat):
                    raise ValueError("source changed before extraction")
                try:
                    os.stat(name, dir_fd=active_fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise ValueError("active filename appeared before extraction")
                os.link(temp, name, src_dir_fd=output_fd, dst_dir_fd=output_fd, follow_symlinks=False)
                os.unlink(temp, dir_fd=output_fd)
                os.fsync(output_fd)
                recovered, _ = _read_recovery_csv(output_fd, name)
                if hashlib.sha256(recovered).hexdigest() != digest:
                    raise ValueError("recovered output digest mismatch")
                result.update(extracted_path=str(destination / name), extracted_sha256=digest,
                              disposition="EXTRACTED_FOR_REVIEW")
            finally:
                try:
                    os.unlink(temp, dir_fd=output_fd)
                except FileNotFoundError:
                    pass
        elif expected_sha256:
            raise ValueError("expected SHA256 requires explicit destination")
        result["ok"] = True
    except (OSError, ValueError, TypeError, RecursionError, csv.Error, ImportError, subprocess.SubprocessError) as exc:
        result["reason"] = str(exc)
    finally:
        for fd in reversed(fds):
            os.close(fd)
    return result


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
    p_life = sub.add_parser("rollback-lifecycle")
    p_life.add_argument("--target", type=Path, required=True)
    p_life.add_argument("--record", type=Path, required=True)
    p_life.add_argument("--phase", default="")
    p_life.add_argument("--backup-size", type=int, default=0)
    for name in ("transaction-id", "operation", "package-sha256", "source-build", "target-build",
                 "backup", "backup-sha256", "root-backup", "install-log", "install-report", "stage", "verification", "restore-identity"):
        p_life.add_argument("--" + name, default="")
    p_life.add_argument("--json", action="store_true")
    p_rescue = sub.add_parser("rollback-csv-recovery")
    p_rescue.add_argument("--target", type=Path, default=Path(TARGET))
    p_rescue.add_argument("--stage", type=Path, required=True)
    p_rescue.add_argument("--name", required=True)
    p_rescue.add_argument("--expected-sha256", default="")
    p_rescue.add_argument("--destination", type=Path)
    p_rescue.add_argument("--integrate", action="store_true", help="offline exact raw CSV and manifest integration")
    p_rescue.add_argument("--json", action="store_true")
    p_confirm = sub.add_parser("rollback-confirm-disposition")
    p_confirm.add_argument("--target", type=Path, default=Path(TARGET))
    p_confirm.add_argument("--record", type=Path, required=True)
    p_confirm.add_argument("--receipt", type=Path, required=True)
    p_confirm.add_argument("--receipt-sha256", required=True)
    p_confirm.add_argument("--json", action="store_true")
    p_retention = sub.add_parser("retain-successful-update-backups")
    p_retention.add_argument("--target", type=Path, required=True)
    p_retention.add_argument("--record", type=Path, required=True)
    p_retention.add_argument("--report", type=Path, required=True)
    p_retention.add_argument("--download", type=Path, required=True)
    p_retention.add_argument("--lock-fd", type=int, required=True)
    p_retention.add_argument("--json", action="store_true")
    p_cleanup = sub.add_parser("rollback-cleanup")
    p_cleanup.add_argument("--target", type=Path, default=Path(TARGET))
    p_cleanup.add_argument("--record", type=Path, required=True)
    p_cleanup.add_argument("--stage", type=Path, required=True)
    p_cleanup.add_argument("--receipt", type=Path)
    p_cleanup.add_argument("--receipt-sha256", default="")
    p_cleanup.add_argument("--apply", action="store_true")
    p_cleanup.add_argument("--json", action="store_true")
    p_reconcile = sub.add_parser("rollback-reconcile-tree")
    p_reconcile.add_argument("--target", type=Path, default=Path(TARGET))
    p_reconcile.add_argument("--record", type=Path, required=True)
    p_reconcile.add_argument("--transaction-id", required=True)
    p_reconcile.add_argument("--apply", action="store_true")
    p_reconcile.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "retain-successful-update-backups":
        result = retain_successful_update_backups(target=args.target, record=args.record, report=args.report,
                                                   download=args.download, lock_fd=args.lock_fd)
    elif args.command == "rollback-cleanup":
        result = cleanup_disposed_rollback(target=args.target, record=args.record, stage=args.stage,
                                           receipt=args.receipt, receipt_sha256=args.receipt_sha256, apply=args.apply)
    elif args.command == "rollback-reconcile-tree":
        result = reconcile_rollback_tree(target=args.target, record=args.record,
                                         transaction_id=args.transaction_id, apply=args.apply)
    elif args.command == "rollback-confirm-disposition":
        result = confirm_rollback_disposition(target=args.target, record=args.record,
                                              receipt=args.receipt, receipt_sha256=args.receipt_sha256)
    elif args.command == "rollback-csv-recovery":
        result = rollback_csv_recovery(target=args.target, stage=args.stage, name=args.name,
                                       expected_sha256=args.expected_sha256, destination=args.destination, integrate=args.integrate)
    elif args.command == "rollback-lifecycle":
        if args.phase:
            params = vars(args).copy()
            for key in ("command", "json"):
                params.pop(key)
            result = record_deployment_phase(**params)
        else:
            result = inspect_rollback_lifecycle(target=args.target, record=args.record)
    elif args.command == "space-preflight":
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
