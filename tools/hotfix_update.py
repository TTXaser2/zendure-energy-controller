# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private installer helpers. No device I/O, no control authorization."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import http.client
import subprocess
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from command_continuity import CommandContinuityAnchor
from tools import deployment_contract as dc
from version import APP_BUILD_ID, APP_VERSION

SOURCES = {
    "19.0.1": ("v19.0.1-20261230", "4982aed2a171092c555429e5b382832155a6dd80285f91e9cb921e0f3fc8a051"),
    "19.0.0": ("v19.0.0-20261229", "2a6f083ea8b24f12e64a56e5228027bf3831e3395794d212c4092f1cb6b3a762"),
    "18.5.0": ("v18.5.0-20261222", "e9418304cb2bef71ad34624202e936ab939652c18b06820e2d6c12dd0c700f72"),
    "18.4.9": ("v18.4.9-20261221", "c4c2c22c07d01c9e22432ff6454c987c1aa1361632fa8cb9676c7c0b2e7eaede"),
    "18.4.8": ("v18.4.8-20261220", "30fb40cad09149cae05b530212f83724b5e9ce822d6154333bf06633d1d9d298"),
    "18.4.7": ("v18.4.7-20261219", "afed39c5b697750ec2b5c91b87e1715adf887050f0d5bf3548088b9e0cd6862a"),
    "18.4.6": ("v18.4.6-20261218", "16616fa044923194c5ded1a6d52715264e8a3108857d1c76fc1cf668eda14215"),
    "18.4.4": ("v18.4.4-20261211", "3aeda2cb5c194edd27e93c4802ff752447e348658bba5eeb50cc45264409f48b"),
    "18.4.5": ("v18.4.5-20261215", "c7db005c65931b6da4057fedba8d510637d83cae7dfd40211eb939f9dab8aaf0"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def review(target, record, tx, lock, *, commit=False):
    """Retain the failed tree and the warning. Never manufacture ROLLBACK_VERIFIED."""
    require(os.path.samestat(target.parent.stat(), os.fstat(lock)), "deployment lock")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    d = dc._lifecycle_load(record)
    require(d and re.fullmatch(r"[0-9]{8}_[0-9]{6}-[0-9]+", tx)
            and d["transaction_id"] == tx and d["target"] == str(target)
            and d["operation"] == "INSTALL", "transaction identity")
    require((d["phase"] == "NEEDS_REVIEW" and d.get("last_recorded_phase") == "ROLLBACK_TREE_RESTORED"
             and d["verification"] == "ROLLBACK_COMPLETED_WITH_WARNINGS")
            or (d["phase"] == "ROLLBACK_RESTORED" and d["verification"] == "ROLLBACK_VERIFIED"),
            "restore not completed")
    identity = dc._lifecycle_identity(target)
    require(identity and identity == d["target_identity"] == d["restore_rename_identity"]
            and d["original_target_identity"] == d["rescue_rename_identity"] != identity, "target identity")
    stage = d["rollback_stage"]
    root = Path(stage["path"])
    require(root.parent == target.parent and dc._ROLLBACK_ROOT_NAME.fullmatch(root.name)
            and not os.path.ismount(root) and dc._lifecycle_identity(root) ==
            {"device": stage["device"], "inode": stage["inode"]}, "retained tree changed")
    source = dc.read_identity(target / "version.py")["version"]
    build, digest = SOURCES[source]
    require(d["source_build"] == build and dc.verify_release_identity(
        target / "version.py", expected_version=source, expected_build=build)["ok"], "restore build")
    manifest = "V" + source.replace(".", "_") + "_SOURCE_MANIFEST.sha256"
    require(not (target / manifest).is_symlink() and dc._sha256_file(target / manifest) == digest
            and dc.verify_source_manifest(root=target, manifest_name=manifest, installed_tree=True)["ok"],
            "restored program differs")
    backup = d["backup"]
    path = record.parent / "Downloads" / ("zendure-controller-backup-" + tx.split("-")[0] + ".tar.gz")
    info = path.lstat()
    require(str(path) == backup["path"] and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_size == backup["size"] > 0 and dc._sha256_file(path) == backup["sha256"]
            and os.path.samestat(info, path.lstat()), "backup verification")
    # Inspect also all other rollback roots. Do not forgive an unrelated inspection error.
    inspection = dc.inspect_rollback_lifecycle(target=target, record=record)
    require(inspection.get("transaction_id") == tx and inspection.get("recovery")
            and any(s["path"] == str(root) for s in inspection["retained_roots"]), "root review")
    if not commit:
        return
    original = record.read_bytes()
    require(json.loads(original) == d and dc._lifecycle_load(record) == d, "journal changed")
    saved = Path(tempfile.mkdtemp(prefix="ZEC_review_" + tx + "_", dir=path.parent))
    archive = saved / "original.json"
    with archive.open("xb") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(original)
        file.flush()
        os.fsync(file.fileno())
    dc._sync_recovery_directories(saved, saved.parent)
    require(archive.read_bytes() == original and dc._lifecycle_load(record) == d
            and dc._lifecycle_identity(target) == identity, "archive/revalidation")
    # Preserve the original and the exact scope of the operator's disposition separately.
    detail = dict(d, phase="ROLLBACK_REVIEWED_RETAINED", previous_phase=d["phase"],
                  review_archive=str(archive), review_sha256=dc._sha256_file(archive),
                  retained_roots=inspection["retained_roots"], updated_epoch_s=time.time())
    dc._persist_deployment_record(saved / "review.json", detail)
    dc._persist_deployment_record(record, detail)
    print("ROLLBACK_RETAINED", saved)


def anchor(target):
    known, binding = CommandContinuityAnchor(target / "zendure_controller.instance.lock").load()
    require(known and binding, "no bound open history for --protected-update")
    cfg = json.loads((target / "config.json").read_bytes())
    identity = (cfg["DEVICE_ID"], (str(cfg["MQTT_BROKER"]), str(cfg.get("MQTT_PORT", 1883))))
    require(all((identity[0], *identity[1])) and hashlib.sha256(json.dumps(identity).encode()).hexdigest()
            == binding, "device or broker differs from open incident")
    return binding


def protected(health, ready, status, pid):
    """Prove technical startup under inherited inhibition. Never report READY."""
    owner = ready["instance_owner"]
    require(type(pid) is int and pid > 1 and owner["active"] is True and owner["pid"] == pid
            and owner["build_id"] == APP_BUILD_ID and owner["since_utc"], "owner")
    for item in (health, ready):
        require(item["version"] == APP_VERSION and item["build_id"] == APP_BUILD_ID
                and all(item["instance_owner"][k] == owner[k] for k in ("pid","active","build_id","since_utc")),
                "identity")
    require(health["alive"] is True and health["status"] == "ok" and ready["ready"] is False
            and ready["status"] in ("degraded", "safe_state")
            and status["controller_build_id"] == APP_BUILD_ID and status["instance_owner_pid"] == pid
            and status["instance_owner_active"] is True and status["instance_owner_build_id"] == APP_BUILD_ID,
            "health")
    for item in (ready, status):
        settings = item["settings_runtime"]
        require(settings["config_health"] == "valid" and settings["startup_mode"] == "NORMAL"
                and settings["pending_restart"] is False and settings["effective_source"] == "primary", "config")
    guards = ready["checks"]["command_guards"]
    history = status["command_unresolved_write"]
    require("command_guards" in ready["failed_checks"] and guards["ok"] is False
            and guards["unresolved_write"] is True and guards["continuity_arm_failed"] is False
            and guards["lifecycle_state"] == status["command_lifecycle_state"] == "UNRESOLVED_WRITE"
            and history["state"] == "OPEN_HISTORY" and history["historical_only"] is True
            and history["binding_consistent"] is True and history.get("open_incidents", 0) >= 1
            and not history.get("unclean_owner") and status["command_unresolved_persistence"] == "AVAILABLE",
            "no intact inherited inhibition")
    checks = ready["checks"]
    require(checks["controller"]["consecutive_errors"] == 0 and checks["mqtt"]["connected"] is True
            and checks["mqtt"]["ok"] is True and type(status["loop_counter"]) is int
            and status["loop_counter"] > 0, "controller or broker")
    for key in ("zendure_command_input_limit_w","zendure_command_output_limit_w","zendure_system_signed_power"):
        require(key in status and (status[key] is None or (type(status[key]) in (int,float) and status[key] == 0)), "non-neutral observation")
    require(type(history["journal_id"]) is int and history["journal_id"] > 0, "journal")
    return pid, history["journal_id"], status["loop_counter"]


UNITS = ("zendure-controller.service", "zendure-replay.service", "zendure-status-preview.service")
RELEASE_1847 = "03e26c55a3e2716b1e4aee3329921f68d504a9bd952a685ab0455dedfc12e1c0"


def locked_install(target, record, tx, lock, phase):
    require(os.path.samestat(target.parent.stat(), os.fstat(lock)), "deployment lock")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    d = dc._lifecycle_load(record)
    require(d and re.fullmatch(r"[0-9]{8}_[0-9]{6}-[0-9]+", tx)
            and d["transaction_id"] == tx and d["target"] == str(target)
            and d["operation"] == "INSTALL" and d["phase"] == phase
            and d["target_identity"] == dc._lifecycle_identity(target), "installation identity")
    return d


def service_state(unit):
    require(unit in UNITS, "unknown unit")
    cp = subprocess.run(["systemctl", "show", unit, "--property=LoadState,ActiveState,MainPID,UnitFileState,FragmentPath"],
                        capture_output=True, text=True, timeout=5, check=True)
    data = dict(line.split("=", 1) for line in cp.stdout.splitlines())
    require(data["LoadState"] == "loaded" and data["ActiveState"] in ("active", "inactive")
            and data["FragmentPath"] == "/etc/systemd/system/" + unit
            and data["UnitFileState"] in ("enabled", "disabled", "static", "enabled-runtime")
            and (int(data["MainPID"]) > 1 if data["ActiveState"] == "active" else int(data["MainPID"]) == 0),
            "unit is unavailable or transitioning: " + unit)
    return dict(active=data["ActiveState"] == "active", autostart=data["UnitFileState"],
                pid=int(data["MainPID"]), fragment=data["FragmentPath"])


def local_json(port, endpoint):
    timeout = 20 if endpoint in ("/api/graph/v1/runtime", "/api/graph/v1/workspace") else 3
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request("GET", endpoint)
        r = c.getresponse()
        require((r.status == 200 or (endpoint == "/ready" and r.status == 503)) and not r.getheader("Location"), "unexpected service response")
        raw = r.read(2097153)
        require(len(raw) <= 2097152, "oversize service response")
        return json.loads(raw)
    finally:
        c.close()


def verify_services(before, version):
    observed = {unit: service_state(unit) for unit in UNITS}
    for unit, current in observed.items():
        previous = before[unit]
        require(current["autostart"] == previous["autostart"], "autostart changed: " + unit)
        require(current["active"] == (unit == UNITS[0] or previous["active"]), "unexpected activity: " + unit)
    if observed[UNITS[1]]["active"]:
        health = local_json(8090, "/health")
        require(health.get("status") == "ok" and health.get("version") == version
                and health.get("schema") == "ZEC-MEASUREMENT-V4" and service_state(UNITS[1]) == observed[UNITS[1]],
                "Replay on port 8090 not verified")
    return observed


def remember_services(target, record, tx, lock, flags):
    d = locked_install(target, record, tx, lock, "PREPARING")
    before = {unit: service_state(unit) for unit in UNITS}
    require("services_before" not in d and [str(int(s["active"])) for s in before.values()] == list(flags),
            "service state changed before stop")
    d["services_before"] = before
    dc._persist_deployment_record(record, d)
    require(dc._lifecycle_load(record) == d, "service evidence readback")


def inspect_interrupted(target, record, tx, lock):
    """No mutation. A matching program tree alone is not installation acceptance."""
    d = locked_install(target, record, tx, lock, "TREE_MUTATED")
    stamp, pid = tx.split("-")
    require(not Path("/proc", pid).exists(), "old installer PID still in use")
    require(d["source_build"] in {SOURCES[k][0] for k in ("18.4.4","18.4.5","18.4.6")}
            and d["target_build"] == SOURCES["18.4.7"][0] and d["package_sha256"] == RELEASE_1847
            and "rollback_stage" not in d and d["target_identity"] == d["original_target_identity"],
            "not a supported interrupted V18.4.7 update")
    home = record.parent
    files = home / "Downloads"
    backup = files / ("zendure-controller-backup-" + stamp + ".tar.gz")
    report = files / ("zec_v18_4_7_install_report_" + stamp + ".json")
    root = Path("/var/backups/zec-v18.4.7-root-artifacts-" + stamp)
    require(str(backup) == d["backup"]["path"] and str(root) == d["root_backup"]
            and str(report) == d["install_report"] and files.resolve() == files, "unexpected artifact path")
    info = backup.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
            and info.st_size == d["backup"]["size"] > 0 and dc._sha256_file(backup) == d["backup"]["sha256"]
            and os.path.samestat(info, backup.lstat()), "recovery archive mismatch")
    name = "V18_4_7_SOURCE_MANIFEST.sha256"
    manifest = target / name
    require(not manifest.is_symlink() and dc._sha256_file(manifest) == SOURCES["18.4.7"][1]
            and dc.verify_source_manifest(root=target, manifest_name=name, installed_tree=True)["ok"]
            and dc.verify_release_identity(target/"version.py",expected_version="18.4.7",
                                          expected_build=d["target_build"])["ok"], "target identity mismatch")
    for line in manifest.read_text().splitlines():
        rel = line.split(maxsplit=1)[1].removeprefix("./")
        mode = 0o750 if rel.endswith(".sh") or (rel.startswith("tools/") and rel.endswith(".py")) else 0o640
        info = (target / rel).lstat()
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == mode, "target ownership or mode: " + rel)
    require(dc._lifecycle_load(record) == d, "journal changed")
    return dict(transaction=tx, phase=d["phase"], program_verified=True, backup_verified=True,
                root_backup=str(root), report_present=os.path.lexists(report),
                previous_services=d.get("services_before"), services_now={u:service_state(u) for u in UNITS},
                result="FURTHER_CHECKS_REQUIRED")



