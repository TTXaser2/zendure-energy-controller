# SPDX-License-Identifier: AGPL-3.0-or-later
"""Private durable open protection-entry evidence, never command authority.

One existing journal owner, bounded atomic JSON, no controller-loop I/O.
Only original event fields are retained; process-local freshness is not stored.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

NAME = '.zec_protection_history.json'
MAX_ENTRIES = 128
MAX_CLOSED = 256
MAX_BYTES = 512 * 1024
ORIGINAL_FIELDS = ('device_binding_sha256', 'incident_reserve_soc', 'first_observed_epoch',
                   'initial_soc', 'initial_config_control_hash', 'initial_disposition', 'initial_reason')
ID = 'protection_history_id'
CLOSURE_FIELDS = ('recovery_kind', 'recovery_soc', 'recovery_reserve_soc',
                  'recovery_observation_count', 'recovery_receipt_span_s',
                  'resolved_epoch', 'wall_clock_order_valid')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def original(values):
    data = {field: values[field] for field in ORIGINAL_FIELDS}
    binding, reserve = data['device_binding_sha256'], data['incident_reserve_soc']
    if (not isinstance(binding, str) or re.fullmatch('[0-9a-f]{64}', binding) is None
            or type(reserve) is not int or not 0 <= reserve <= 100):
        raise ValueError('Invalid protection history binding/reserve')
    for key in ('first_observed_epoch', 'initial_soc'):
        x = data[key]
        if type(x) not in (int, float) or not math.isfinite(x):
            raise ValueError('Invalid original protection observation')
    if not 0 <= data['initial_soc'] <= 100:
        raise ValueError('Invalid original protection SOC')
    for key in ('initial_config_control_hash', 'initial_disposition', 'initial_reason'):
        if not isinstance(data[key], str) or not 0 < len(data[key]) <= 128:
            raise ValueError('Invalid original protection diagnostic')
    return data


def key_for(values):
    data = original(values)
    return 'protection_care_goal:' + data['device_binding_sha256'] + ':' + str(data['incident_reserve_soc'])


def validate_record(value):
    if not isinstance(value, dict) or set(value) != set(ORIGINAL_FIELDS) | {ID}:
        raise ValueError('Invalid protection history record')
    original(value)
    if not isinstance(value[ID], str) or re.fullmatch('[0-9a-f]{32}', value[ID]) is None:
        raise ValueError('Invalid protection history identity')


def closure(values):
    """Store only the original incident's already qualified SOC closure."""
    data = {field: values[field] for field in CLOSURE_FIELDS}
    reserve = original(values)['incident_reserve_soc']
    if (data['recovery_kind'] != 'ORIGINAL_SOC_GOAL_OBSERVED'
            or type(data['recovery_reserve_soc']) is not int or data['recovery_reserve_soc'] != reserve
            or type(data['recovery_soc']) not in (int, float) or not reserve <= data['recovery_soc'] <= 100
            or type(data['recovery_observation_count']) is not int or data['recovery_observation_count'] < 2
            or type(data['recovery_receipt_span_s']) not in (int, float)
            or not math.isfinite(data['recovery_receipt_span_s']) or data['recovery_receipt_span_s'] < 3.0
            or type(data['resolved_epoch']) not in (int, float) or not math.isfinite(data['resolved_epoch'])
            or type(data['wall_clock_order_valid']) is not bool
            or data['wall_clock_order_valid'] != (data['resolved_epoch'] >= values['first_observed_epoch'])):
        raise ValueError('Invalid protection closure evidence')
    return data



