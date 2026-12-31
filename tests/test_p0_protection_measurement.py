# SPDX-License-Identifier: AGPL-3.0-or-later
"""P0-C3: cycle-specific scalar observations, immutable historical V4 files."""
import csv
import hashlib
import json
from dataclasses import replace
from pathlib import Path
import time
import pytest
from measurement_v4 import MeasurementV4Logger, build_v4_row
from measurement_v4_contract import (STANDARD_HEADER, EXTENDED_HEADER, V18_3_STANDARD_HEADER,
    V18_3_EXTENDED_HEADER, P0_PROTECTION_FIELDS, P0_PRE_COMMAND_TRUTH_STANDARD_HEADER,
    P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER, COMMAND_TRUTH_FIELDS, COMMAND_ISSUED_OBSERVATION_FIELDS,
    P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER, P0_PRE_ISSUED_OBSERVATION_EXTENDED_HEADER, header_hash, header_for_profile)
from protection_execution import protection_measurement_values
from tests.test_p0_protection_execution import demand, assess
from tests.test_measurement_v4_writer import base_row, base_config
from tools.replay_web import _scan_csv_profile


def test_exact_old_headers_and_additive_current_scalar_contract():
    assert hashlib.sha256(';'.join(V18_3_STANDARD_HEADER).encode()).hexdigest()=='c68c9a10bd0fc5c362b2ecaa41c8807b09c873a21e018e453a736a44e4031c1f'
    assert hashlib.sha256(';'.join(V18_3_EXTENDED_HEADER).encode()).hexdigest()=='77afa735ef95de0303ff892e2b48e8ce08e3e8e447ed6aa0ad05c2616239466c'
    assert P0_PRE_COMMAND_TRUTH_STANDARD_HEADER==V18_3_STANDARD_HEADER+P0_PROTECTION_FIELDS
    assert len(P0_PRE_COMMAND_TRUTH_STANDARD_HEADER)==304 and len(P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER)==307
    assert header_hash(P0_PRE_COMMAND_TRUTH_STANDARD_HEADER)=='b5cffc412ffa8b25'
    assert P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER==P0_PRE_COMMAND_TRUTH_STANDARD_HEADER+COMMAND_TRUTH_FIELDS
    assert STANDARD_HEADER==P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER+COMMAND_ISSUED_OBSERVATION_FIELDS
    assert len(STANDARD_HEADER)==308 and len(EXTENDED_HEADER)==311
    assert all(not x.endswith('_json') for x in P0_PROTECTION_FIELDS)


def test_old_row_and_unknown_values_are_blank_not_zero(tmp_path):
    v=build_v4_row(base_config(str(tmp_path)),base_row())
    assert all(v[f]=='' for f in P0_PROTECTION_FIELDS)
    v=build_v4_row(base_config(str(tmp_path)),dict(base_row(),protection_demand_current=False,
        protection_observed_ac_signed_w=0,protection_manual_requested_signed_w=float('nan')))
    assert v['protection_demand_current']=='0'
    assert v['protection_observed_ac_signed_w']==0
    assert v['protection_manual_requested_signed_w']==''


def test_actual_need_unfulfilled_without_publish_not_confused_with_effect(tmp_path):
    d=demand('FIXED_CHARGE',11)
    e=assess(d,common_blocker='LATE_EFFECT_GUARD',observed_ac_signed_w=0)
    projection=protection_measurement_values(d,e,d.cycle_id,'DEGRADED')
    assert set(projection)==set(P0_PROTECTION_FIELDS)
    assert not any('sample_id' in x or 'binding' in x or 'monotonic' in x for x in projection)
    row=base_row();row.update(projection)
    v=build_v4_row(base_config(str(tmp_path)),row)
    assert v['protection_care_threshold_need']=='EMERGENCY'
    assert v['protection_care_execution_status']=='BLOCKED'
    assert v['protection_manual_execution_status']=='BLOCKED'
    assert v['protection_manual_requested_signed_w']>0
    assert v['protection_observed_ac_signed_w']==0
    assert v['protection_care_attention_required']=='1'
    assert v['protection_incident_persistence']=='DEGRADED'


