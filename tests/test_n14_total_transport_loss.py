# SPDX-License-Identifier: AGPL-3.0-or-later
"""N14-09: actual controller, real Paho, simulated socket/GET/AC only.

No claim of field effect or device ACK. The independent AC oracle follows
observed payloads, not the controller's desired target.
"""
from contextlib import closing
from unittest.mock import Mock, patch

import paho.mqtt.client as mqtt
import pytest
from operational_events import OperationalEventJournal
from tests.test_p0_http_unissued_startup_neutral import startup, observe
from tests.test_p0_command_integrity_regression import cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_p0_staged_preparation_dispatch import calls
from tests.test_p0_protection_omission_history import rows
from tests.test_p0_pending_batch_identity import real_client
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


@pytest.fixture
def outage(tmp_path):
    c, s, cfg, b, r = startup()
    cfg['MQTT_DISCONNECTED_SAFE_STATE'] = True
    cfg['OPERATIONAL_EVENTS_DB_PATH'] = str(tmp_path / 'events.sqlite3')
    c.csv_logger.log = lambda *_: {}
    real_client(b)
    b.client._sock.send.side_effect = lambda payload: len(payload)
    try:
        with clock(101.3):
            b.on_connect(b.client, None, None, 0)
        with clock(101.5):
            c.update_command_effect_monitor(cfg)
        journal = OperationalEventJournal(lambda: cfg, s)
        with closing(journal._connect()) as conn, patch.object(b.client, 'publish', wraps=b.client.publish):
            def step(t):
                row = cycle(c, s, cfg, t)
                with clock(t):
                    journal._observe_protection_worker(conn)
                return row

            observe(c, s, cfg, r, 102, 3)
            observe(c, s, cfg, r, 109, 4)
            step(110)
            assert calls(b) == [('input_limit', '250')]
            original = s.command_last_accepted_dispatch
            assert original.active_limit_accepted and not s.command_effect_confirmed
            issued = int(calls(b)[-1][1])
            matching(r, issued, issued)
            report_at(c, cfg, r, 126, 8, started=125)
            step(126.1)
            assert s.command_effect_confirmed
            with clock(128):
                b.client._sock_close()
                b.on_disconnect(b.client, None)
            r['properties']['electricLevel'] = 10
            report_at(c, cfg, r, 129, 9, started=128.5)
            step(129.1)
            assert s.protection_execution_observation.critical_care.reason == 'MQTT_DISCONNECTED'
            assert s.protection_execution_observation.critical_care.attention_required
            with clock(130):
                c.zendure_api_worker._publish(worker_state='BACKOFF', latest_attempt_ok=False,
                    latest_error_code='CONNECTION_ERROR', last_attempt_monotonic=130,
                    last_attempt_wall_epoch=1130)
            for t in (130, 165, 230, 270):
                step(t)
            assert calls(b) == [('input_limit', '250')]
            assert s.command_last_accepted_dispatch is original
            rejected = s.command_last_dispatch_record
            assert rejected.status == 'LOCAL_REJECTED' and rejected.event_id is None
            assert all(not receipt.attempted for receipt in rejected.receipts)
            assert not s.has_unresolved_write
            assert s.protection_demand_observation.soc is None
            assert s.protection_execution_observation.critical_care.status == 'NOT_EVALUABLE'
            assert s.protection_execution_observation.critical_care.attention_required
            assert s.command_neutralization_active and not s.command_effect_confirmed
            incident, = rows(conn)
            assert incident[1] == 'open' and incident[4]['min_observed_soc'] == 10
            with clock(280):
                b.client._sock = Mock()
                b.client._sock.send.side_effect = lambda payload: len(payload)
                b.client._state = mqtt._ConnectionState.MQTT_CS_CONNECTED
                b.on_connect(b.client, None, None, 0)
            step(280.1)
            assert calls(b) == [('input_limit', '250')]
            assert s.protection_demand_observation.soc is None
            r['properties']['electricLevel'] = 8
            matching(r, 0, 0)
            r['properties']['acMode'] = 'Input mode'
            yield c, s, cfg, b, r, step, conn, original
    finally:
        b.client._sock_close()


