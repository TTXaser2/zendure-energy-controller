# SPDX-License-Identifier: AGPL-3.0-or-later
"""N04/N05/N09: actual Paho QoS0 queue, isolated socket and device reports.
No queued local receipt is a device ACK, and no new active write is permitted
while the volatile register is uncertain.
"""
import pytest
from tests.test_p0_command_integrity_regression import configure, cycle
from tests.test_p0_pending_direction_preparation import real_pending, drain
from tests.test_p0_staged_preparation_dispatch import calls
from tests.test_p0_issued_http_observation import matching, report_at
from tests.test_p0_neutral_observation_span import clock
from tests.test_v18_3_wp2_integrated_command_transport import send, forbid_real_http


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('kind',['CONFLICT','STALE'])
def test_permissible_same_direction_local_queue_waits_without_reductions(sign,kind):
    with real_pending(sign*1200) as (c,s,cfg,b,r):
        configure(cfg,sign,1300)
        cfg['ZENDURE_COMMAND_STATE_FRESH_SECONDS']=30
        active='input_limit' if sign>0 else 'output_limit'
        prop='inputLimit' if sign>0 else 'outputLimit'
        cycle(c,s,cfg,101)
        before=[(active,'1300')]
        assert calls(b)==before
        with clock(101): pending,=b.pending_command_observation()[0]
        assert pending.accepted and pending.value==1300
        matching(r,sign*1200,sign*1187)
        if kind=='CONFLICT':
            report_at(c,cfg,r,103,2,started=102)
            with clock(104): send(b,active+'_state',100)
            t=105
        else:
            with clock(102): send(b,active+'_state',1200)
            r['properties'].pop(prop)
            report_at(c,cfg,r,140,2,started=139)
            t=141
        row=cycle(c,s,cfg,t)
        assert calls(b)==before  # no new write, not even 0/0
        assert not c._preparation_pending and not s.has_unresolved_write
        assert row['command_sent_w']=='' and not s.command_effect_confirmed
        assert s.protection_execution_observation.manual.reason=='DYNAMIC_ACTIVE_LIMIT_READBACK_'+kind
        with clock(t): assert b.pending_command_observation()[0]==(pending,)
        drain(b,t+1)
        # The socket drain alone provides neither readback nor physical effect.
        assert not s.command_effect_confirmed
        matching(r,sign*1300,sign*1287)
        report_at(c,cfg,r,t+35,3,started=t+34)
        cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1350
        cycle(c,s,cfg,t+36)
        assert calls(b)==before+[(active,'1350')]


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('adverse',['LOWER_TARGET','COUNTER_LIMIT','REVERSAL'])
def test_unsafe_or_transition_queue_still_requires_reductions(sign,adverse):
    with real_pending(sign*1200) as (c,s,cfg,b,r):
        configure(cfg,sign,1300)
        active='input_limit' if sign>0 else 'output_limit'
        counter='output_limit' if sign>0 else 'input_limit'
        cycle(c,s,cfg,101)
        assert calls(b)==[(active,'1300')]
        matching(r,sign*1200,sign*1187)
        report_at(c,cfg,r,103,2,started=102)
        with clock(104):
            send(b,active+'_state',100)
            if adverse=='COUNTER_LIMIT': send(b,counter+'_state',200)
        if adverse=='LOWER_TARGET':
            # Observed flow is still permissible but the queued limit is not.
            cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1250
        elif adverse=='REVERSAL': configure(cfg,-sign,1300)
        cycle(c,s,cfg,105)
        assert calls(b)==[(active,'1300'),('input_limit','0'),('output_limit','0')]
        assert c._preparation_pending and not s.command_effect_confirmed
        # No mode/active operation ahead of locally pending reductions.
        cycle(c,s,cfg,106)
        assert calls(b)==[(active,'1300'),('input_limit','0'),('output_limit','0')]


@pytest.mark.parametrize('sign',[1,-1])
def test_local_transport_loss_after_qualified_wait_is_not_new_write_authority(sign):
    with real_pending(sign*1200) as (c,s,cfg,b,r):
        configure(cfg,sign,1300)
        active='input_limit' if sign>0 else 'output_limit'
        cycle(c,s,cfg,101)
        matching(r,sign*1200,sign*1187)
        report_at(c,cfg,r,103,2,started=102)
        with clock(104): send(b,active+'_state',100)
        cycle(c,s,cfg,105)
        assert calls(b)==[(active,'1300')]
        # Real transport generation transition with undrained local command.
        with clock(106): b.on_disconnect(b.client,None)
        assert s.has_unresolved_write
        matching(r,sign*1300,sign*1287)
        report_at(c,cfg,r,108,3,started=107)
        cfg['MANUAL_FIXED_CHARGE_POWER_W' if sign>0 else 'MANUAL_FIXED_DISCHARGE_POWER_W']=1350
        cycle(c,s,cfg,109)
        assert s.has_unresolved_write and not s.command_effect_confirmed
        assert not any(field in ('input_limit','output_limit') and int(value)>0
                       for field,value in calls(b)[1:])