@pytest.mark.parametrize('bad',['missing','old_demand','old_execution','different_demand_epoch'])
def test_execution_not_joined_to_wrong_cycle(bad):
    d=demand();e=assess(d)
    if bad=='missing':d=None
    elif bad=='old_demand':d=replace(d,cycle_id=6)
    elif bad=='old_execution':e=replace(e,cycle_id=6)
    elif bad=='different_demand_epoch':e=replace(e,demand_epoch=3)
    row=protection_measurement_values(d,e,7,'NOT_CHECKED')
    assert 'protection_care_execution_status' not in row
    assert row['protection_incident_persistence']=='NOT_CHECKED'


@pytest.mark.parametrize('profile,old_header',[('standard',V18_3_STANDARD_HEADER),('extended',V18_3_EXTENDED_HEADER),
    ('standard',P0_PRE_COMMAND_TRUTH_STANDARD_HEADER),('extended',P0_PRE_COMMAND_TRUTH_EXTENDED_HEADER),
    ('standard',P0_PRE_ISSUED_OBSERVATION_STANDARD_HEADER),('extended',P0_PRE_ISSUED_OBSERVATION_EXTENDED_HEADER)])
def test_old_v18_3_file_rotates_and_both_headers_replayable(tmp_path,profile,old_header):
    cfg=base_config(str(tmp_path),profile)
    cfg['MEASUREMENT_LOG_FILE']='history.csv'
    first=MeasurementV4Logger()
    status=first.log(cfg,base_row());first.close()
    assert status['measurement_log_status']=='active'
    old=tmp_path/'history.csv'
    with old.open(newline='') as f: rows=list(csv.DictReader(f,delimiter=';'))
    with old.open('w',newline='') as f:
        w=csv.DictWriter(f,old_header,delimiter=';',extrasaction='ignore');w.writeheader();w.writerows(rows)
    mp=tmp_path/'zec_measurement_manifest.json'
    manifest=json.loads(mp.read_text());manifest['files'][0]['header_hash']=header_hash(old_header);mp.write_text(json.dumps(manifest))
    before=old.read_bytes()
    logger=MeasurementV4Logger();row=base_row();row.update(protection_demand_current=True,protection_care_execution_status='BLOCKED')
    status=logger.log(cfg,row);logger.close()
    assert status['measurement_log_status']=='active' and old.read_bytes()==before
    new=list(tmp_path.glob('history_schema_p0_*.csv'));assert len(new)==1
    with new[0].open(newline='') as f:
        reader=csv.DictReader(f,delimiter=';');assert reader.fieldnames==header_for_profile(profile);newrow=next(reader)
    assert newrow['protection_demand_current']=='1' and newrow['protection_care_execution_status']=='BLOCKED'
    report=_scan_csv_profile([old,new[0]])
    assert report['schema_errors']==[] and report['estimated_rows']==2
    data=json.loads(mp.read_text())['files'];assert {x['header_hash'] for x in data}=={header_hash(old_header),header_hash(header_for_profile(profile))}
    assert any(x['rotation_reason']=='HEADER_CHANGED' for x in data)


def test_real_completed_cycle_row_reaches_measurement_writer(tmp_path):
    from tests.test_battery_care_discharge_floor import care_cfg
    from tests.test_operation_priority import fresh_state,make_controller
    cfg=care_cfg(MANUAL_MODE='FIXED_CHARGE',MQTT_DISCONNECTED_SAFE_STATE=True)
    cfg.update(base_config(str(tmp_path)))
    s=fresh_state(11);s.mqtt_connected=False
    c,s,mqtt,_=make_controller(cfg,state=s)
    c.csv_logger=MeasurementV4Logger()
    try:
        c.run_once(cfg);c.finish_cycle(cfg,time.time())
    finally:c.csv_logger.close()
    r=s.graph_history[-1];assert r['protection_care_threshold_need']=='EMERGENCY'
    assert r['protection_manual_execution_status']=='BLOCKED'
    assert not any(kind in {"input", "output"} and value > 0 for kind, value, _ in mqtt.commands)
    files=list(tmp_path.glob('*.csv'));assert len(files)==1
    with files[0].open(newline='') as f: v=next(csv.DictReader(f,delimiter=';'))
    assert v['protection_manual_execution_reason']=='MQTT_DISCONNECTED'
    assert v['protection_care_attention_required']=='1'
    assert v['protection_observed_ac_signed_w']==''
