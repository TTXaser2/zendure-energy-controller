# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Eduard Fuchs <info@eduardfuchs.de>
"""Bounded readback observations and selected-core qualification. Caller serializes access.

Raw evidence classification alone never authorizes commands.
Selected-core qualification supplies data truth to the existing command gate.
"""
import math
from dataclasses import dataclass

CORE = ('smartMode', 'acMode', 'inputLimit', 'outputLimit')
PROPERTIES = CORE + ('inverseMaxPower', 'chargeMaxLimit', 'gridOffMode')
SOURCES = ('MQTT', 'HTTP')


def evidence_value(key, raw, normalized):
    # The legacy normalizer is intentionally not the validity authority.
    if isinstance(raw, bool) or raw is None or normalized is None:
        return None
    if key == 'smartMode' and isinstance(raw, str) and raw.strip().upper() in ('ON', 'OFF'):
        return normalized
    if key == 'acMode' and raw in ('Input mode', 'Output mode'):
        return normalized
    try:
        number = float(raw)
    except (ValueError, TypeError, OverflowError):
        return None
    if not math.isfinite(number) or not number.is_integer() or number < 0:
        return None
    if key == 'smartMode' and number not in (0, 1):
        return None
    if key == 'acMode' and number not in (1, 2):
        return None
    return normalized if normalized != '' else None


@dataclass(frozen=True)
class Observation:
    value: object
    received_epoch: float
    received_monotonic: float
    generation: int
    retained: bool
    identity_bound: bool


