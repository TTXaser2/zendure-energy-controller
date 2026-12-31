# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline disposition for ONE mismatch. No publisher, timer release or service start."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import tempfile
import time
import uuid

from command_continuity import CommandContinuityAnchor, CommandSessionMarker
from operational_events import OperationalEventJournal
from tools import deployment_contract as dc
from tools.hotfix_update import require
from version import APP_BUILD_ID

ROOT = Path("/opt/zendure-controller")
LOCK = "zendure_controller.instance.lock"
EVENT = "command_write_unresolved"
CAUSE = "ACTIVE_MISMATCH_TRANSITION"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and path.resolve(strict=True) == path, "unerwarteter Dateityp")
    return info


def inactive():
    r = subprocess.run(["systemctl", "show", "zendure-controller.service",
                        "-p", "ActiveState", "--value"], capture_output=True, text=True,
                       timeout=6, check=True)
    require(r.stdout.strip() == "inactive", "Dienst zuerst regulär stoppen")


def inspect(conn, cfg, marker, session):
    require(session.load() == (False, None), "Sitzung nicht sauber beendet")
    binding = (cfg["DEVICE_ID"], (str(cfg["MQTT_BROKER"]), str(cfg.get("MQTT_PORT",1883))))
    bound = digest(json.dumps(binding, ensure_ascii=True).encode())
    require(all((binding[0], *binding[1])) and marker.load() == (True, bound),
            "keine offene oder abweichende Gerätebindung")
    rows = conn.execute("""SELECT id,dedupe_key,detail_json,started_at,occurrence_count
        FROM operational_events WHERE event_type=? AND status='open' LIMIT 2""", (EVENT,)).fetchall()
    require(len(rows) == 1, "genau ein offener Vorfall erforderlich")
    key, label, raw, start, count = rows[0]
    item = json.loads(raw)
    require(item["binding_sha256"] == bound and item["multiple_bindings"] is False
            and item["state"] == "UNRESOLVED_WRITE" and item["first"] == item["latest"]
            and item["first_cause"] == item["latest_cause"] == CAUSE
            and type(item["count"]) is int and item["count"] == count == 1
            and label == EVENT + ":" + str(uuid.UUID(item["incident_id"])), "abweichender Vorfall")
    first = item["first"]
    seq = first["dispatch_sequence_id"]
    mid = item["mismatch_event_id"]
    require(type(seq) is int and seq > 0 and type(mid) is int and mid > 0
            and mid == item["first_event_id"] == item["latest_event_id"]
            and first["field"] in ("input_limit","output_limit") and type(first["value"]) is int
            and 0 < first["value"] <= 2400 and first["status"] == "LOCAL_ACCEPTED"
            and first["attempted"] is True and type(first["rc"]) is int and first["rc"] == 0,
            "kein eindeutig zugeordneter Einzelauftrag")
    summary = dict(journal_id=key, event=mid, dispatch=seq, field=first["field"],
                   watts=first["value"], binding=bound, started=start,
                   fingerprint=digest(raw.encode()), incident_id=item["incident_id"])
    return summary, raw


def report(cfg):
    addr = ipaddress.IPv4Address(cfg["ZENDURE_LOCAL_IP"])
    require(addr.is_private and not addr.is_loopback and not addr.is_link_local
            and not addr.is_unspecified, "lokale Adresse")
    conn = http.client.HTTPConnection(str(addr), 80, timeout=3)
    try:
        conn.request("GET", "/properties/report")
        res = conn.getresponse()
        require(res.status == 200, "Geräte-HTTP")
        return json.loads(res.read(65536))
    finally:
        conn.close()


def neutral(cfg, read=report, pause=time.sleep):
    samples = []
    for _ in range(3):
        if samples:
            pause(3)
        row = read(cfg)
        require(row["sn"] == cfg["DEVICE_ID"] and row["product"] == "solarFlow2400AC+",
                "Geräteidentität")
        p = row["properties"]
        values = {k:p[k] for k in ("inputLimit","outputLimit","outputHomePower","gridInputPower",
                                    "packInputPower","outputPackPower","faultLevel","is_error")}
        require(all(type(v) is int and v == 0 for v in values.values()), "Leistung, Limit oder Fehler aktiv")
        require(all(type(p[k]) is int and p[k] == 1 for k in ("smartMode","dataReady","gridState"))
                and type(p["acMode"]) is int and p["acMode"] in (1,2)
                and type(p["electricLevel"]) is int and 0 <= p["electricLevel"] <= 100, "Gerätestatus")
        ts, mid = row["timestamp"], row["messageId"]
        require(type(ts) is int and abs(time.time()-ts) < 30 and type(mid) is int
                and (not samples or (ts > samples[-1]["timestamp"] and mid > samples[-1]["messageId"]
                                     and p["acMode"] == samples[-1]["mode"])), "alter/inkonsistenter Readback")
        samples.append(dict(timestamp=ts, messageId=mid, mode=p["acMode"], **values))
    return samples


