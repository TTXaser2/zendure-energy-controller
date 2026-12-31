# SPDX-License-Identifier: AGPL-3.0-or-later
"""Select one writer offline. This tool sends no POST or MQTT commands."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import tempfile
from tools import recover_command as rc
from tools.program_slots import command_history
from evcc_interlock import private_file
from zen_http_command import SELECTOR, binding, check, selected


def offline_guard(root, db, cfg, home):
    check(cfg.get("MANUAL_MODE") == "STOP_HOLD", "STOP/HOLD erforderlich")
    check(private_file(home / ".zec-evcc-binding") in (None, "OFF"),
          "EVCC benötigt HTTP. Die bestehende Kopplung bleibt erhalten.")
    check(command_history(root, db) in ("CLEAR", "ARCHIVED_RESET"),
          "Offener oder nicht prüfbarer Steuerauftrag")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel", choices=("http","mqtt","status"))
    mode = parser.parse_args().channel
    root = rc.ROOT
    check(Path.cwd() == root and os.getuid() != 0, "als pi im Installationsordner starten")
    home = Path.home()
    with contextlib.ExitStack() as stack:
        parent = rc.dc._open_real_directory(root.parent)
        stack.callback(os.close,parent)
        fcntl.flock(parent,fcntl.LOCK_EX | fcntl.LOCK_NB)
        program = rc.dc.active_program_root(root)
        check(program == Path(__file__).resolve().parents[1], "Falscher Programmstand")
        file = root/"config.json"
        rc.regular(file)
        raw = file.read_bytes()
        cfg = json.loads(raw)
        current = "http" if selected(cfg,home) else "mqtt"
        print("Gewählter Schreibkanal beim Start",current.upper())
        if mode in ("status",current):
            return
        rc.inactive()
        fd = rc.dc._lock_recovery_owner(root,require_no_command_history=False)
        stack.callback(os.close,fd)
        lock = root/rc.LOCK
        journal = rc.OperationalEventJournal(lambda:cfg,None)
        rc.regular(Path(journal.path()))
        def verify():
            rc.inactive()
            check(rc.dc.active_program_root(root) == program, "Programmstand geändert")
            offline_guard(root, Path(journal.path()), cfg, home)
            check(("http" if selected(cfg, home) else "mqtt") == current
                  and file.read_bytes()==raw and os.path.samestat(os.fstat(fd),rc.regular(lock))
                  and rc.CommandSessionMarker(lock).load()==(False,None)
                  and rc.CommandContinuityAnchor(lock).load()==(False,None)
                  and journal.load_unresolved_command_history()==(None,None), "offener Auftrag oder Bindungswechsel")
        verify()
        ident = binding(cfg)
        print("Gerät", ident["sn"], ident["ip"], "Ziel",mode.upper())
        check(input("Nur bei exklusiver Steuerung und geklärten Altbefehlen WECHSEL eingeben > ")=="WECHSEL","abgebrochen")
        rc.neutral(cfg)
        verify()
        dst=home/SELECTOR
        if mode=="http":
            with tempfile.TemporaryDirectory(dir=home) as tmp:
                src=Path(tmp)/"selector"
                rc.save(src,json.dumps(ident).encode())
                os.replace(src,dst)
        else:
            dst.unlink()
        rc.dc._sync_recovery_directories(home)
        check(bool(selected(cfg,home)) == (mode=="http"), "Kanalprüfung")
        print("Kanal gespeichert. Dienst bleibt gestoppt.")


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit("Keine Startfreigabe. "+str(exc)) from None
