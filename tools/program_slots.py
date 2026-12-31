# SPDX-License-Identifier: AGPL-3.0-or-later
"""Program-only staging and reversible selection for unchanged data schemas.

The service working directory remains the original data tree. There is no
archive, recursive chown or data migration here. Callers must supply a trusted
manifest digest and stop all consumers before switching. Never operate on a
partially migrated schema. No automatic decision about operating readiness.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
import uuid

from tools import deployment_contract as dc


class Hold(RuntimeError):
    """Leave service stopped pending independent evidence."""


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def regular(path: Path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "UNSAFE_FILE")
    return info


def command_history(data: Path, database: Path, *, running=False) -> str:
    """Must also run under the instance lock after stopping. Never infer
    closure from a file name or delete a marker. Unknown is fail-closed.
    """
    prefix = ".zec_command_continuity.json"
    archived = set()
    try:
        regular(database)
        with os.scandir(data) as entries:
            for row in entries:
                if not row.name.casefold().startswith(prefix):
                    continue
                # A running owner removes its own session marker on orderly
                # shutdown. The mandatory offline check never grants this exception.
                if running and row.name == prefix + ".session":
                    regular(Path(row.path))
                    continue
                m = re.fullmatch(re.escape(prefix) +
                    r"(?:\.(?:session|smart_activation|recovery_budget))?\.archived-([0-9a-f-]{36})", row.name)
                if not m:
                    return "ACTIVE_OR_UNKNOWN_MARKER"
                regular(Path(row.path))
                key = m.group(1)
                require(str(uuid.UUID(key)) == key, "INVALID_ARCHIVE")
                archived.add(key)
        with contextlib.closing(sqlite3.connect(database.absolute().as_uri() + "?mode=ro", uri=True,
                                               timeout=0.25)) as conn:
            conn.execute("BEGIN")
            if conn.execute("""SELECT 1 FROM operational_events WHERE event_type IN
                            ('command_write_unresolved','http_stop','command_reset')
                            AND (status IS NULL OR status!='resolved') LIMIT 1""").fetchone():
                return "OPEN_COMMAND"
            for key in archived:
                rows = conn.execute("""SELECT started_at, ended_at FROM operational_events
                    WHERE event_type='command_reset' AND status='resolved' AND dedupe_key=? LIMIT 2""",
                    (key,)).fetchall()
                if len(rows) != 1 or not 0 < rows[0][0] <= rows[0][1]:
                    return "UNPROVEN_RESET"
        return "ARCHIVED_RESET" if archived else "CLEAR"
    except (sqlite3.Error, OSError, ValueError, TypeError, Hold):
        return "UNVERIFIABLE"


def check_history(data, db, *, running):
    status = command_history(data, db, running=running)
    if status not in ("CLEAR", "ARCHIVED_RESET"):
        if status == "ACTIVE_OR_UNKNOWN_MARKER":
            raise Hold("Ein Befehl oder eine unbekannte Datei ist offen. Stop/Hold beibehalten. Keine Dateien löschen. " + status)
        if status == "OPEN_COMMAND":
            raise Hold(status)
        raise Hold("Vor dem Wechsel die Befehlshistorie prüfen. " + status)


def technical_start(first: dict, second: dict, build: str) -> bool:
    """Two post-start observations of the expected owner, in STOP/HOLD."""
    def good(row):
        owner = row.get("instance_owner")
        return (isinstance(owner, dict) and owner.get("active") is True
                and type(owner.get("pid")) is int and owner["pid"] > 0
                and owner.get("build_id") == row.get("build_id") == build
                and isinstance(owner.get("since_utc"), str) and bool(owner["since_utc"])
                and row.get("alive") is True and row.get("mode") == "STOP_HOLD"
                and type(row.get("completed_cycle")) is int and row["completed_cycle"] > 0
                and type(row.get("cycle_errors")) is int and row["cycle_errors"] == 0)
    return (good(first) and good(second) and first["instance_owner"] == second["instance_owner"]
            and second["completed_cycle"] > first["completed_cycle"])


def atomic_record(root: Path, name: str, record: dict):
    fd, tmp = tempfile.mkstemp(dir=root)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(record, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, root / name)
    dc._sync_recovery_directories(root)


def release_id(name: str):
    require(isinstance(name, str) and re.fullmatch(r"v\d+\.\d+\.\d+-\d{8}", name), "INVALID_BUILD")
    return name


def stage(root: Path, package: Path, build: str, digest: str) -> Path:
    """Copy only release files onto the destination volume before downtime."""
    name = release_id(build)
    manifest = name.split("-")[0].upper().replace(".", "_") + "_SOURCE_MANIFEST.sha256"
    root.mkdir(exist_ok=True, mode=0o700)
    require(root.resolve() == root.absolute() and package.resolve() == package.absolute()
            and package.resolve() not in root.resolve().parents and package != root, "UNSAFE_LOCATION")
    target = root / name
    require(not os.path.lexists(target), "SLOT_EXISTS")
    # Keep partial directories outside the release namespace. They are never selected.
    tmp = Path(tempfile.mkdtemp(dir=root, prefix=".stage-"))
    shutil.copytree(package, tmp, symlinks=True, dirs_exist_ok=True)
    regular(tmp / manifest)
    require(hashlib.sha256((tmp / manifest).read_bytes()).hexdigest() == digest, "MANIFEST_IDENTITY")
    require(dc.verify_complete_source_manifest(root=tmp, manifest_name=manifest)["ok"], "PACKAGE_INVALID")
    for path, _, files in os.walk(tmp, topdown=False):
        for file in files:
            with open(Path(path) / file, "rb") as source:
                os.fsync(source.fileno())
        dc._sync_recovery_directories(Path(path))
    os.rename(tmp, target)
    dc._sync_recovery_directories(root)
    return target


def current(root: Path):
    link = root / "current"
    if not os.path.lexists(link):
        return None
    name = release_id(os.readlink(link))
    require((root/name).is_dir() and not (root/name).is_symlink(), "MISSING_PROGRAM")
    return name


def select(root: Path, name: str):
    release_id(name)
    require((root/name).is_dir() and not (root/name).is_symlink(), "UNSAFE_PROGRAM")
    tmp = root / (".link-" + uuid.uuid4().hex)
    os.symlink(name, tmp)
    os.replace(tmp, root / "current")
    dc._sync_recovery_directories(root)


@contextlib.contextmanager
def offline(data: Path, db: Path, stopped):
    require(stopped() is True, "SERVICE_ACTIVE")
    fd = dc._lock_recovery_owner(data, require_no_command_history=False)
    try:
        require(stopped() is True and command_history(data, db) in ("CLEAR", "ARCHIVED_RESET"),
                "HISTORY_OR_SERVICE")
        yield
    finally:
        os.close(fd)


def transition(root: Path, target: str, *, data: Path, db: Path, stopped, neutral, schema: str,
               prior_schema: str, rollback=False):
    """Resume by observing both transaction phase and link. A caller must
    supply the same verified release and service contract after an interruption.
    """
    release_id(target)
    require(schema and prior_schema == schema, "MIGRATION_REQUIRED")
    lock = dc._open_real_directory(root)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = current(root)
        state = root/"transaction.json"
        tx = None
        if os.path.lexists(state):
            regular(state)
            tx = json.loads(state.read_bytes())
            require(tx["phase"] in ("SWITCHING", "TESTING", "COMMITTED", "REVERTING", "REVERTED"),
                    "UNCERTAIN_PHASE")
            if tx["phase"] in ("COMMITTED", "REVERTED"):
                require(active == tx["active"], "POINTER_CHANGED")
                if tx["target"] == target:
                    return tx
                tx = None
        if tx is None:
            require(not rollback and active and target != active, "NO_PREDECESSOR")
            tx = dict(target=target, previous=active, phase="SWITCHING", schema=schema)
        require(tx["target"] == target and tx["schema"] == schema
                and active in (tx["previous"], target), "DIFFERENT_TRANSACTION")
        if rollback:
            tx["phase"] = "REVERTING"
        revert = tx["phase"] == "REVERTING"
        desired = tx["previous"] if revert else target
        with offline(data, db, stopped):
            require(neutral() is True, "NO_NEUTRAL_PROOF")
            atomic_record(root, "transaction.json", tx)
            if active != desired:
                select(root, desired)
            tx.update(phase="REVERTED" if revert else "TESTING", active=desired)
            atomic_record(root, "transaction.json", tx)
        return tx
    finally:
        os.close(lock)


def commit(root: Path, first: dict, second: dict):
    fd = dc._open_real_directory(root)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        regular(root/"transaction.json")
        tx = json.loads((root/"transaction.json").read_bytes())
        require(tx["phase"] == "TESTING" and current(root) == tx["target"] == tx["active"]
                and technical_start(first, second, tx["active"]), "START_NOT_PROVEN")
        tx.update(phase="COMMITTED", operational_release=False)
        atomic_record(root, "transaction.json", tx)
        return tx
    finally:
        os.close(fd)


def verify_slot(path: Path, build: str, digest: str, *, installed=False):
    """The trusted digest comes from the approved release, never from the slot."""
    manifest = release_id(build).split("-")[0].upper().replace(".", "_") + "_SOURCE_MANIFEST.sha256"
    require(path.is_absolute() and path.resolve(strict=True) == path, "PROGRAM_PATH")
    regular(path / manifest)
    raw = (path / manifest).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "MANIFEST_IDENTITY")
    result = dc.verify_source_manifest(root=path, manifest_name=manifest,
        installed_tree=installed, require_complete=not installed)
    require(result["ok"], "PROGRAM_CHANGED")
    files = [line.split("  ", 1)[1].removeprefix("./") for line in raw.decode().splitlines()]
    require("version.py" in files and re.search(
        r"(?m)^APP_BUILD_ID\s*=\s*['\"]" + re.escape(build) + r"['\"]\s*$",
        (path / "version.py").read_text(encoding="utf-8")), "BUILD_IDENTITY")
    return [manifest, *files]


def retain_installed(root: Path, data: Path, build: str, digest: str):
    """First migration copies only manifested program files. No data traversal."""
    paths = verify_slot(data, build, digest, installed=True)
    require(root.resolve() == root.absolute() and data != root and data not in root.parents,
            "DATA_OVERLAP")
    root.mkdir(exist_ok=True, mode=0o700)
    if os.path.lexists(root / build):
        verify_slot(root / build, build, digest)
        return root / build
    with tempfile.TemporaryDirectory(dir=root, prefix=".previous-") as tmp:
        package = Path(tmp)
        for name in paths:
            src = data / name
            regular(src)
            dest = package / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest, follow_symlinks=False)
        return stage(root, package, build, digest)


def service_unit(program: Path, unit: str, data: Path, root: Path) -> bytes:
    """Derive the versioned entry point from the existing trusted unit."""
    scripts = {"zendure-controller.service": "ZendureController.py",
               "zendure-replay.service": "tools/replay_web.py",
               "zendure-status-preview.service": "tools/status_preview.py"}
    require(unit in scripts and data == Path("/opt/zendure-controller")
            and root == Path("/opt/zec-programs"), "UNIT_PATH")
    template = program / "systemd" / unit
    regular(template)
    text = template.read_text(encoding="utf-8")
    entry = f"ExecStart=/usr/bin/python3 {data}/{scripts[unit]}"
    require(text.count("ExecStart=") == 1 and text.count(entry) == 1
            and text.count(f"WorkingDirectory={data}\n") == 1
            and "User=pi\n" in text and "Group=pi\n" in text, "UNIT_CONTRACT")
    return text.replace(entry, "Environment=ZEC_PROGRAM_SLOT=1\n"
                        f"ExecStart=/usr/bin/python3 -B {root}/current/{scripts[unit]}").encode()


def service_transition(root, data, db, previous, target, pins, host, schema, prior_schema,
                       *, rollback=False):
    """Caller holds the deployment lock and supplies verified service operations.

    Preserve start policy and exact previously active services across interruption.
    Never restart an older writer automatically after a failed candidate start.
    """
    from tools.hotfix_update import UNITS
    release_id(previous)
    release_id(target)
    require(previous != target and schema and schema == prior_schema, "MIGRATION_REQUIRED")
    for build in (previous, target):
        verify_slot(root / build, build, pins[build])
    record = root / ("services-" + target + ".json")
    if os.path.lexists(record):
        regular(record)
        plan = json.loads(record.read_bytes())
        require(plan["previous"] == previous and plan["pins"] == pins
                and plan["schema"] == schema and set(plan["before"]) == set(UNITS),
                "SERVICE_TRANSACTION_CHANGED")
    else:
        require(not rollback and current(root) == previous, "NO_PREDECESSOR")
        before = {name: host.state(name) for name in UNITS}
        require(before[UNITS[0]]["active"] is True, "NO_RUNNING_OWNER")
        plan = dict(previous=previous, pins=pins, schema=schema, before=before)
        require(host.preflight(previous) is True, "PRECHECK")
        atomic_record(root, record.name, plan)
    before = plan["before"]
    require(all(host.state(n)["autostart"] == before[n]["autostart"] for n in UNITS),
            "SERVICE_POLICY_CHANGED")
    def observed_owner():
        first, second = host.observe()
        for name in UNITS:
            now = host.state(name)
            require(now["autostart"] == before[name]["autostart"]
                    and now["active"] is before[name]["active"], "SERVICE_POLICY_CHANGED")
        require(host.state(UNITS[0])["pid"] == second["instance_owner"]["pid"]
                and host.routed(target) is True, "OWNER_CHANGED")
        require(technical_start(first, second, target), "START_NOT_PROVEN")
        return first, second
    state = root / "transaction.json"
    if os.path.lexists(state):
        regular(state)
        tx = json.loads(state.read_bytes())
        if tx.get("target") == target:
            require(tx["previous"] == previous and tx["schema"] == schema, "TRANSACTION_CHANGED")
            if tx["phase"] == "COMMITTED":
                require(current(root) == tx["active"] == target and not rollback
                        and host.routed(target) is True, "ALREADY_FINISHED")
                observed_owner()
                return tx
            if tx["phase"] in ("REVERTING", "REVERTED"):
                require(rollback, "REVERT_ONLY")
    def stopped():
        return all(host.state(n)["active"] is False and host.state(n)["pid"] == 0 for n in UNITS)
    def recheck():
        return host.neutral() is True and stopped() and command_history(data, db) in ("CLEAR", "ARCHIVED_RESET")
    check_history(data, db, running=host.state(UNITS[0])["active"])
    host.stop(UNITS)
    require(stopped(), "SERVICE_ACTIVE")
    tx = transition(root, target, data=data, db=db, stopped=stopped, neutral=recheck,
                    schema=schema, prior_schema=prior_schema, rollback=rollback)
    active = tx["active"]
    with offline(data, db, stopped):
        verify_slot(root / active, active, pins[active])
        require(current(root) == active and recheck(), "RECHECK_FAILED")
        host.route(active, previous)
        require(stopped() and host.routed(active) is True, "UNIT_READBACK")
        plan["routed"] = active
        atomic_record(root, record.name, plan)
    if active == previous:
        return tx
    try:
        for unit in UNITS:
            if before[unit]["active"]:
                host.start(unit)
        first, second = observed_owner()
        return commit(root, first, second)
    except BaseException:
        host.stop(UNITS)
        require(stopped(), "STOP_UNCONFIRMED")
        raise
