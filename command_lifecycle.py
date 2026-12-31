# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
#
# This file is part of Zendure Energy Controller.
# See LICENSE, NOTICE and DISCLAIMER.md for license, attribution and warranty information.

"""Small, in-memory command contract used by the live controller.

The contract deliberately contains no network, file or database operations.  It
separates the desired Zendure device state from MQTT publish attempts and from
physical effect verification.  A neutral 0 W state is an active command batch,
not the absence of a command.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict


INTENT_CHARGE = "CHARGE"
INTENT_DISCHARGE = "DISCHARGE"
INTENT_NEUTRALIZE = "NEUTRALIZE"
INTENT_IDLE = "IDLE"

COMMAND_GATE_UNPROTECTED = "UNPROTECTED"
COMMAND_GATE_WAIT_SMART_MODE = "WAIT_SMART_MODE_READBACK"
COMMAND_GATE_WAIT_FULL_STATE = "WAIT_FULL_STATE_READBACK"
COMMAND_GATE_READY = "READY"
COMMAND_GATE_SAFETY_NEUTRALIZATION = "SAFETY_NEUTRALIZATION_WAITING"



@dataclass(frozen=True)
class DesiredCommandBatch:
    sequence_id: int
    intent: str
    smart_mode: int
    ac_mode: str
    input_limit_w: int
    output_limit_w: int
    signed_target_w: int
    reason: str
    safety_relevant: bool
    created_epoch: float

    @property
    def signature(self) -> str:
        return (
            f"{self.intent}|{self.smart_mode}|{self.ac_mode}|{self.input_limit_w}|"
            f"{self.output_limit_w}|{self.signed_target_w}|{self.reason}"
        )

    def as_dict(self) -> Dict[str, object]:
        return {
            "sequence_id": int(self.sequence_id),
            "intent": str(self.intent),
            "smart_mode": int(self.smart_mode),
            "ac_mode": str(self.ac_mode),
            "input_limit_w": int(self.input_limit_w),
            "output_limit_w": int(self.output_limit_w),
            "signed_target_w": int(self.signed_target_w),
            "reason": str(self.reason),
            "safety_relevant": bool(self.safety_relevant),
            "created_epoch": float(self.created_epoch),
        }


def intent_for_signed_target(signed_target_w: int, *, explicit_neutralize: bool = False) -> str:
    value = int(signed_target_w or 0)
    if value > 0:
        return INTENT_CHARGE
    if value < 0:
        return INTENT_DISCHARGE
    return INTENT_NEUTRALIZE if explicit_neutralize else INTENT_IDLE


# Local transport disposition, not a device acknowledgement. A local rejection
# does not establish that every previously queued operation was discarded.
LOCAL_ACCEPTED = "LOCAL_ACCEPTED"
LOCAL_REJECTED = "LOCAL_REJECTED"
OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
SUPPRESSED_IDENTICAL_LOCAL = "SUPPRESSED_IDENTICAL_LOCAL"
SUPPRESSED_MIN_DELTA = "SUPPRESSED_MIN_DELTA"


@dataclass(frozen=True)
class CommandPublishReceipt:
    field: str
    value: object
    status: str
    attempted: bool
    rc: int | None
    started_monotonic_ns: int
    finished_monotonic_ns: int
    connection_generation: int
    headunit_generation: int
    dispatch_sequence_id: int | None = None

    @property
    def accepted(self) -> bool:
        return self.status == LOCAL_ACCEPTED

    @property
    def failed(self) -> bool:
        return self.status in {LOCAL_REJECTED, OUTCOME_UNKNOWN}


@dataclass(frozen=True)
class BatchDispatchRecord:
    """Immutable local operation record; no physical/readback claim."""
    desired: DesiredCommandBatch
    publish_kind: str
    event_id: int | None
    receipts: tuple[CommandPublishReceipt, ...]
    dispatch_sequence_id: int | None = None

    @property
    def accepted_fields(self) -> tuple[str, ...]:
        return tuple(r.field for r in self.receipts if r.accepted)

    @property
    def status(self) -> str:
        if any(r.status == OUTCOME_UNKNOWN for r in self.receipts):
            return "PARTIAL_UNKNOWN" if self.accepted_fields else OUTCOME_UNKNOWN
        if any(r.status == LOCAL_REJECTED for r in self.receipts):
            return "PARTIAL" if self.accepted_fields else LOCAL_REJECTED
        return LOCAL_ACCEPTED if self.accepted_fields else "SUPPRESSED"

    @property
    def active_limit_accepted(self) -> bool:
        field = {INTENT_CHARGE: "input_limit", INTENT_DISCHARGE: "output_limit"}.get(self.desired.intent)
        # A preparation write can set the same field to zero. Field identity
        # alone does not establish that the requested active target was issued.
        expected = abs(self.desired.signed_target_w)
        return bool(field and expected > 0 and any(
            r.field == field and r.accepted and type(r.value) is int
            and r.value == expected for r in self.receipts))

    @property
    def signed_issued_w(self):
        """Unambiguous locally accepted power operation, never device effect.

        Use actual typed receipt payloads only. Mode/smart-only, incomplete,
        rejected and contradictory operations cannot imply a signed target.
        """
        if self.status != LOCAL_ACCEPTED:
            return None
        power = [r for r in self.receipts if r.accepted and r.field in {"input_limit", "output_limit"}]
        if not power or any(not r.attempted or type(r.value) is not int or r.value < 0 for r in power):
            return None
        values = {r.field: r.value for r in power}
        if len(values) != len(power):
            return None
        if values == {"input_limit": 0, "output_limit": 0}:
            return 0
        active = [(field, value) for field, value in values.items() if value > 0]
        if len(active) != 1:
            return None
        field, value = active[0]
        # The owner qualifies direction/static registers before the active
        # write. Do not reconstruct a different intent from desired watts.
        expected = {INTENT_CHARGE: "input_limit", INTENT_DISCHARGE: "output_limit"}.get(self.desired.intent)
        if field != expected or not self.active_limit_accepted:
            return None
        return value if field == "input_limit" else -value

    def as_dict(self) -> Dict[str, object]:
        from dataclasses import asdict
        return {**asdict(self), "status": self.status,
                "signed_issued_w": self.signed_issued_w,
                "accepted_fields": list(self.accepted_fields),
                "active_limit_accepted": self.active_limit_accepted}


@dataclass(frozen=True)
class UnresolvedCommandWrites:
    """Bounded runtime fence for explicitly ambiguous attempted writes.

    Subsequent receipts, neutral observations and transport-generation changes
    cannot erase the uncertainty. This is not a queue, acknowledgement or a
    restart-persistent authorization. Retain the first and latest evidence.
    """
    first: CommandPublishReceipt
    latest: CommandPublishReceipt
    count: int
    # Internal device/broker binding, deliberately excluded from diagnostics.
    binding: tuple = field(repr=False)
    multiple_bindings: bool = False
    first_cause: str = "LOCAL_OUTCOME_UNKNOWN"
    latest_cause: str = "LOCAL_OUTCOME_UNKNOWN"
    mismatch_event_id: int | None = None
    first_event_id: int | None = None
    latest_event_id: int | None = None

    @classmethod
    def observe(cls, previous, receipt, binding):
        if receipt.status != OUTCOME_UNKNOWN or not receipt.attempted:
            return previous
        return cls._append(previous, receipt, binding, "LOCAL_OUTCOME_UNKNOWN")

    @classmethod
    def after_mismatch_transition(cls, previous, receipt, binding, event_id=None):
        """Preserve a locally accepted active operation whose late effect is unclear.

        Local acceptance remains LOCAL_ACCEPTED. A confirmed mismatch followed
        by a neutral/opposite intent makes completion uncertain, not the RC.
        """
        if (not receipt.accepted or not receipt.attempted
                or receipt.field not in {"input_limit", "output_limit"}
                or type(receipt.value) is not int or receipt.value <= 0):
            return previous
        return cls._append(previous, receipt, binding, "ACTIVE_MISMATCH_TRANSITION", event_id)

    @classmethod
    def after_pending_transport_loss(cls, previous, receipt, binding, event_id=None):
        """An accepted local operation lost its pending transport context.

        Preserve the original receipt, not a fictional failed publish or ACK.
        """
        if not receipt.accepted or not receipt.attempted:
            return previous
        return cls._append(previous, receipt, binding, "LOCAL_PENDING_TRANSPORT_LOSS", event_id)

    @classmethod
    def after_pending_owner_shutdown(cls, previous, receipt, binding, event_id=None):
        """The owner is ending with an unfinished locally accepted operation.

        This is an unclear handoff, not an observed disconnect or device ACK.
        """
        if not receipt.accepted or not receipt.attempted:
            return previous
        return cls._append(previous, receipt, binding, "LOCAL_PENDING_OWNER_SHUTDOWN", event_id)

    @classmethod
    def _append(cls, previous, receipt, binding, cause, event_id=None):
        if event_id is None and previous is not None:
            if receipt is previous.first:
                event_id = previous.first_event_id
            if event_id is None and receipt is previous.latest:
                event_id = previous.latest_event_id
        mismatch = previous.mismatch_event_id if previous else None
        if mismatch is None and cause == "ACTIVE_MISMATCH_TRANSITION":
            mismatch = event_id
        return cls(first=previous.first if previous else receipt, latest=receipt,
                   count=previous.count + 1 if previous else 1,
                   binding=previous.binding if previous else binding,
                   multiple_bindings=bool(previous and (previous.multiple_bindings or previous.binding != binding)),
                   first_cause=previous.first_cause if previous else cause, latest_cause=cause,
                   mismatch_event_id=mismatch,
                   first_event_id=previous.first_event_id if previous else event_id,
                   latest_event_id=event_id)

    def bind_batch_event(self, record):
        """Complete correlation after owner registers the original batch.

        Match exact receipt object AND dispatch-attempt token, not watts,
        timestamps, desired-state sequence or the currently displayed event.
        No additional incident occurrence or new authorization.
        """
        if (type(record.event_id) is not int or record.event_id <= 0
                or record.dispatch_sequence_id is None):
            return self
        def matches(receipt):
            return (receipt.dispatch_sequence_id == record.dispatch_sequence_id
                    and any(r is receipt for r in record.receipts))
        first = self.first_event_id
        latest = self.latest_event_id
        if first is None and matches(self.first):
            first = record.event_id
        if latest is None and matches(self.latest):
            latest = record.event_id
        if (first, latest) == (self.first_event_id, self.latest_event_id):
            return self
        return replace(self, first_event_id=first, latest_event_id=latest)

    def as_dict(self):
        from dataclasses import asdict
        return {"first": asdict(self.first), "latest": asdict(self.latest), "count": self.count,
                "multiple_bindings": self.multiple_bindings,
                "first_cause": self.first_cause, "latest_cause": self.latest_cause,
                "mismatch_event_id": self.mismatch_event_id,
                "first_event_id": self.first_event_id, "latest_event_id": self.latest_event_id,
                "state": "UNRESOLVED_WRITE", "runtime_only": True}
