# SPDX-License-Identifier: AGPL-3.0-or-later
"""Observation-only A5 capture adapter. No I/O or control decisions."""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import secrets
from typing import Any, Mapping

from cross_charge import primary_mqtt_context
from graph_primary_limit_history import LimitObservation
from primary_storage_modbus import get_primary_storage_template, resolve_modbus_endpoint
from primary_storage_source import primary_storage_integration_enabled, primary_storage_source_profile

# A process-local key avoids persisting enumerable raw endpoint/topic identifiers.
# Continuity is intentionally not claimed across a controller restart.
_BINDING_KEY = secrets.token_bytes(32)


def _digest(parts: Any) -> str:
    return hmac.new(_BINDING_KEY, json.dumps(parts, separators=(',', ':'), ensure_ascii=True).encode('ascii'), hashlib.sha256).hexdigest()


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def capture_primary_limit_context(state, sample_monotonic_ns: int):
    """Called under state.lock at the actual sample timestamp.

    Return only opaque context and bounded observation evidence. No raw
    device identifier, endpoint, MQTT topic, credential, or config is emitted.
    No new source read; the original successful producer receipt is required.
    """
    try:
        profile = state.primary_storage_source_profile
        if state.primary_storage_source_type == 'modbus_tcp' and profile == 'modbus_template':
            generation = state._primary_modbus_generation
            if type(generation) is not int or generation <= 0:
                return None
            template = get_primary_storage_template(state.primary_storage_template_id)
            endpoint = state.primary_storage_endpoint
            unit = state.primary_storage_unit_id
            if not endpoint or type(unit) is not int:
                return None
            identity = (profile, template.template_id, endpoint, unit)
            binding = _digest((identity, generation))
            floor = None
            definition = template.current_discharge_floor_soc
            receipt = _number(state.primary_storage_current_discharge_floor_last_update_monotonic)
            value = _number(state.primary_storage_current_discharge_floor_soc_percent)
            if (definition is not None and state.primary_storage_current_discharge_floor_supported is True
                    and state.primary_storage_current_discharge_floor_valid is True
                    and state.primary_storage_current_discharge_floor_fresh is True
                    and state.primary_storage_current_discharge_floor_last_poll_ok is True
                    and state.primary_storage_current_discharge_floor_source == f'{template.template_id}:modbus_register_{definition.address}'
                    and receipt is not None and 0 <= receipt <= sample_monotonic_ns / 1e9
                    and value is not None and 0 <= value < 100):
                floor = {'value_percent': value, 'receipt_monotonic_ns': int(receipt * 1e9)}
            return {'profile': profile, 'config_binding': _digest(identity), 'binding': binding,
                    'sample_monotonic_ns': sample_monotonic_ns, 'floor': floor}
        if state.primary_storage_source_type == 'mqtt' and profile in ('evcc_standard', 'custom'):
            context = state._primary_mqtt_context
            if not context or context[0] != profile:
                return None
            identity = ('mqtt', context)
            binding = _digest(identity)
            return {'profile': profile, 'config_binding': binding, 'binding': binding,
                    'sample_monotonic_ns': sample_monotonic_ns, 'floor': None}
    except (TypeError, ValueError, OverflowError, AttributeError, IndexError):
        return None
    return None


def qualify_primary_limit_context(config: Mapping[str, Any], row: Mapping[str, Any]):
    """Join captured live context to effective cycle config, before enqueue.

    A mismatched/absent context cannot produce a limit. An explicit display
    ceiling is independently known from effective config, never from a
    default/current request config for an older row. Capability expiry uses
    the original monotonic receipt, not the previously rounded cycle age.
    """
    interval = _number(config.get('INTERVAL_SECONDS', 3))
    gap = int(min(60_000, max(3000, (2*interval+2)*1000))) if interval is not None and 1 <= interval <= 30 else 3000
    unknown = (None, None, gap)
    captured = row.get('_primary_limit_capture')
    mono = row.get('measurement_monotonic_ns')
    if not isinstance(captured, dict) or type(mono) is not int or mono != captured.get('sample_monotonic_ns'):
        return unknown
    try:
        if not primary_storage_integration_enabled(config):
            return unknown
        profile = primary_storage_source_profile(config)
        if profile != captured.get('profile'):
            return unknown
        if profile == 'modbus_template':
            template = get_primary_storage_template(config.get('SECOND_BATTERY_MODBUS_TEMPLATE', 'sma_sunny_island'))
            host, port, unit = resolve_modbus_endpoint(config, template)
            identity = (profile, template.template_id, f'{host}:{port}', unit)
        elif profile in ('evcc_standard', 'custom'):
            context = primary_mqtt_context(dict(config))
            if context is None:
                return unknown
            identity = ('mqtt', context)
        else:
            return unknown
        if not hmac.compare_digest(_digest(identity), str(captured.get('config_binding') or '')):
            return unknown
        binding = captured.get('binding')
        low = high = None
        # Do not turn absent/invalid config into the display default 100%.
        ceiling = _number(config.get('SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT'))
        if ceiling is not None and 0 <= ceiling <= 100:
            high = LimitObservation(ceiling, 'DISPLAY_CONFIG', binding)
        floor = captured.get('floor')
        if profile == 'modbus_template' and isinstance(floor, dict):
            timeout = _number(config.get('SECOND_BATTERY_STALE_TIMEOUT_SECONDS', config.get('EVCC_STALE_TIMEOUT_SECONDS', 30)))
            receipt = floor.get('receipt_monotonic_ns')
            value = _number(floor.get('value_percent'))
            if (timeout is not None and 0 < timeout <= 86_400 and type(receipt) is int and 0 <= receipt <= mono
                    and value is not None and 0 <= value < 100):
                deadline = receipt + int(timeout * 1e9)
                if mono <= deadline:
                    low = LimitObservation(value, 'MODBUS_DISCHARGE_FLOOR', binding, receipt, deadline)
        return low, high, gap
    except (TypeError, ValueError, OverflowError, AttributeError):
        return unknown
