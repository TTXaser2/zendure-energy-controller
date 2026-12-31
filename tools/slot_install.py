# SPDX-License-Identifier: AGPL-3.0-or-later
"""V18.5, V19.0.0 and V19.0.1 to V19.0.2: same data contracts, no migration or replay of an old order."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import evcc_interlock as evcc
from operational_events import OperationalEventJournal
from tools import deployment_contract as dc, hotfix_update as hw, program_slots as slots
from tools.program_slots import Hold, require
from version import APP_BUILD_ID, APP_VERSION
from zen_http_command import LocalWriter, binding, command_stamp, device_issue, zero_observation

OLD, PRIOR_HASH = hw.SOURCES["18.5.0"]
NEW = APP_BUILD_ID
SLOT_SOURCES = {hw.SOURCES[v][0]: v for v in ("19.0.0", "19.0.1")}
SCHEMA = "V18.5.0-V19.0.2-unchanged"
UNITS = hw.UNITS
DATA = Path("/opt/zendure-controller")
ROOT = Path("/opt/zec-programs")
SYSTEM = Path("/etc/systemd/system")


def digest(path):
    slots.regular(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def neutral_series(read, identity, pause=time.sleep, clock=time.time):
    last = None
    for _ in range(3):
        if last:
            pause(3)
        row = read()
        ts, mid, _ = command_stamp(row, identity)
        p = row["properties"]
        require(abs(clock() - ts) < 30 and zero_observation(p)
                and type(p.get("gridOffMode")) is int and p["gridOffMode"] in (0, 2)
                and device_issue(p) in ("", "FAULT_2_IDLE")
                and (not p["faultLevel"] or p["smartMode"] == 0), "DEVICE_NOT_NEUTRAL")
        mode = p["acMode"], p["smartMode"], p["gridOffMode"], p["faultLevel"]
        require(not last or (ts > last[0] and mid > last[1] and mode == last[2]), "REPORT_SEQUENCE")
        last = ts, mid, mode
    return True


def check_status(row, pid, build):
    runtime = row["settings_runtime"]
    require(row["controller_build_id"] == build and row["instance_owner_active"] is True
            and row["instance_owner_pid"] == pid and row["current_mode"] == "STOP_HOLD"
            and runtime["config_health"] == "valid" and runtime["startup_mode"] == "NORMAL"
            and runtime["pending_restart"] is False, "STOP_HOLD_REQUIRED")
    require(row["command_unresolved_write"] is None and not row.get("http_stop_pending")
            and not row.get("command_continuity_arm_failed")
            and not row.get("command_channel_pending") and not row.get("smart_activation_pending")
            and all(row.get(key) is False for key in ("command_late_effect_guard_active",
                    "command_uncertain_mqtt_active", "command_not_effective_active")),
            "OPEN_COMMAND")


def check_interlock(home, cfg, expected):
    pin = evcc.private_file(home / ".zec-evcc-binding")
    require(pin == expected, "EVCC_BINDING_CHANGED")
    if pin not in (None, "OFF"):
        require(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin), "EVCC_BINDING")
        mode, token = evcc.sample(evcc.identity(cfg), evcc.credential(home))
        require(token == pin and mode == "normal", "EVCC_HAS_CONTROL")


class System:
    def __init__(self, data, root, units, cfg):
        self.data, self.root, self.units = data, root, units
        self.config = digest(data/"config.json")
        self.port = dc.validate_web_port(cfg.get("WEB_PORT", 8080))
        self.reader = LocalWriter(binding(cfg))
        self.home, self.cfg = Path.home(), cfg
        self.pin = evcc.private_file(self.home / ".zec-evcc-binding")
        self.paths = {}
        for unit in UNITS:
            path = data/"systemd"/unit
            slots.regular(path)
            self.paths[unit] = path.read_bytes()

    def state(self, unit):
        return hw.service_state(unit)

    def call(self, *args):
        return subprocess.run(list(args), check=True, timeout=65, capture_output=True, text=True).stdout

    def stop(self, names):
        self.call("sudo", "systemctl", "stop", *names)

    def start(self, name):
        self.call("sudo", "systemctl", "start", name)

    def neutral(self):
        require(digest(self.data/"config.json") == self.config, "CONFIG_CHANGED")
        neutral_series(self.reader.request, self.reader.identity["sn"])
        check_interlock(self.home, self.cfg, self.pin)
        return True

    def preflight(self, previous):
        owner = self.state(UNITS[0])
        require(owner["active"], "SOURCE_NOT_RUNNING")
        status = hw.local_json(self.port, "/status")
        check_status(status, owner["pid"], previous)
        expected = "OFF" if self.pin in (None, "OFF") else "NORMAL"
        require(status.get("evcc_interlock") == expected, "EVCC_NOT_RELEASED")
        require(self.routed(previous) and self.neutral(), "PRIOR_UNITS")
        return True

    def content(self, name, unit):
        if name == OLD:
            return self.paths[unit]
        require(name == NEW or name in SLOT_SOURCES, "UNKNOWN_BUILD")
        return slots.service_unit(self.root/name, unit, DATA, ROOT)

    def installed(self, unit):
        path = self.units/unit
        info = slots.regular(path)
        require(info.st_uid == 0 and info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o644,
                "UNIT_OWNERSHIP")
        require(not self.call("systemctl", "show", unit, "-p", "DropInPaths", "--value").strip(),
                "CUSTOM_UNIT")
        return path.read_bytes()

    def routed(self, name):
        return all(self.installed(u) == self.content(name, u) and
                   self.call("systemctl", "show", u, "-p", "NeedDaemonReload", "--value").strip() == "no"
                   for u in UNITS)

    def route(self, active, previous):
        for unit in UNITS:
            actual = self.installed(unit)
            require(actual in (self.content(previous, unit), self.content(NEW, unit)), "UNIT_CHANGED")
            expected = self.content(active, unit)
            if actual == expected:
                continue
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                source = Path(tmp)/unit
                source.write_bytes(expected)
                dest = self.units/unit
                work = self.units/("." + unit + "." + os.urandom(8).hex())
                self.call("sudo", "install", "-o", "root", "-g", "root", "-m", "0644",
                          str(source), str(work))
                require(work.read_bytes() == expected, "UNIT_STAGING")
                self.call("sudo", "mv", "-T", "--", str(work), str(dest))
                self.call("sudo", "sync", "-f", str(dest))
        self.call("sudo", "systemctl", "daemon-reload")

    def observe(self):
        deadline = time.monotonic() + 55
        first = None
        while time.monotonic() < deadline:
            time.sleep(1)
            try:
                sample = hw.local_json(self.port, "/health")
            except (OSError, ValueError):
                continue
            if sample.get("build_id") != NEW or not sample.get("completed_cycle"):
                continue
            if first is None:
                first = sample
            elif slots.technical_start(first, sample, NEW):
                check_status(hw.local_json(self.port, "/status"), self.state(UNITS[0])["pid"], NEW)
                require(self.neutral(), "POST_START_POWER")
                if self.state(UNITS[1])["active"]:
                    replay = hw.local_json(8090, "/health")
                    require(replay.get("status") == "ok" and replay.get("version") == APP_VERSION
                            and replay.get("schema") == "ZEC-MEASUREMENT-V4", "REPLAY_NOT_READY")
                return first, sample
        raise Hold("NO_HEALTHY_CYCLES")


def deploy(data, package, record, txid, archive_hash, report, log, *, preview, undo, system=System):
    root = data.parent/"zec-programs"
    require(data.resolve(strict=True) == data and os.getcwd() == str(data), "DATA_DIRECTORY")
    require(re.fullmatch(r"[0-9]{8}_[0-9]{6}-[0-9]+", txid) and
            re.fullmatch(r"[a-f0-9]{64}", archive_hash), "INVALID_TRANSACTION")
    raw = data/"config.json"
    slots.regular(raw)
    cfg = json.loads(raw.read_bytes())
    require(cfg["MANUAL_MODE"] == "STOP_HOLD", "STOP_HOLD_REQUIRED")
    db = Path(OperationalEventJournal(lambda: cfg, None).path())
    require(db.resolve(strict=True) == db and data in db.parents, "JOURNAL_LOCATION")
    slots.regular(db)
    last = dc._lifecycle_load(record)
    resuming = last and last["phase"] not in dc.LIFECYCLE_TERMINAL
    if resuming:
        previous = last["source_build"]
    elif os.path.lexists(root):
        previous = dc.active_program_root(data).name
        require(last and last["phase"] == "COMMITTED" and last["target_build"] == previous
                and previous in SLOT_SOURCES, "PREVIOUS_TRANSACTION")
    else:
        previous = OLD
    require(previous == OLD or previous in SLOT_SOURCES, "UNKNOWN_BUILD")
    version = "18.5.0" if previous == OLD else SLOT_SOURCES[previous]
    known, pin = hw.SOURCES[version]
    require(previous == known, "UNKNOWN_BUILD")
    prior = data if previous == OLD else root/previous
    pins = {previous: pin, NEW: digest(package/"V19_0_2_SOURCE_MANIFEST.sha256")}
    slots.verify_slot(prior, previous, pin, installed=prior == data)
    slots.verify_slot(package, NEW, pins[NEW])
    for unit in UNITS:
        slots.service_unit(package, unit, DATA, ROOT)
    host = system(data, root, SYSTEM, cfg)
    identity = dc._lifecycle_identity(data)
    phase = None
    if resuming:
        require(last["target"] == str(data) and last["original_target_identity"] == identity
                and last["operation"] == "INSTALL" and last["package_sha256"] == archive_hash
                and last["source_build"] == previous and last["target_build"] == NEW
                and last["phase"] in ("PREPARING","PREPARED","TREE_MUTATED","ROLLBACK_IN_PROGRESS"),
                "OTHER_TRANSACTION")
        phase, txid = last["phase"], last["transaction_id"]
        require(phase != "ROLLBACK_IN_PROGRESS" or undo, "REVERT_ONLY")
    else:
        require(dc.inspect_rollback_lifecycle(target=data, record=record)["ok"]
                and not undo, "PREVIOUS_TRANSACTION")
    if os.path.lexists(root):
        require(root.resolve(strict=True) == root and root.is_dir()
                and root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077, "SLOT_DIRECTORY")
    slots.check_history(data, db, running=host.state(UNITS[0])["active"])
    if phase is None or not os.path.lexists(root/("services-"+NEW+".json")):
        require(host.preflight(previous), "PRECHECK")
    require(shutil.disk_usage(data.parent).free > 96 * 1024**2 or undo, "PROGRAM_SPACE")
    if preview:
        print("PREFLIGHT_RESULT=PASS\nINSTALL_MODE=SUPPORTED_UPDATE\nPRODUCTIVE_CHANGES=NONE")
        return
    def advance(step):
        nonlocal phase
        result = dc.record_deployment_phase(record=record, target=data, transaction_id=txid,
                    phase=step, operation="INSTALL", package_sha256=archive_hash,
                    source_build=previous, target_build=NEW, install_log=str(log), install_report=str(report),
                    verification="ROLLBACK_VERIFIED" if step=="ROLLBACK_VERIFIED_NO_TREE" else "")
        require(result["ok"], "DEPLOYMENT_RECORD_" + step)
        phase = step
    if not phase:
        advance("PREPARING")
    if not os.path.lexists(root):
        require(phase == "PREPARING", "LOST_PROGRAMS")
        host.call("sudo", "install", "-d", "-m", "0700", "-o", "pi", "-g", "pi", str(root))
    require(root.resolve(strict=True) == root and root.stat().st_uid == os.getuid()
            and not root.stat().st_mode & 0o077, "SLOT_PERMISSIONS")
    if phase == "PREPARING":
        if prior == data:
            slots.retain_installed(root, data, previous, pin)
        if not os.path.lexists(root/NEW):
            slots.stage(root, package, NEW, pins[NEW])
        slots.verify_slot(root/NEW, NEW, pins[NEW])
        if slots.current(root) is None:
            slots.select(root, previous)
        require(slots.current(root) == previous, "INITIAL_POINTER")
        advance("PREPARED")
    if phase == "PREPARED":
        advance("TREE_MUTATED")
    if undo and phase != "ROLLBACK_IN_PROGRESS":
        require(os.path.lexists(root/"transaction.json")
                and json.loads((root/"transaction.json").read_bytes())["phase"] != "COMMITTED",
                "NO_REVERSIBLE_SWITCH")
        advance("ROLLBACK_IN_PROGRESS")
    tx = slots.service_transition(root, data, db, previous, NEW, pins, host, SCHEMA, SCHEMA, rollback=undo)
    require(dc.active_program_root(data) == (prior if undo else root/NEW), "ACTIVE_PROGRAM")
    if undo:
        require(tx["phase"] == "REVERTED" and host.routed(previous), "REVERT_FAILED")
        advance("ROLLBACK_VERIFIED_NO_TREE")
        print("PROGRAM_REVERTED. Dienste bleiben gestoppt. Keine Betriebsfreigabe.")
        return
    require(tx["phase"] == "COMMITTED" and host.routed(NEW), "COMMIT_FAILED")
    result = dict(format="ZEC_V16_2_0_INSTALL_REPORT_V1", status="ok", completed_epoch_s=time.time(),
                  install_mode="SUPPORTED_UPDATE", package_sha256=archive_hash,
                  source=dict(version=version, build_id=previous), target=dict(version=APP_VERSION, build_id=NEW),
                  installation_result="PASS_WITH_WARNINGS", readiness_acceptance="TECHNICAL_STOP_HOLD",
                  command_effect_verification="NOT_EVALUABLE", operational_release=False,
                  allow_degraded_telemetry=False, protected_update=False, graph_core_v3_preserved=True,
                  web_endpoint=dict(host="127.0.0.1",port=host.port), previous_program=str(root/previous),
                  transaction_id=txid, install_log=str(log))
    slots.atomic_record(report.parent, report.name, result)
    advance("COMMITTED")
    print("TECHNICAL_STOP_HOLD. Keine Betriebsfreigabe. Bericht", report)


def main():
    data, record, fd, txid, package_hash, report, log, preview, undo = sys.argv[1:]
    package = Path(__file__).resolve().parents[1]
    require(Path(data) == DATA and os.getuid() != 0 and
            os.path.samestat(DATA.parent.stat(), os.fstat(int(fd))), "INSTALLER_CONTEXT")
    require("ZEC_V19_0_2_RELEASE_HOLD=0\n" in
            (package/"tools/install_zendure_controller.sh").read_text(), "RELEASE_HOLD")
    fcntl.flock(int(fd), fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.chdir(DATA)
    deploy(DATA, package, Path(record), txid, package_hash, Path(report), Path(log),
           preview=preview=="1", undo=undo=="1")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Hold) else type(exc).__name__
        hints = {
            "STOP_HOLD_REQUIRED": "Stop/Hold wählen und speichern. Danach die Vorprüfung wiederholen.",
            "OPEN_COMMAND": "Ein Speicherbefehl ist noch offen. Stop/Hold beibehalten und die Leistung am Speicher prüfen.",
            "EVCC_NOT_RELEASED": "EVCC steuert den Speicher. Bitte die Rückgabe abwarten.",
            "EVCC_HAS_CONTROL": "EVCC steuert den Speicher. Bitte die Rückgabe abwarten.",
            "DEVICE_NOT_NEUTRAL": "Der Speicher meldet keinen stabilen Stillstand. Leistung und Gerätestatus prüfen.",
            "HISTORY_OR_SERVICE": "Offener Befehlsvorgang oder unbekannte Datei. Keine Dateien löschen. Installationslog prüfen.",
        }
        raise SystemExit("Update angehalten. " + hints.get(reason, "Installationslog prüfen.") + " (" + reason + ")") from None