def test_outage_recovery_and_reserve_completion(outage):
    c, s, cfg, b, r, step, conn, original = outage
    report_at(c, cfg, r, 282, 10, started=281)
    step(282.1)
    assert calls(b) == [('input_limit', '250'), ('input_limit', '0'), ('output_limit', '0')]
    zero = s.command_last_accepted_dispatch
    assert zero.event_id > original.event_id and zero.signed_issued_w == 0
    assert s.command_neutralization_active and not s.command_effect_confirmed
    assert s.protection_demand_observation.soc == 8
    # A GET started before the zero operation cannot confirm its effect.
    report_at(c, cfg, r, 283, 11, started=282)
    step(283.1)
    assert s.command_neutralization_active and not s.command_effect_confirmed
    assert len(calls(b)) == 3
    report_at(c, cfg, r, 285, 12, started=284)
    step(285.1)
    assert not s.command_neutralization_active and s.command_effect_confirmed
    assert len(calls(b)) == 3
    report_at(c, cfg, r, 290, 13, started=289)
    step(290.1)
    assert calls(b)[3:] == [('input_limit', '250')]
    resumed = s.command_last_accepted_dispatch
    assert resumed.event_id > zero.event_id and resumed.active_limit_accepted
    assert not s.command_effect_confirmed
    issued = int(calls(b)[-1][1])
    matching(r, issued, issued)
    report_at(c, cfg, r, 315, 14, started=314)
    step(315.1)
    assert s.command_effect_confirmed
    assert s.protection_execution_observation.critical_care.status == 'AC_FLOW_OBSERVED'
    incident, = rows(conn)
    assert incident[1] == 'open' and incident[4]['min_observed_soc'] == 8
    r['properties']['electricLevel'] = 40
    report_at(c, cfg, r, 320, 15, started=319)
    step(320.1)
    assert rows(conn)[0][1] == 'open'  # one SOC receipt is not completion
    report_at(c, cfg, r, 324, 16, started=323)
    step(324.1)
    assert calls(b)[4:] == [('input_limit', '0'), ('output_limit', '0')]
    assert c._care_grid_episode.active_level == 0
    assert rows(conn)[0][1] == 'resolved'  # SOC goal, not AC effect
    assert s.command_neutralization_active and not s.command_effect_confirmed
    matching(r, 0, 250)  # limits zero, physical flow not yet neutral
    r['properties']['acMode'] = 'Input mode'
    report_at(c, cfg, r, 328, 17, started=327)
    step(328.1)
    assert not s.command_effect_confirmed
    matching(r, 0, 0)
    r['properties']['acMode'] = 'Input mode'
    report_at(c, cfg, r, 332, 18, started=331)
    step(332.1)
    assert s.command_effect_confirmed and not s.command_neutralization_active
    assert len(calls(b)) == 6


@pytest.mark.parametrize('bad', ['preconnect_get', 'foreign', 'missing_ac', 'nonneutral_ac'])
def test_reconnect_invalid_observation_never_replays_active(outage, bad):
    c, s, cfg, b, r, step, conn, original = outage
    if bad == 'foreign':
        r['sn'] = 'OTHER'
    elif bad == 'missing_ac':
        r['properties'].pop('outputHomePower')
    elif bad == 'nonneutral_ac':
        r['properties']['gridInputPower'] = 250
    report_at(c, cfg, r, 282, 10, started=279 if bad == 'preconnect_get' else 281)
    step(282.1)
    assert all(field in {'smart_mode', 'input_limit', 'output_limit'}
               and (field == 'smart_mode' or int(value) == 0)
               for field, value in calls(b)[1:])
    assert s.command_resync_reason != 'RESYNC_AFTER_REJECTED_NEUTRALIZATION'
    assert not s.command_effect_confirmed
    assert rows(conn)[0][1] == 'open'