class CommandReadbackEvidence:
    def __init__(self):
        self._device = None
        self._generations = {'MQTT': 0, 'HTTP': None}
        self._records = {}
        # A credible zero restriction survives missing data/reconnect within
        # the same bound device. Only newer qualified positive evidence
        # resolves it; this is in-memory observation, not an authorization.
        self._cap_zero_receipts = {}

    def bind(self, device, http_generation=None):
        device = device if isinstance(device, str) and device.strip() else None
        if device != self._device:
            self._records.clear()
            self._cap_zero_receipts.clear()
            self._device = device
        if http_generation is not None and http_generation != self._generations['HTTP']:
            self.invalidate('HTTP')
            self._generations['HTTP'] = http_generation

    def invalidate(self, source=None):
        for pair in tuple(self._records):
            if source is None or pair[1] == source:
                del self._records[pair]
        if source in (None, 'MQTT'):
            self._generations['MQTT'] += 1

    def observe(self, key, source, raw, normalized, device, epoch, monotonic, retained=False, generation=None):
        if key not in PROPERTIES or source not in SOURCES:
            return False
        if not math.isfinite(monotonic) or monotonic < 0 or not math.isfinite(epoch):
            return False
        expected_generation = self._generations[source]
        generation = expected_generation if source == 'MQTT' and generation is None else generation
        if generation is None or generation != expected_generation:
            return False
        if not self._device or device != self._device:
            return False
        old = self._records.get((key, source))
        if old is not None and retained and not old.retained:
            return False  # retain cannot replace or refresh an independent live sample
        if old is not None and monotonic <= old.received_monotonic:
            return False  # late or equal receipt cannot replace newer evidence
        admitted_value = evidence_value(key, raw, normalized)
        self._records[key, source] = Observation(
            admitted_value, epoch, monotonic,
            generation, bool(retained), True)
        if key in ('chargeMaxLimit', 'inverseMaxPower') and admitted_value == 0 and not retained:
            self._cap_zero_receipts[key] = max(monotonic, self._cap_zero_receipts.get(key, monotonic))
        return True

    def _fresh(self, source, obs, now_monotonic, max_age_s):
        age = now_monotonic - obs.received_monotonic
        return bool(obs.value is not None and obs.identity_bound and not obs.retained
                    and obs.generation == self._generations[source]
                    and 0 <= age <= max_age_s)

    def selected_age(self, key, source, value, epoch, now_monotonic):
        """Original receipt age for the exact selected candidate, not a new source choice."""
        obs = self._records.get((key, source))
        if (obs is None or obs.retained or not obs.identity_bound or obs.value is None
                or obs.generation != self._generations.get(source)
                or obs.value != value or obs.received_epoch != epoch):
            return None
        age = now_monotonic - obs.received_monotonic
        return age if math.isfinite(age) and age >= 0 else None

    def qualify_selected(self, key, source, value, epoch, now_monotonic, max_age_s):
        """Qualify the actual selected candidate without selecting a new owner.

        The legacy full-state/flash/neutralization policy is not defined here.
        Independent current contradictory observations revoke trust; a stale
        alternative is not a contradiction of a current observation.
        """
        fresh = {s: o for s in SOURCES
                 if (o := self._records.get((key, s))) is not None
                 and self._fresh(s, o, now_monotonic, max_age_s)}
        if len(fresh) == 2 and fresh['MQTT'].value != fresh['HTTP'].value:
            return 'CONFLICT'
        obs = fresh.get(source)
        if obs is None or obs.value != value or obs.received_epoch != epoch:
            return 'NOT_CURRENT_OR_UNBOUND'
        return 'CURRENT'

    def qualified_selected_receipt(self, key, source, value, epoch, now_monotonic, max_age_s):
        """Return the original immutable observation, never a refreshed cache time."""
        if self.qualify_selected(key, source, value, epoch, now_monotonic, max_age_s) != 'CURRENT':
            return None
        return self._records.get((key, source))

    def cap_disposition(self, key, source, value, epoch, now_monotonic, max_age_s):
        """Directional optional cap evidence, never a permission on its own.

        A credible zero is conservatively blocking pending model qualification.
        An absent optional cap is not zero. Retain the former conservative
        positive clamp even if its evidence ages; do not call it current.
        """
        if key not in ('chargeMaxLimit', 'inverseMaxPower'):
            raise ValueError('not a directional cap')
        fresh = {s: o for s in SOURCES
                 if (o := self._records.get((key, s))) is not None
                 and self._fresh(s, o, now_monotonic, max_age_s)}
        if len(fresh) == 2 and fresh['MQTT'].value != fresh['HTTP'].value:
            return {'state': 'CAP_CONFLICT', 'bound_w': 0, 'blocking': True}
        if any(o.value == 0 for o in fresh.values()):
            return {'state': 'CAP_ZERO_UNQUALIFIED', 'bound_w': 0, 'blocking': True}
        selected = fresh.get(source)
        zero_receipt = self._cap_zero_receipts.get(key)
        if (selected is not None and type(value) is int and value > 0
                and selected.value == value and selected.received_epoch == epoch
                and (zero_receipt is None or selected.received_monotonic > zero_receipt)):
            self._cap_zero_receipts.pop(key, None)
            return {'state': 'CAP_CURRENT_POSITIVE', 'bound_w': value, 'blocking': False}
        # A stale/omitted previously observed zero is not evidence that the
        # restriction was lifted. A pre-zero positive cache cannot resolve it.
        if zero_receipt is not None or (type(value) is int and value == 0):
            return {'state': 'CAP_LAST_KNOWN_ZERO_UNRESOLVED', 'bound_w': 0, 'blocking': True}
        # Unknown optional cap: no new authority from a stale property. A
        # positive observed bound can only restrict the pre-existing fallback.
        bounds = [o.value for o in fresh.values() if type(o.value) is int and o.value > 0]
        if type(value) is int and value > 0:
            bounds.append(value)
        return {'state': 'CAP_UNKNOWN_CONSERVATIVE_BOUND' if bounds else 'CAP_UNKNOWN_OPTIONAL',
                'bound_w': min(bounds) if bounds else None, 'blocking': False}

    def snapshot(self, now_monotonic, max_age_s):
        properties = {}
        available = []
        conflicts = []
        for key in PROPERTIES:
            samples = {}
            fresh = {}
            for source in SOURCES:
                obs = self._records.get((key, source))
                if obs is None:
                    continue
                age = now_monotonic - obs.received_monotonic
                valid = obs.value is not None
                usable = self._fresh(source, obs, now_monotonic, max_age_s)
                samples[source] = {
                    'value': obs.value, 'received_epoch': obs.received_epoch,
                    'age_s': round(age, 3), 'generation': obs.generation,
                    'identity_bound': obs.identity_bound, 'retained': obs.retained,
                    'valid': valid, 'fresh_observation': usable,
                }
                if usable:
                    fresh[source] = obs.value
            conflict = len(fresh) == 2 and fresh['MQTT'] != fresh['HTTP']
            if conflict:
                conflicts.append(key)
            if key in CORE:
                available.append(set(fresh))
            properties[key] = {'sources': samples, 'conflict': conflict}
        common = set.intersection(*available)
        if any(k in CORE for k in conflicts):
            quality = 'CONFLICT'
        elif not all(available):
            quality = 'INCOMPLETE'
        elif common == set(SOURCES):
            quality = 'BOTH_COMPLETE_AGREE'
        elif common:
            quality = next(iter(common)) + '_COMPLETE'
        else:
            quality = 'MIXED'
        return {'quality': quality, 'properties': properties, 'conflicts': conflicts,
                'max_age_s': max_age_s, 'diagnostic_only': True}
