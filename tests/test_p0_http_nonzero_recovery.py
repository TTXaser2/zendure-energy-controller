# SPDX-License-Identifier: AGPL-3.0-or-later
"""Approved CP483 fixed-mode nonzero retry; independent simulated device.
Actual controller, bridge, dispatch receipts and HTTP qualification; no device I/O.
"""
import time
import pytest
from tests.test_p0_foreign_limit_ordering import foreign_limit_fixture
from tests.test_p0_command_integrity_regression import cycle
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_staged_preparation_dispatch import calls
from tests.test_v18_3_wp2_integrated_command_transport import forbid_real_http


RETRY = 'RESYNC_AFTER_HTTP_NONZERO_READBACK'


def start(sign, owner_setup=None):
    return foreign_limit_fixture(sign, 'HTTP_MQTT', 600, target=1300,
        config_updates={'COMMAND_EFFECT_TIMEOUT_SECONDS': 10,
                        'COMMAND_EFFECT_FORCE_RESEND_SECONDS': 15,
                        'COMMAND_RESYNC_COOLDOWN_SECONDS': 15}, owner_setup=owner_setup)


def observe(fixture, sign, t, seq, *, register=None, actual=None, started=None):
    c, s, cfg, b, r, plant, active, counter = fixture
    magnitude = plant[active] if register is None else register
    matching(r, sign*magnitude, sign*(magnitude-13) if actual is None else actual)
    report_at(c, cfg, r, t-.1, seq, started=t-.5 if started is None else started)


def qualify(fixture, sign):
    c, s, cfg, b, r, plant, active, counter = fixture
    cycle(c, s, cfg, 107)
    for i, t in enumerate(range(112, 177, 5), 4):
        observe(fixture, sign, t, i)
        row = cycle(c, s, cfg, t)
        assert calls(b) == [(active, '1300')]
        if c._queued_active_resync is not None:
            assert c._queued_active_resync[1] == RETRY
            return t, i
    pytest.fail('nonzero recovery was never qualified')


@pytest.mark.parametrize('sign', [1, -1])
def test_qualified_nonzero_recovers_only_current_volatile_limit(sign):
    f = start(sign)
    c, s, cfg, b, r, plant, active, counter = f
    t, i = qualify(f, sign)
    observe(f, sign, t+5, i+1)
    row = cycle(c, s, cfg, t+5)
    assert calls(b) == [(active, '1300'), (active, '1300')]
    assert plant[active] == 1300 and plant[counter] == 0
    assert s.command_resync_count == 1 and not s.command_effect_confirmed
    assert row['command_sent_w'] == sign*1300 and row['command_effective_w'] == ''
    assert s.command_last_accepted_dispatch.publish_kind == 'resync'
    observe(f, sign, t+10, i+2)
    cycle(c, s, cfg, t+10)
    assert s.command_effect_confirmed and not s.command_not_effective_active
    assert calls(b) == [(active, '1300'), (active, '1300')]


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('register,actual', [(1300, 587), (1500, 1487), (600, -587), (600, 1100), (1200, 1187)])
def test_no_nonzero_retry_from_unqualified_physical_or_register_relation(sign,register,actual):
    f = start(sign)
    c, s, cfg, b, r, plant, active, counter = f
    cycle(c, s, cfg, 107)
    for i, t in enumerate(range(112, 182, 5), 4):
        observe(f, sign, t, i, register=register, actual=sign*actual)
        cycle(c, s, cfg, t)
        assert c._queued_active_resync is None or c._queued_active_resync[1] != RETRY
    assert sum(k==active and int(v)>0 for k,v in calls(b)) == 1


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('change', ['MATCHED','LATE_MATCHED','LATE_SOC_LIMIT','EXPIRED'])
def test_nonzero_retry_revoked_at_final_publish_preflight(sign, change):
    f = start(sign)
    c, s, cfg, b, r, plant, active, counter = f
    t, i = qualify(f, sign)
    if change == 'MATCHED':
        plant[active] = 1300
    next_t = t+5 if change != 'EXPIRED' else t+30
    if change != 'EXPIRED':
        observe(f, sign, next_t, i+1)
    if change.startswith('LATE_'):
        def marker(_):
            later = next_t+.1
            time.monotonic.return_value = later
            time.monotonic_ns.return_value = int(later*1e9)
            time.time.return_value = 1000+later
            if change == 'LATE_MATCHED':
                plant[active] = 1300
            else:
                r['properties']['electricLevel'] = 100 if sign > 0 else 0
            observe(f, sign, later, i+2)
            return True
        b.command_write_preflight = marker
    cycle(c, s, cfg, next_t)
    assert sum(k==active and int(v)>0 for k,v in calls(b)) == 1
    assert s.command_resync_count == 0


