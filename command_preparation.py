# SPDX-License-Identifier: AGPL-3.0-or-later
"""D05 next-step model for a single command owner; no transport or authority.

Only already qualified current register/physical evidence may be supplied. A
step is a candidate for the central owner's current authorization check, not
an instruction to send. This module does not resolve an outstanding write.
"""
from dataclasses import dataclass
import math
from typing import Optional

from command_lifecycle import DesiredCommandBatch, INTENT_CHARGE, INTENT_DISCHARGE


@dataclass(frozen=True)
class NeutralPreparationEvidence:
    """One coherent current neutral core + AC observation, not an ACK."""
    ac_mode: str
    receipt_times: tuple[float, ...]
    core_http: bool
    power_http: bool
    receipt_context: tuple = ()

    def after(self, barrier: Optional[float], *, now: float,
              http_started: Optional[float], http_finished: Optional[float]) -> bool:
        if len(self.receipt_times) != 6 or not math.isfinite(now):
            return False
        if any(not math.isfinite(t) or t < 0 or t > now for t in self.receipt_times):
            return False
        if barrier is not None and (not math.isfinite(barrier) or min(self.receipt_times) <= barrier):
            return False
        if self.core_http or self.power_http:
            if (http_started is None or http_finished is None
                    or not math.isfinite(http_started) or not math.isfinite(http_finished)
                    or not 0 <= http_started <= http_finished <= now
                    or (barrier is not None and http_started <= barrier)):
                return False
            stamps = (self.receipt_times[:4] if self.core_http else ()) + (self.receipt_times[4:] if self.power_http else ())
            if any(stamp != http_finished for stamp in stamps):
                return False
        return self.ac_mode in {"Input mode", "Output mode"}


@dataclass(frozen=True)
class PreparationDecision:
    step: str
    reason: str
    active_candidate: bool = False


def next_preparation_step(batch: DesiredCommandBatch, *, unresolved: bool,
                          flash_protected: bool, static_matches: bool,
                          neutral_required: bool, neutral: Optional[NeutralPreparationEvidence],
                          barrier: Optional[float], now: float,
                          http_started: Optional[float] = None,
                          http_finished: Optional[float] = None) -> PreparationDecision:
    """Choose at most one class of next operation; never build a write batch.

    ``static_matches`` and ``flash_protected`` must come from qualified current
    readback. A normal same-direction update need not wait for neutral power.
    For a direction change or unknown static state, the neutral evidence must
    be later than the last relevant operation, including the GET's start.
    The owner must re-evaluate the *current* batch after each step; this model
    stores no previous desired target or permission.
    """
    if batch.intent not in {INTENT_CHARGE, INTENT_DISCHARGE}:
        return PreparationDecision("NO_ACTIVE_STEP", "NOT_ACTIVE_INTENT")
    if unresolved:
        return PreparationDecision("BLOCKED", "UNRESOLVED_WRITE")
    if not flash_protected:
        return PreparationDecision("WAIT_SMART_MODE", "SMART_MODE_NOT_CONFIRMED")
    if static_matches and not neutral_required:
        return PreparationDecision("ACTIVE_CANDIDATE", "CURRENT_STATIC_MATCH", True)
    if neutral is None or not neutral.after(barrier, now=now, http_started=http_started, http_finished=http_finished):
        return PreparationDecision("NEUTRALIZE_OR_OBSERVE", "CURRENT_POST_OPERATION_NEUTRAL_REQUIRED")
    if neutral.ac_mode != batch.ac_mode:
        return PreparationDecision("SET_AC_MODE_ONLY", "NEUTRAL_CONFIRMED_MODE_CHANGE_REQUIRED")
    if not static_matches:
        return PreparationDecision("OBSERVE_STATIC", "CURRENT_STATIC_MATCH_REQUIRED")
    return PreparationDecision("ACTIVE_CANDIDATE", "CURRENT_NEUTRAL_AND_STATIC_MATCH", True)
