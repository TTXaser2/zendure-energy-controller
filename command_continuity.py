# SPDX-License-Identifier: AGPL-3.0-or-later
"""Owner-local durable *negative* command evidence, independent of measurement storage.

This marker records a known open write incident, not an intent, receipt, timer,
positive authority or proof of device effect. Only an exact, currently owned incident may retire this marker.
Only the productive owner writes it, on an incident transition or legacy adoption.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile


ANCHOR_NAME = ".zec_command_continuity.json"
_MAX_BYTES = 4096


def _valid_binding(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _body(binding, state):
    return {"schema": 1, "state": state, "binding_sha256": binding}


def _digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class CommandContinuityAnchor:
    record_state = "OPEN_HISTORY"
    marker_name = ANCHOR_NAME

    def __init__(self, owner_lock_path):
        lock = Path(owner_lock_path)
        if not lock.is_absolute():
            raise ValueError("Owner path must be absolute")
        self.path = lock.parent / self.marker_name
        self._durable = False

    def load(self):
        """Return (known open history, optional consistent binding digest).

        Missing is not evidence that an incident never existed. Callers must
        also inspect the legacy/current journal. A malformed record is not empty.
        """
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return False, None
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > _MAX_BYTES:
                raise ValueError("Invalid continuity marker file")
            raw = handle.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("Invalid continuity marker size")
        record = json.loads(raw)
        if not isinstance(record, dict) or set(record) != {"schema", "state", "binding_sha256", "sha256"}:
            raise ValueError("Invalid continuity marker schema")
        binding = record["binding_sha256"]
        body = _body(binding, self.record_state)
        if (type(record["schema"]) is not int or record["schema"] != 1
                or record["state"] != body["state"] or (binding is not None and not _valid_binding(binding))
                or record["sha256"] != _digest(body)):
            raise ValueError("Invalid continuity marker content")
        return True, binding

    def record_open(self, binding):
        """Merge only negative evidence; conflicting binding stays unknown.

        Same marker -> no replacement, fsync or cyclic write. A damaged marker
        is never overwritten by a newer apparently healthy observation.
        """
        if binding is not None and not _valid_binding(binding):
            raise ValueError("Invalid continuity binding")
        existed, previous = self.load()
        if existed and previous != binding:
            binding = None
        if existed and previous == binding:
            # In particular retry a directory-sync failure after rename.
            if not self._durable:
                self._sync_directory()
            return binding
        body = _body(binding, self.record_state)
        raw = (json.dumps(dict(body, sha256=_digest(body)), sort_keys=True) + "\n").encode()
        # Same-directory temporary file, private mode, atomic replacement and
        # directory sync. No fallback to a different directory on error.
        fd, tmp = tempfile.mkstemp(prefix=self.marker_name + ".", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            self._durable = False
            os.replace(tmp, self.path)
            self._sync_directory()
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
        return binding

    def _sync_directory(self):
        dirfd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
            self._durable = True
        finally:
            os.close(dirfd)


    def retire(self, binding):
        if self.load() != (True, binding):
            raise ValueError("Marker binding changed")
        self.path.unlink()
        self._sync_directory()


class CommandSessionMarker(CommandContinuityAnchor):
    """One durable pre-attempt marker per owner session, not a command journal.

    If the previous owner left this marker, do not automatically remove it.
    A clean shutdown may remove only this owner's marker after local pending
    writes were reconciled and every recognized incident was persisted.
    """
    record_state = "SESSION_MAY_HAVE_WRITES"
    marker_name = ANCHOR_NAME + ".session"

    def __init__(self, owner_lock_path):
        super().__init__(owner_lock_path)
        self._own_clean_start = False
        self._armed = False
        self._armed_binding = None

    def observe_startup(self):
        present, binding = self.load()
        self._own_clean_start = not present
        return present, binding

    def arm(self, binding):
        if self._armed and (self._armed_binding is None or self._armed_binding == binding):
            return
        self._armed_binding = self.record_open(binding)
        self._armed = True

    def finish_clean_owner(self):
        if self._own_clean_start and self._armed:
            self.path.unlink()
            self._sync_directory()
            self._armed = False


class SmartActivationMarker(CommandContinuityAnchor):
    """Only a stable new operating state or the explicit local reset retires this marker."""
    marker_name = ANCHOR_NAME + ".smart_activation"
    record_state = "SMART_ACTIVATION_MAY_HAVE_RUN"

class HttpZeroRecoveryBudget(CommandContinuityAnchor):
    """Private negative history, never a recovered dispatch permit.

    Counts are reserved before a real recovery publish. A crash or context
    change after reservation cannot make the slot available again. No process
    monotonic timestamps are persisted. Only qualified current positive effect
    for the same binding may remove a direction (owner policy, not this codec).
    """
    marker_name = ANCHOR_NAME + ".recovery_budget"

    @classmethod
    def _validate(cls, entries):
        if not isinstance(entries, dict) or not set(entries) <= {"CHARGE", "DISCHARGE"}:
            raise ValueError("Invalid recovery budget directions")
        for entry in entries.values():
            if (not isinstance(entry, dict) or set(entry) != {"count", "binding_sha256"}
                    or type(entry["count"]) is not int or entry["count"] < 0
                    or (entry["binding_sha256"] is not None and not _valid_binding(entry["binding_sha256"]))):
                raise ValueError("Invalid recovery budget entry")

    def load(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return {}
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > _MAX_BYTES:
                raise ValueError("Invalid recovery budget file")
            raw = handle.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("Invalid recovery budget size")
        record = json.loads(raw)
        if (not isinstance(record, dict) or set(record) != {"schema", "directions", "sha256"}
                or type(record["schema"]) is not int or record["schema"] != 1):
            raise ValueError("Invalid recovery budget schema")
        entries = record["directions"]
        self._validate(entries)
        if record["sha256"] != _digest({"schema": 1, "directions": entries}):
            raise ValueError("Invalid recovery budget checksum")
        return entries

    def save(self, entries):
        self._validate(entries)
        previous = self.load()  # never overwrite unreadable evidence
        if previous == entries and (entries or not self.path.exists()):
            if not self._durable:
                self._sync_directory()
            return
        self._durable = False
        if not entries:
            self.path.unlink()
            self._sync_directory()
            return
        body = {"schema": 1, "directions": entries}
        raw = (json.dumps(dict(body, sha256=_digest(body)), sort_keys=True) + "\n").encode()
        fd, tmp = tempfile.mkstemp(prefix=self.marker_name + ".", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
            self._sync_directory()
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass


def archive_command_markers(owner_lock_path, reset_id):
    """Owner-only. Preserve even malformed marker bytes under an internal unique name."""
    import uuid
    if str(uuid.UUID(reset_id)) != reset_id:
        raise ValueError("Invalid archive ID")
    anchor = CommandContinuityAnchor(owner_lock_path)
    for marker in (anchor, CommandSessionMarker(owner_lock_path), SmartActivationMarker(owner_lock_path), HttpZeroRecoveryBudget(owner_lock_path)):
        try:
            info = marker.path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise ValueError("Unexpected marker type or owner")
        target = marker.path.with_name(marker.path.name + ".archived-" + reset_id)
        marker.path.rename(target)
    anchor._sync_directory()
