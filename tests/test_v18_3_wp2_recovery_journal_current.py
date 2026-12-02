# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06: asynchronous journal must not resolve with expired or unknown evidence."""
import json
from unittest.mock import patch
import pytest
from operational_events import OperationalEventJournal
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot
from tests.test_v18_3_wp2_mqtt_recovery_journal import observe, rows


def read(s,j,c,t,**overrides):
    # Deliberately no controller update: this is the asynchronous observer.
    with patch('time.monotonic',return_value=t),patch('time.time',return_value=1000+t):
        d=s.snapshot();d.update(overrides);j._observe(c,d)
    return d


def test_expired_between_controller_ticks_does_not_resolve(tmp_path):
    s=ready();j=OperationalEventJournal(lambda:{'OPERATIONAL_EVENTS_DB_PATH':str(tmp_path/'events.db')},s)
    c=j._connect()
    try:
        observe(s,j,c,0);observe(s,j,c,6)
        assert rows(c,'zendure_telemetry')[0][0]=='open'
        full(s,10);observe(s,j,c,10)
        d=read(s,j,c,101)
        assert d['zendure_mqtt_overall_status']=='ZENDURE_MQTT_OK'
        assert d['zendure_mqtt_recovery']['phase']=='NOT_CURRENT'
        assert rows(c,'zendure_telemetry')[0][0]=='open'
        full(s,102);observe(s,j,c,102);observe(s,j,c,108)
        assert rows(c,'zendure_telemetry')[0][0]=='resolved'
    finally:c.close()


@pytest.mark.parametrize('override',[{'zendure_mqtt_overall_status':'UNKNOWN'}, {'zendure_mqtt_recovery':None}, {'zendure_mqtt_live_confirmed':False}])
def test_unknown_or_inconsistent_evidence_interrupts_resolution(tmp_path,override):
    s=ready();j=OperationalEventJournal(lambda:{'OPERATIONAL_EVENTS_DB_PATH':str(tmp_path/'events.db')},s);c=j._connect()
    try:
        observe(s,j,c,0);observe(s,j,c,6);full(s,10);observe(s,j,c,10)
        read(s,j,c,16,**override)
        assert rows(c,'zendure_telemetry')[0][0]=='open'
        observe(s,j,c,17);observe(s,j,c,22.999)
        assert rows(c,'zendure_telemetry')[0][0]=='open'
        observe(s,j,c,23);assert rows(c,'zendure_telemetry')[0][0]=='resolved'
    finally:c.close()


def test_expired_cached_ok_opens_new_incident(tmp_path):
    s=ready();j=OperationalEventJournal(lambda:{'OPERATIONAL_EVENTS_DB_PATH':str(tmp_path/'events.db')},s);c=j._connect()
    try:
        full(s,1);observe(s,j,c,1);observe(s,j,c,7)
        read(s,j,c,92);read(s,j,c,98)
        assert rows(c,'zendure_telemetry')[0][0]=='open'
        assert json.loads(rows(c,'zendure_telemetry')[0][3])['current']['phase']=='NOT_CURRENT'
    finally:c.close()


def test_contradictory_group_flags_do_not_record_stable(tmp_path):
    s=ready();j=OperationalEventJournal(lambda:{'OPERATIONAL_EVENTS_DB_PATH':str(tmp_path/'events.db')},s);c=j._connect()
    try:
        full(s,1);full(s,46);snapshot(s,91)
        read(s,j,c,91,zendure_mqtt_stale_critical_groups='headunit_power')
        assert not rows(c,'zendure_mqtt_recovery')
    finally:c.close()
