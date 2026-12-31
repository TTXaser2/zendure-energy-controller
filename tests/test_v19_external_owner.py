# SPDX-License-Identifier: AGPL-3.0-or-later
"""EVCC handover is not authorization to overwrite foreign registers."""
from unittest.mock import Mock

import pytest

from tests import test_v1850_evcc as _rig_fixtures
from tests.test_v1850_evcc import step, lab
from tests import test_v19_http_recovery as _plant_fixtures
from tests.test_v19_http_recovery import lost_activation
from command_continuity import SmartActivationMarker
plant = _plant_fixtures.plant
rig = _rig_fixtures.rig


@pytest.mark.parametrize('change', ['own', 'changed', 'direction', 'during_get', 'stale', 'reversed'])
def test_withdrawal_only_own_limit(rig, change):
    r = rig
    for t in (112, 115, 118, 121):
        step(r, t)
    assert r.posts == [{"outputLimit":400}]
    r.device["outputHomePower"] = 399
    if change == 'changed':
        r.device.update(outputLimit=750, outputHomePower=749)
    if change == 'direction':
        r.device.update(inputLimit=400, outputLimit=0, outputHomePower=0, acMode=1, gridInputPower=399)
    if change == 'during_get':
        r.readback.update(outputLimit=750)
    if change == 'reversed':
        r.seq = 1
    step(r, 125, 'hold', fresh=change != 'stale')
    if change == "own":
        assert r.posts[1:] == [{"outputLimit":0}]
        assert r.s.http_stop_pending and not r.s.command_effect_confirmed
    else:
        assert r.posts[1:] == []
    if change == "reversed":
        for t in (128, 131, 134):
            step(r, t, 'hold')
        assert r.posts[1:] == [{"outputLimit":0}]
    if change in ('direction','changed','during_get'):
        for t in (128, 131, 134):
            step(r, t, 'hold')
        assert not r.posts[1:]
        assert r.s.http_stop_pending


def test_smart_unknown_survives_evcc_takeover(plant):
    from evcc_interlock import Interlock, identity
    r = plant
    lost_activation(r)
    r.device['smartMode'] = 1
    r.b.evcc = Interlock(identity(r.cfg), pin="ok")
    for t in (121, 124, 127, 130):
        step(r, t, 'holddischarge', stop=True)
    assert not r.s.smart_observed_after_unknown
    assert r.s.has_unresolved_write and r.posts == [{"smartMode":1}]
    assert SmartActivationMarker(r.s.instance_owner_lock_path).load()[0]


def test_owner_restart_after_unknown_activation(plant):
    r = plant
    lost_activation(r)
    lock = r.s.instance_owner_lock_path
    r.device['smartMode'] = 1
    with lab.clock(120):
        r.s = lab.ControllerState()
        r.s.instance_owner_active = True
        r.s.instance_owner_lock_path = lock
        manager = r.c.config_manager
        r.b = lab.MqttBridge(r.s, manager.get, lab.NoopLogger())
        r.b.client.publish = Mock(side_effect=AssertionError("MQTT write"))
        r.b.http_writer = lab.LocalWriter(lab.binding(r.cfg))
        r.b.http_writer.request = r.wire
        r.c = lab.ZendureController(manager, r.s, r.b, lab.OkShelly(540), lab.NoopCsv(), r.w, lab.NoopLogger())
        r.c._initialize_unresolved_history()
    for t in (121, 124, 127, 130):
        r.cycle(t, stop=True)
    assert r.s.has_unresolved_write and SmartActivationMarker(lock).load()[0]
    assert r.posts == [{"smartMode":1}]