def observe_previous(pid, degraded):
    """Use the same readiness policy with the identity fixed to the interrupted build."""
    from tools.evaluate_installation_readiness import observe_neutral, observation_key
    build = SOURCES["18.4.7"][0]
    h = local_json(8080, "/health")
    kind, why, r, s = observe_neutral(
        lambda: (local_json(8080, "/ready"), local_json(8080, "/status")),
        identity=("18.4.7", build), allow=degraded)
    require(kind in ("READY", "DEGRADED_TELEMETRY", "NEUTRAL_STANDBY"), why)
    owner = r["instance_owner"]
    require(h["alive"] is True and h["status"] == "ok" and h["version"] == "18.4.7"
            and h["build_id"] == build == s["controller_build_id"]
            and owner["active"] is True and owner["pid"] == pid == s["instance_owner_pid"]
            and owner["since_utc"] and owner["build_id"] == build
            and all(h["instance_owner"][k] == owner[k] for k in ("pid","active","build_id","since_utc")),
            "running controller identity")
    require(s["current_mode"] == r["checks"]["controller"]["mode"] == "STOP_HOLD"
            and s["zendure_command_state_complete"] is True and s["actual_zendure_power_valid"] is True
            and s["soc_valid"] is True and 0 <= s["actual_zendure_power_age_s"] <= 5
            and all(type(s[k]) in (int,float) and s[k] == 0 for k in (
                "zendure_command_input_limit_w","zendure_command_output_limit_w","zendure_system_signed_power"))
            and type(s["loop_counter"]) is int and s["loop_counter"] > 0, "STOP_HOLD or neutral evidence missing")
    if kind == "NEUTRAL_STANDBY":
        return kind, observation_key(r), (s["loop_counter"], s["zendure_local_api_success_sequence"])
    return kind, owner["since_utc"], s["loop_counter"]