@pytest.mark.parametrize('sign', [1, -1])
@pytest.mark.parametrize('mixed', [False, True])
def test_shared_persistent_budget_three_actual_attempts_then_escalation(tmp_path, sign, mixed):
    from types import SimpleNamespace
    from tests.test_p0_http_zero_budget_persistence import own
    from tests.test_p0_staged_preparation_dispatch import live
    f = start(sign, owner_setup=lambda c,s,cfg: own(c,s,cfg,tmp_path))
    c, s, cfg, b, r, plant, active, counter = f
    direction = 'CHARGE' if sign > 0 else 'DISCHARGE'
    anchor = c._http_zero_budget_anchor
    t, i = qualify(f, sign)
    assert anchor.load()[direction]['count'] == 0
    original = s.command_last_accepted_dispatch
    sent = []
    def accept_without_effect(topic, payload, **kw):
        if topic == b.topics()[active] and int(payload)>0:
            # Observe the actual durable budget BEFORE each real attempted
            # payload at the synthetic transport boundary.
            count = anchor.load()[direction]['count']
            assert count == len(sent)+1 and count <= 1
            sent.append(count)
        return SimpleNamespace(rc=0)
    b.client.publish.side_effect = accept_without_effect
    for n in range(1, 25):
        now = t+5*n
        # First attempt is nonzero; the middle episode is zero. After both
        # kinds have consumed the same budget return to nonzero evidence.
        if mixed and len(sent)==1:
            matching(r, 0, 0)
            r['properties']['acMode'] = 'Input mode' if sign>0 else 'Output mode'
            report_at(c,cfg,r,now-.1,i+n,started=now-.5)
        else:
            observe(f,sign,now,i+n)
        cycle(c,s,cfg,now)
        assert len(sent)<=1 and anchor.load()[direction]['count']==len(sent)
        assert all(k==active and int(v)>0 for k,v in calls(b))
    assert sent == [1]
    assert s.command_resync_count == 1 and not s.command_effect_confirmed
    assert s.command_not_effective_active and s.command_last_accepted_dispatch is not original
    assert s.command_resync_suppressed_reason == 'COMMAND_RECOVERY_WAIT_CHANGE'
    assert 'Anlage vor Ort prüfen' in s.command_not_effective_reason
    assert s.protection_execution_observation.manual.reason == 'COMMAND_RECOVERY_WAIT_CHANGE'
    previous = anchor.load()
    c.close()
    c2,s2,cfg2,b2,r2=live(sign*600,sign*587)
    cfg2.update({k:v for k,v in cfg.items() if k!='OPERATIONAL_EVENTS_DB_PATH'})
    restored=own(c2,s2,cfg2,tmp_path,'new.sqlite3',stamp=1000)
    assert restored.load()==previous
    assert c2._http_zero_recovery_attempts[direction]==(1,1000.)
    assert c2._queued_active_resync is None and s2.command_last_accepted_dispatch is None
    c2.close()


@pytest.mark.parametrize('sign', [1,-1])
def test_current_positive_post_retry_effect_durably_clears_same_binding(tmp_path,sign):
    from tests.test_p0_http_zero_budget_persistence import own
    f=start(sign,owner_setup=lambda c,s,cfg:own(c,s,cfg,tmp_path))
    c,s,cfg,b,r,plant,active,counter=f
    direction='CHARGE' if sign>0 else 'DISCHARGE'
    anchor=c._http_zero_budget_anchor
    t,i=qualify(f,sign)
    observe(f,sign,t+5,i+1)
    cycle(c,s,cfg,t+5)
    assert anchor.load()[direction]['count']==1
    assert plant[active]==1300 and not s.command_effect_confirmed
    # Matching report started before the actual retry is not reset proof.
    observe(f,sign,t+6,i+2,started=t+4)
    cycle(c,s,cfg,t+6)
    assert anchor.load()[direction]['count']==1
    observe(f,sign,t+10,i+3)
    cycle(c,s,cfg,t+10)
    assert s.command_effect_confirmed and direction not in anchor.load()
    c.close()