class ProtectionHistoryAnchor:
    def __init__(self, owner_lock_path):
        lock = Path(owner_lock_path)
        if not lock.is_absolute():
            raise ValueError('Owner path must be absolute')
        self.path = lock.parent / NAME
        self._records = None
        self._closed = None
        self._needs_sync = False
        self._has_loaded_file = False

    def load(self):
        self._records = None
        self._closed = None
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            if self._has_loaded_file:
                raise ValueError("Previously present protection history missing")
            self._records = {}
            self._closed = {}
            return {}
        with os.fdopen(fd, 'rb') as src:
            info = os.fstat(src.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > MAX_BYTES:
                raise ValueError('Invalid protection history file')
            raw = src.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Protection history file too large')
        record = json.loads(raw)
        if not isinstance(record, dict) or set(record) != {'schema', 'open', 'closed', 'sha256'}:
            raise ValueError('Invalid protection history envelope')
        body = {'schema': record['schema'], 'open': record['open'], 'closed': record['closed']}
        if (type(body['schema']) is not int or body['schema'] != 1 or not isinstance(body['open'], dict)
                or len(body['open']) > MAX_ENTRIES or not isinstance(body['closed'], dict)
                or len(body['closed']) > MAX_CLOSED or record['sha256'] != hashlib.sha256(canonical(body)).hexdigest()):
            raise ValueError('Invalid protection history integrity')
        for key, value in body['open'].items():
            validate_record(value)
            if key != key_for(value):
                raise ValueError('Invalid protection history key')
        ids = {value[ID] for value in body['open'].values()}
        if len(ids) != len(body['open']):
            raise ValueError('Duplicate protection identity')
        for identity, value in body['closed'].items():
            if not isinstance(value, dict) or set(value) != set(ORIGINAL_FIELDS) | {ID} | set(CLOSURE_FIELDS):
                raise ValueError('Invalid closed protection record')
            validate_record({field: value[field] for field in (*ORIGINAL_FIELDS, ID)})
            closure(value)
            if identity != value[ID] or identity in ids:
                raise ValueError('Conflicting protection identity')
        if self._needs_sync:
            self._sync_directory()
            self._needs_sync = False
        self._has_loaded_file = True
        self._records = body['open']
        self._closed = body['closed']
        return self.records()

    def records(self):
        if self._records is None:
            return self.load()
        return {key: dict(value) for key, value in self._records.items()}

    def closed_records(self):
        if self._records is None:
            self.load()
        return {key: dict(value) for key, value in self._closed.items()}

    def _save(self, records, closed=None):
        if closed is None:
            closed = self.closed_records()
        if len(records) > MAX_ENTRIES or len(closed) > MAX_CLOSED:
            raise ValueError('Protection history capacity exhausted')
        body = {'schema': 1, 'open': records, 'closed': closed}
        raw = canonical(dict(body, sha256=hashlib.sha256(canonical(body)).hexdigest())) + b'\n'
        if len(raw) > MAX_BYTES:
            raise ValueError('Protection history capacity exhausted')
        self._records = None  # failed write/rename/fsync must not acknowledge
        self._needs_sync = True
        fd, tmp = tempfile.mkstemp(prefix=NAME + '.', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'wb') as out:
                os.fchmod(out.fileno(), 0o600)
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, self.path)
            self._has_loaded_file = True
            self._sync_directory()
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
        self._needs_sync = False
        self._records = records
        self._closed = closed

    def _sync_directory(self):
        fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def ensure(self, values, *, allow_existing=False):
        """Record one original incident. Never substitute a later observation."""
        key = key_for(values)
        records = self.records()
        old = records.get(key)
        if old is not None:
            if not allow_existing and (original(old) != original(values) or values.get(ID, old[ID]) != old[ID]):
                raise ValueError('Conflicting original protection history')
            return dict(old)
        value = dict(original(values), **{ID: values.get(ID, uuid.uuid4().hex)})
        validate_record(value)
        if value[ID] in self.closed_records() or any(v[ID] == value[ID] for v in records.values()):
            raise ValueError("Duplicate or closed protection history identity")
        records[key] = value
        self._save(records)
        return dict(value)

    def retire(self, values):
        """Only called after exact original incident's qualified SQL closure."""
        key = key_for(values)
        records = self.records()
        previous = records.get(key)
        if previous is None:
            return
        if previous[ID] != values.get(ID) or original(previous) != original(values):
            raise ValueError('Conflicting protection history retirement')
        closed = self.closed_records()
        closed[previous[ID]] = dict(previous, **closure(values))
        del records[key]
        self._save(records, closed)


# Reuse only the audited atomic private-file storage primitive. This marker
# is intentionally in a separate namespace and is never read by command code.
from command_continuity import CommandContinuityAnchor


class ProtectionHistoryCoverage(CommandContinuityAnchor):
    """Owner-session coverage uncertainty, not a confirmed protection incident.

    Arm before the first completed control cycle. A clean current owner may
    remove only its own marker after the existing journal has drained. A
    prior marker (or an initially failed arm) is not cleared by a later clean
    session; absence of a particular incident is not proof of completeness.
    """
    marker_name = NAME + '.session'
    record_state = 'PROTECTION_HISTORY_SESSION'

    def __init__(self, owner_lock_path):
        super().__init__(owner_lock_path)
        self._own_clean_start = False
        self._armed = False

    def begin(self, *, known_gap=False):
        present, binding = self.load()
        if present and binding is not None:
            raise ValueError('Unexpected binding in protection coverage marker')
        self.record_open(None)
        self._own_clean_start = not present and not known_gap
        self._armed = True
        return self._own_clean_start

    def finish_clean_owner(self):
        if not self._armed or not self._own_clean_start:
            return
        present, binding = self.load()
        if not present or binding is not None:
            raise ValueError('Protection coverage marker no longer valid')
        self.path.unlink()
        try:
            self._sync_directory()
        except Exception:
            # Cleanup durability is uncertain. Retain possible-gap evidence
            # if storage allows; do not claim clean completion on failure.
            self._own_clean_start = False
            try:
                self.record_open(None)
            except Exception:
                pass
            raise
        self._armed = False