def resume_interrupted(target, record, tx, lock, replay, degraded):
    """Complete only the old transaction. Never start or restart the writer."""
    require(replay in ("active","inactive") and degraded in ("0","1"), "explicit Replay decision required")
    info = inspect_interrupted(target,record,tx,lock)
    d = locked_install(target,record,tx,lock,"TREE_MUTATED")
    before = info["services_now"]
    controller, reader, preview = (before[u] for u in UNITS)
    want = replay == "active"
    require(controller["active"] and not preview["active"] and (want or not reader["active"]),
            "service conflict (no service will be stopped)")
    if d.get("services_before"):
        old = d["services_before"]
        require(old[UNITS[1]]["active"] == want and not old[UNITS[2]]["active"]
                and all(old[u]["autostart"] == before[u]["autostart"] for u in UNITS), "prior state differs")
    path = Path(d["install_report"])
    identity = dict(transaction_id=tx, package_sha256=RELEASE_1847, release_backup=d["backup"],
                    root_artifact_backup=d["root_backup"], replay_requested=replay,
                    autostart={u:before[u]["autostart"] for u in UNITS}, allow_degraded_telemetry=degraded=="1")
    existing = None
    if info["report_present"]:
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_nlink == 1
                and stat.S_IMODE(st.st_mode) == 0o600 and st.st_size < 65536, "unsafe report")
        existing = json.loads(path.read_bytes())
        require(all(existing[k] == v for k,v in identity.items()) and existing["resumed"] is True,
                "conflicting report")
    # Staged unit files must agree with the installed tree, even when Replay was inactive.
    for name, installed, mode in [
            ("zendure-controller-restart","/usr/local/sbin/zendure-controller-restart",0o755),
            ("zendure-controller-sudoers","/etc/sudoers.d/zendure-controller",0o440),
            *((u,before[u]["fragment"],0o644) for u in UNITS)]:
        subprocess.run(["sudo","python3","-I","-c",
                        "import os,stat,sys,hashlib;p=sys.argv[1];s=os.lstat(p);"
                        "sys.exit(0 if stat.S_ISREG(s.st_mode) and s.st_uid==s.st_gid==0 and "
                        "stat.S_IMODE(s.st_mode)==int(sys.argv[2]) and "
                        "hashlib.sha256(open(p,'rb').read()).hexdigest()==sys.argv[3] else 1)",
                        installed,str(mode),dc._sha256_file(target/"systemd"/name)],check=True,timeout=15)
    kind, owner, loop = observe_previous(controller["pid"], degraded=="1")
    runtime = local_json(8080,"/api/graph/v1/runtime")
    workspace = local_json(8080,"/api/graph/v1/workspace")["runtime"]
    require(runtime["control_readiness_impact"]=="NONE" and all(x["read_mode"]=="V3_NATIVE"
            and x["workspace_ready"] is True for x in (runtime,workspace)), "graph not ready")
    if want and not reader["active"]:
        require(service_state(UNITS[1]) == reader, "Replay changed")
        subprocess.run(["sudo","systemctl","start",UNITS[1]], check=True,timeout=30)
    expected = dict(before)
    expected[UNITS[1]] = dict(reader, active=want)
    # Polling the same cached report twice is not a second neutral observation.
    confirmations = 1
    for _ in range(10):
        time.sleep(3)
        now = verify_services(expected,"18.4.7")
        sample, epoch, current = observe_previous(controller["pid"], degraded=="1")
        require(now[UNITS[0]] == controller and owner == epoch and kind == sample, "unstable runtime")
        if kind == "NEUTRAL_STANDBY":
            require(current[0] >= loop[0] and current[1] >= loop[1], "reversed observation")
            if current[0] == loop[0] or current[1] == loop[1]:
                continue
        else:
            require(current > loop, "unstable runtime")
        loop = current
        confirmations += 1
        if confirmations >= 3:
            break
    require(confirmations >= 3, "three fresh neutral reports required")
    source = next(v for v,b in SOURCES.items() if b[0]==d["source_build"])
    payload = dict(identity,format="ZEC_V16_2_0_INSTALL_REPORT_V1",status="ok",resumed=True,
                   target=dict(version="18.4.7",build_id=d["target_build"]),
                   source=dict(version=source,build_id=d["source_build"]),install_mode="SUPPORTED_UPDATE",
                   readiness_acceptance={"READY": "FULL_READY", "NEUTRAL_STANDBY": "NEUTRAL_STANDBY",
                                         "DEGRADED_TELEMETRY": "DEGRADED_TELEMETRY_ACCEPTED"}[kind],
                   command_effect_verification="NOT_EVALUABLE", installation_result="PASS_WITH_WARNINGS",
                   prior_autostart_verified=bool(d.get("services_before")),
                   completed_epoch_s=existing["completed_epoch_s"] if existing else time.time())
    require(dc._lifecycle_load(record)==d and dc._lifecycle_identity(target)==d["target_identity"],"journal changed")
    if existing is None:
        # Atomic no-clobber publication. A crash before COMMITTED allows verified reuse.
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            stage = Path(tmp)/"report.json"
            dc._persist_deployment_record(stage,payload)
            os.link(stage,path)
            stage.unlink()
            dc._sync_recovery_directories(path.parent)
    require(json.loads(path.read_bytes())==payload and dc._lifecycle_load(record)==d, "report readback")
    outcome = dc.record_deployment_phase(record=record,target=target,transaction_id=tx,
                                         phase="COMMITTED",operation="INSTALL",verification="RESUMED_"+kind)
    require(outcome["ok"] and dc._lifecycle_load(record)["phase"]=="COMMITTED","commit failed")
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("review", "commit", "anchor", "observe", "remember", "verify-services", "inspect-update", "resume-update"))
    parser.add_argument("target", type=Path)
    parser.add_argument("args", nargs="*")
    a = parser.parse_args()
    if a.action in ("remember", "verify-services", "inspect-update", "resume-update"):
        record, tx, lock, *flags = a.args
        if a.action == "resume-update":
            print(json.dumps(resume_interrupted(a.target,Path(record),tx,int(lock),*flags),indent=2))
        elif a.action == "remember":
            remember_services(a.target, Path(record), tx, int(lock), flags)
        elif a.action == "verify-services":
            d = locked_install(a.target, Path(record), tx, int(lock), "TREE_MUTATED")
            print(json.dumps(verify_services(d["services_before"], APP_VERSION)))
        else:
            print(json.dumps(inspect_interrupted(a.target, Path(record), tx, int(lock)), indent=2))
    elif a.action in ("review", "commit"):
        record, tx, lock = a.args
        review(a.target, Path(record), tx, int(lock), commit=a.action == "commit")
    elif a.action == "anchor":
        print(anchor(a.target))
    else:
        folder, pid, binding = a.args
        require(binding == anchor(a.target), "continuity changed")
        print(*protected(*(json.loads((Path(folder) / (k + ".json")).read_bytes())
                           for k in ("health", "ready", "status")), int(pid)))


if __name__ == "__main__":
    main()
