# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: preserve actual sample qualification through the storage day API."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3
from unittest.mock import patch

import pytest
import web_ui
from graph_history_runtime import query_storage_day_history
from measurement_db import ensure_schema, extract_measurement_point, write_points
from tests.test_v18_3_wp2_v3_soc_quality import build, TS


@pytest.mark.parametrize('backend', ['v2','v3'])
def test_native_and_legacy_storage_day_preserve_quality(tmp_path, backend):
    if backend == 'v3':
        db = build(tmp_path, [[(60,True),(61,False)],[(62,None)],[(0,True)]])
    else:
        db = tmp_path/'legacy.sqlite3'
        with closing(sqlite3.connect(db)) as conn, conn:
            ensure_schema(conn)
            write_points(conn,[extract_measurement_point({'measurement_epoch_ms':TS+i*60000,'zendure_soc_percent':value,'zendure_soc_valid':flag,'zendure_soc_source':'ZENDURE_HTTP','zendure_actual_power_source':'ZENDURE_MQTT','zendure_actual_power_w':0,'zendure_actual_power_valid':'1'}) for i,(value,flag) in enumerate([(61,False),(62,None),(0,True)])])
    cfg={'MEASUREMENT_DB_ENABLED':True,'MEASUREMENT_DB_PATH':str(db),'STATUS_PRIMARY_STORAGE_PRESENT':False}
    start=datetime.fromtimestamp(TS/1000).replace(hour=0,minute=0,second=0,microsecond=0)
    for fast in [True,False]:
        points=query_storage_day_history(cfg,start,start+timedelta(days=1),status_fast=fast,include_physical_units=False)['points']
        assert [p['zendure_soc'] for p in points]==[61,62,0]
        assert [p['zendure_soc_valid'] for p in points]==[False,None,True]
        assert [p['zendure_soc_data_status'] for p in points]==['ungültig','nicht bewertet','gültig']
        if backend == 'v2':
            assert all(p['zendure_soc_source']=='ZENDURE_HTTP' and p['zendure_actual_power_source']=='ZENDURE_MQTT' and p['zendure_actual_power_valid'] is True for p in points)
    with patch.object(web_ui,'_storage_day_cache',{}),patch.object(web_ui,'_storage_day_cache_entries',web_ui.OrderedDict()):
        points=web_ui.build_storage_soc_day_payload(cfg,{},start.date().isoformat())['points']
    assert [p['zendure_soc_valid'] for p in points]==[False,None,True]
    if backend == 'v2':
        assert all(p['zendure_soc_source']=='ZENDURE_HTTP' and p['zendure_actual_power_source']=='ZENDURE_MQTT' and p['zendure_actual_power_valid'] is True for p in points)


@pytest.mark.parametrize('selected,flag,expected', [
    ({'value':0,'current':True,'age_s':90},True,True),
    ({'value':0,'current':True,'age_s':90.001},True,False),
    ({'value':0,'current':False,'age_s':91},True,False),
    ({'value':1,'current':True,'age_s':1},True,None),
    ({},True,None),
    ({'value':0,'current':True,'age_s':1},False,False),
])
def test_live_point_requires_own_current_observation(selected,flag,expected,tmp_path):
    snap={'battery_soc':0,'soc_valid':flag,'zendure_soc_property_observations':{'selected':selected}}
    cfg={'MEASUREMENT_DB_PATH':str(tmp_path/'missing.sqlite3'),'STATUS_PRIMARY_STORAGE_PRESENT':False,'SOC_STALE_TIMEOUT_SECONDS':90}
    with patch.object(web_ui,'_storage_day_cache',{}),patch.object(web_ui,'_storage_day_cache_entries',web_ui.OrderedDict()):
        points=web_ui.build_storage_soc_day_payload(cfg,snap)['points']
    live=points[-1]
    assert live['live'] is True and live['zendure_soc']==0
    assert live['zendure_soc_valid'] is expected


def test_physical_units_with_independent_positive_evidence_are_qualified(tmp_path):
    from tests.test_v14_existing_history_integration_wp6 import _v3,_config
    db,start_ms=_v3(tmp_path)
    start=datetime.fromtimestamp(start_ms/1000).replace(hour=0,minute=0,second=0,microsecond=0)
    point=query_storage_day_history(_config(db),start,start+timedelta(days=1))['points'][0]
    assert point['zendure_soc_valid'] is True
    assert point['zendure_unit_1_soc']==51 and point['zendure_unit_2_soc']==58
    assert point['zendure_unit_1_soc_valid'] is True and point['zendure_unit_2_soc_valid'] is True
