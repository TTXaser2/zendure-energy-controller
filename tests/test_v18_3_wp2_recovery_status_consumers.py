# SPDX-License-Identifier: AGPL-3.0-or-later
"""F06/F07: identical diagnostic evidence semantics in status consumers."""
import pytest
from tests.test_v18_3_wp2_diagnostic_summary import view
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full, snapshot
from unittest.mock import patch
import web_ui
from operational_events import OperationalEventJournal

@pytest.mark.parametrize('key',['zendure_mqtt_missing_critical_groups','zendure_mqtt_stale_critical_groups'])
def test_inconsistent_groups_cannot_be_stable(key):
    _,p=view(**{key:'headunit_power'})
    assert p['diag']['mqtt_recovery']['phase']=='NOT_CURRENT'
    assert p['diag']['mqtt_tone']!='ok'
    assert p['diag']['diagnostic_summary']['chain']['mqtt']!='ok'
    assert p['system']['kind']!='ok'

@pytest.mark.parametrize('raw',[None,{'phase':'STABLE','diagnostic_only':True,'stable':True,'continuous_s':90,'required_s':90,'critical_age_s':float('nan'),'distinct_group_observations_min2':{'soc':2,'headunit_power':2}}])
def test_unknown_evidence_row_not_green(raw):
    _,p=view(zendure_mqtt_recovery=raw)
    assert p['diag']['mqtt_recovery']['phase']=='UNKNOWN'
    assert p['diag']['mqtt_tone']=='unknown'
    assert p['diag']['diagnostic_summary']['chain']['mqtt']=='unknown'


def test_legacy_summary_uses_snapshot_evidence_not_cached_ok():
    s=ready();full(s,1);snapshot(s,1)
    with patch('time.monotonic',return_value=92),patch('time.time',return_value=1092):
        d=s.snapshot()
    assert d['zendure_mqtt_overall_status']=='ZENDURE_MQTT_OK'
    assert not web_ui._modern_status_summary({},d)['mqtt_ok']


def test_legacy_event_display_does_not_claim_full_recovery():
    row={'event_type':'zendure_telemetry','status':'resolved','detail':'Fehlende/stale kritische Gruppen: headunit_power'}
    result=OperationalEventJournal._normalise_row(row)
    assert 'stabile MQTT-Recovery nicht' in result['detail']
    assert 'vollständig wiederhergestellt' not in result['detail']
    assert row['detail']=='Fehlende/stale kritische Gruppen: headunit_power'