@pytest.mark.parametrize('sign', [1,-1])
@pytest.mark.parametrize('already_recovered', [False, True])
def test_changed_evidence_during_durable_reservation_spends_slot_without_publish(tmp_path,sign,already_recovered):
    from unittest.mock import patch
    from tests.test_p0_http_zero_budget_persistence import own
    f=start(sign,owner_setup=lambda c,s,cfg:own(c,s,cfg,tmp_path))
    c,s,cfg,b,r,plant,active,counter=f
    direction='CHARGE' if sign>0 else 'DISCHARGE'
    anchor=c._http_zero_budget_anchor
    t,i=qualify(f,sign)
    observe(f,sign,t+5,i+1)
    save=anchor.save
    persisted=[]
    def changing_save(entries):
        save(entries)
        persisted.append(anchor.load())
        if entries.get(direction,{}).get('count')==1:
            later=t+5.1
            time.monotonic.return_value=later
            time.monotonic_ns.return_value=int(later*1e9)
            time.time.return_value=1000+later
            if already_recovered:
                plant[active]=1300
            observe(f,sign,later,i+2)
    with patch.object(anchor,'save',side_effect=changing_save):
        cycle(c,s,cfg,t+5)
    assert calls(b)==[(active,'1300')] and s.command_resync_count==0
    assert persisted[0][direction]['count']==1
    if already_recovered:
        # The final veto did not refund the slot. The subsequent monitor
        # qualified a new positive report of the still-current old event.
        assert persisted[-1]=={} and anchor.load()=={}
        assert s.command_effect_confirmed
        assert s.command_last_accepted_dispatch.desired.signed_target_w==sign*1300
    else:
        assert anchor.load()[direction]['count']==1
        assert not s.command_effect_confirmed
        # A veto alone does not refund a durable reservation.
        plant[active]=1300
        observe(f,sign,t+10,i+3)
        cycle(c,s,cfg,t+10)
        assert s.command_effect_confirmed and direction not in anchor.load()
    c.close()


@pytest.mark.parametrize('sign', [1,-1])
@pytest.mark.parametrize('change', ['STOP','SOC_LIMIT','CONFIG','SESSION','WRONG_STATIC'])
def test_nonzero_request_does_not_transfer_to_changed_authority(sign,change):
    from tests.test_p0_neutral_observation_span import clock
    f=start(sign)
    c,s,cfg,b,r,plant,active,counter=f
    t,i=qualify(f,sign)
    if change=='STOP':
        cfg['MANUAL_MODE']='STOP_HOLD'
    elif change=='SOC_LIMIT':
        r['properties']['electricLevel']=100 if sign>0 else 0
    elif change=='CONFIG':
        cfg['MIN_COMMAND_CHANGE_W']+=1
    elif change=='SESSION':
        with clock(t+4):
            b.on_disconnect(b.client,None,None,0)
        cfg['MQTT_DISCONNECTED_SAFE_STATE']=True
    if change=='WRONG_STATIC':
        matching(r,sign*600,sign*587)
        r['properties']['outputLimit' if sign>0 else 'inputLimit']=200
        report_at(c,cfg,r,t+4.9,i+1,started=t+4.5)
    else:
        observe(f,sign,t+5,i+1)
    cycle(c,s,cfg,t+5)
    assert s.command_resync_count==0
    assert sum(k==active and int(v)>0 for k,v in calls(b))==1
    assert c._active_resync_in_cycle is None
    if change in {'STOP','SOC_LIMIT'}:
        assert ('input_limit','0') in calls(b) and ('output_limit','0') in calls(b)


@pytest.mark.parametrize('sign',[1,-1])
def test_duplicate_report_and_clock_time_cannot_qualify_nonzero_retry(sign):
    f=start(sign)
    c,s,cfg,b,r,plant,active,counter=f
    cycle(c,s,cfg,107)
    # Expire the original isolated conflict and receive exactly one valid
    # current HTTP observation, then repeatedly change wall time/cycle only.
    observe(f,sign,142,10)
    cycle(c,s,cfg,142)
    assert c._http_zero_mismatch_window is not None
    first=c._http_zero_mismatch_window[1:3]
    for t in (143,147,151,154):
        cycle(c,s,cfg,t)
        assert c._queued_active_resync is None
        assert c._http_zero_mismatch_window is None or c._http_zero_mismatch_window[1:3]==first
    # A new report after a freshness gap starts a new evidence episode.
    observe(f,sign,170,11)
    cycle(c,s,cfg,170)
    assert c._queued_active_resync is None
    assert sum(k==active and int(v)>0 for k,v in calls(b))==1