def save(path, data):
    with path.open("xb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    require(path.read_bytes() == data, "Sicherung fehlerhaft")


def disposition(conn, cfg, marker, session, expected, proof, decision, recheck, observe=neutral):
    """External evidence is operator-reviewed, not inferred from neutral samples.

    On crash the independent negative marker remains until SQL is durable.
    A residual marker alone never authorizes control or a second disposition.
    """
    require(decision in ("DEVICE_COMPLETED","DEVICE_ABORTED") and 0 < len(proof) <= 8388608,
            "externer Beleg erforderlich")
    first = inspect(conn, cfg, marker, session)
    require(first[0] == expected, "Vorfall geändert")
    directory = marker.path.parent
    bundle = Path(tempfile.mkdtemp(prefix=marker.path.name+".archive-", dir=directory))
    save(bundle/"original.json", first[1].encode())
    save(bundle/"anchor.json", marker.path.read_bytes())
    save(bundle/"evidence.bin", proof)
    dc._sync_recovery_directories(bundle, directory)
    samples = observe(cfg)
    recheck()
    conn.execute("PRAGMA synchronous=FULL")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        require(first == inspect(conn, cfg, marker, session), "Vorfall bei Abschluss verändert")
        decision_log = dict(scope="OPERATOR_REVIEWED_DEVICE_DISPOSITION", incident=expected,
                            evidence_sha256=digest(proof), result=decision, samples=samples,
                            time=time.time(), uid=os.getuid(), build=APP_BUILD_ID)
        save(bundle/"decision.json", json.dumps(decision_log, sort_keys=True).encode())
        dc._sync_recovery_directories(bundle)
        # Keep all old receipts unchanged. Only the exact incident can be resolved.
        details = dict(json.loads(first[1]), administrative_disposition=decision_log)
        updated = conn.execute("""UPDATE operational_events SET status='resolved', ended_at=?,
            title=?, detail=?, detail_json=? WHERE id=? AND status='open' AND event_type=? AND detail_json=?""",
            (time.time(), "Geräteauftrag administrativ geklärt", decision,
             json.dumps(details), expected["journal_id"], EVENT, first[1]))
        require(updated.rowcount == 1, "Journalvergleich fehlgeschlagen")
    recheck()
    require(not conn.execute("SELECT 1 FROM operational_events WHERE status='open' AND event_type=?",
                             (EVENT,)).fetchone() and not session.load()[0]
            and marker.load() == (True, expected["binding"])
            and marker.path.read_bytes() == (bundle/"anchor.json").read_bytes(), "Sperre bleibt bestehen")
    os.rename(marker.path, bundle/"retired.marker")
    dc._sync_recovery_directories(bundle, directory)
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incident", help="SHA256 des konkret geprüften offenen Ereignisses")
    parser.add_argument("--evidence", type=Path, help="geprüfte, auf diesen Geräteauftrag bezogene Bestätigung")
    parser.add_argument("--decision", choices=["DEVICE_COMPLETED","DEVICE_ABORTED"])
    args = parser.parse_args()
    apply = any(vars(args).values())
    require(not apply or all(vars(args).values()), "Abschluss erfordert alle drei Angaben")
    require(Path.cwd() == ROOT and os.getuid() != 0,
            "als pi im installierten Verzeichnis starten")
    require("ZEC_INSTALLER_PREFLIGHT" not in os.environ, "unzulässige Umgebung")
    with contextlib.ExitStack() as stack:
        parent = dc._open_real_directory(ROOT.parent)
        stack.callback(os.close, parent)
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        program = dc.active_program_root(ROOT)
        require(program == Path(__file__).resolve().parents[1], "Falscher Programmstand")
        deployment = Path.home()/".zec-deployment-state.json"
        state = dc._lifecycle_load(deployment)
        require(state and state["phase"] == "COMMITTED" and state["operation"] == "INSTALL"
                and state["target_build"] == APP_BUILD_ID and state["target"] == str(ROOT)
                and state["target_identity"] == dc._lifecycle_identity(ROOT), "Deployment nicht abgeschlossen")
        require(dc.verify_source_manifest(root=program, manifest_name="V19_0_2_SOURCE_MANIFEST.sha256",
                                          installed_tree=True)["ok"], "Installation verändert")
        if apply:
            inactive()
            fd = dc._lock_recovery_owner(ROOT, require_no_command_history=False)
            stack.callback(os.close, fd)
        cfg_path = ROOT/"config.json"
        regular(cfg_path)
        raw = cfg_path.read_bytes()
        cfg = json.loads(raw)
        db = Path(OperationalEventJournal(lambda:cfg, None).path())
        require(ROOT in db.parents, "externe Journalpfade erfordern getrennte Prüfung")
        ident = regular(db)
        marker = CommandContinuityAnchor(ROOT/LOCK)
        session = CommandSessionMarker(ROOT/LOCK)
        def recheck():
            inactive()
            require(dc.active_program_root(ROOT) == program and os.path.samestat(ident, regular(db)) and raw == cfg_path.read_bytes()
                    and os.path.samestat(os.fstat(fd), regular(ROOT/LOCK))
                    and state == dc._lifecycle_load(deployment)
                    and state["target_identity"] == dc._lifecycle_identity(ROOT), "Bindung verändert")
        conn = stack.enter_context(contextlib.closing(sqlite3.connect(
            db.as_uri()+("?mode=rw" if apply else "?mode=ro"), uri=True, timeout=1)))
        summary, _ = inspect(conn, cfg, marker, session)
        print(json.dumps(summary, indent=2))
        if not apply:
            print("Nur Prüfung. Keine Freigabe.")
            return
        require(summary["fingerprint"] == args.incident, "falscher Vorfall")
        require(regular(args.evidence.absolute()).st_size <= 8388608, "Beleg zu groß")
        proof = args.evidence.read_bytes()
        require(proof.strip() and input("Gerätespezifischen Abschluss/Abbruch extern geprüft, "
                "alte Ausführung ausgeschlossen, keine weitere Steuerung aktiv? Zur Bestätigung "
                "KLAR und Journalnummer eingeben: ") == "KLAR "+str(summary["journal_id"]), "abgebrochen")
        path = disposition(conn,cfg,marker,session,summary,proof,args.decision,recheck)
        print("Abschluss archiviert:",path)
        print("Dienst bleibt gestoppt. Kein Kommando gesendet. Keine Bestätigung der Regelwirkung.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.SubprocessError) as err:
        raise SystemExit("Keine Startfreigabe. Sperren und Protokoll prüfen: " + str(err)) from None
