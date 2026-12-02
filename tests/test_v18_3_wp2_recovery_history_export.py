# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP117: preserve historic recovery evidence across the read-only export boundary."""
import json
from unittest.mock import patch

from config_manager import ConfigManager
from operational_events import OperationalEventJournal
from tests.test_v18_3_wp2_mqtt_recovery_journal import setup, observe, rows
from tests.test_v18_3_wp2_mqtt_stable_recovery import ready, full
import web_ui


def test_recovery_history_from_real_producer_and_route(setup, tmp_path):
    s,j,c=setup
    observe(s,j,c,0); observe(s,j,c,6)
    full(s,53); observe(s,j,c,53); observe(s,j,c,59)
    full(s,98); observe(s,j,c,143)
    # An independent stable window, after a hidden gap.
    full(s,189); observe(s,j,c,189); full(s,234); observe(s,j,c,279)
    assert len(rows(c,'zendure_mqtt_recovery'))==2
    manager=ConfigManager(str(tmp_path/'config.json'))
    with patch.object(manager,'get',side_effect=j.config_getter):
        app=web_ui.create_app(manager,s)
        route=next(r.endpoint for r in app.routes if getattr(r,'path',None)=='/operational-events')
        with patch('time.time',return_value=1279):
            ordinary=route(); data=route(include_recovery_evidence=True)
    assert set(ordinary)=={'items'} and data['items']==ordinary['items']
    projection=data['recovery_evidence']; assert projection['status']=='OK' and not projection['truncated']
    stable=[r for r in projection['items'] if r['event_type']=='zendure_mqtt_recovery']
    assert len(stable)==2 and stable[0]['id']!=stable[1]['id']
    for row in stable:
        assert row['evidence']['evidence_stage']=='STABLE_RECOVERY'
        ctx=row['evidence']['current']; assert ctx['continuous_s']==90 and ctx['required_s']==90
        assert ctx['distinct_group_observations_min2']=={'soc':2,'headunit_power':2}
    incident=next(r for r in projection['items'] if r['event_type']=='zendure_telemetry')
    assert incident['evidence']['opened']['current']['phase']=='NOT_CURRENT'
    assert incident['evidence']['resolution']['current']['phase']=='RECEIVING'
    assert 'dedupe_key' not in str(projection) and 'SYNTHETIC-HEAD' not in str(projection)


def insert(c,kind,raw,t=1000,status='resolved'):
    with c:
        c.execute('INSERT INTO operational_events(event_type,severity,title,detail,started_at,status,dedupe_key,detail_json) VALUES(?,?,?,?,?,?,?,?)',
                  (kind,'info','SYNTHETIC-TITLE','SYNTHETIC-RAW',t,status,'SYNTHETIC-TOKEN',raw))


def test_legacy_missing_invalid_and_oversize_remain_unknown(setup):
    s,j,c=setup
    insert(c,'zendure_telemetry','{"legacy":"SYNTHETIC-SECRET"}')
    insert(c,'zendure_telemetry','bad JSON',1001)
    insert(c,'zendure_telemetry','x'*16385,1002)
    insert(c,'zendure_telemetry',json.dumps({'current':{'phase':'RECEIVING','soc':{'source':'SYNTHETIC-SECRET','age_s':0,'valid':False},'raw':'SYNTHETIC-RAW','critical_age_s':float('nan'),'missing_groups':['soc','SYNTHETIC-UNKNOWN']}}),1003)
    insert(c,'mqtt',json.dumps({'current':{'phase':'STABLE'}}),1004)
    with patch('time.time',return_value=1005):
        result=j.list_recovery_evidence()
    assert len(result['items'])==4
    known=result['items'][0]; assert known['evidence_status']=='STORED'
    ctx=known['evidence']['current']; assert ctx['soc']=={'source':None,'age_s':0,'valid':False}
    assert ctx['ac'] is None and ctx['critical_age_s'] is None and ctx['physical_effect_confirmed'] is None
    assert ctx['missing_groups']==['soc'] and ctx['stale_groups'] is None
    assert all(r['evidence_status']=='UNAVAILABLE' and r['evidence'] is None for r in result['items'][1:])
    assert 'SYNTHETIC' not in json.dumps(result)


def test_bounded_query_reports_truncation_and_keeps_default_list(setup):
    s,j,c=setup
    for i in range(251): insert(c,'zendure_telemetry',None,1000+i)
    with patch('time.time',return_value=1300):
        a=j.list_recovery_evidence(days=1000,limit=1000)
        b=j.list_recovery_evidence(days=1,limit=1)
    assert a['limit']==250 and a['truncated'] and len(a['items'])==250
    assert b['limit']==1 and b['truncated'] and b['items']==a['items'][:1]
    assert c.execute('SELECT count(*) FROM operational_events').fetchone()[0]==251


def test_optional_evidence_reader_does_not_create_database(tmp_path):
    p=tmp_path/'absent.sqlite3';j=OperationalEventJournal(lambda:{'OPERATIONAL_EVENTS_DB_PATH':str(p)},ready())
    result=j.list_recovery_evidence()
    assert result=={'status':'UNAVAILABLE','limit':250,'truncated':None,'items':[]}
    assert not p.exists()
