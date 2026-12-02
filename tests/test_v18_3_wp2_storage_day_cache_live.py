# SPDX-License-Identifier: AGPL-3.0-or-later
"""C33: the day cache must not replay a former live observation."""
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
import web_ui


@pytest.fixture
def day_cache(tmp_path):
    cfg = {'MEASUREMENT_DB_ENABLED': True, 'MEASUREMENT_DB_PATH': str(tmp_path/'missing.sqlite3'),
           'STATUS_PRIMARY_STORAGE_PRESENT': False, 'SOC_STALE_TIMEOUT_SECONDS': 90}
    def history(*args, **kwargs):
        return {'points': [{'minute': 0, 'time': '00:00', 'zendure_soc': 20, 'zendure_soc_valid': True}],
                'source': 'graph_core_v3_1min', 'runtime': {'read_mode': 'V3_NATIVE'},
                'zendure_unit_count': 1, 'config_segments': [{'known': False}], 'config_timeline': {}}
    with patch.object(web_ui, '_storage_day_cache', {}), \
         patch.object(web_ui, '_storage_day_cache_entries', web_ui.OrderedDict()), \
         patch.object(web_ui, 'graph_history_runtime_status', return_value={'read_mode':'V3_NATIVE'}), \
         patch.object(web_ui, 'query_storage_day_history', side_effect=history) as query, \
         patch('battery_care_graph_history.care_day_incidents', return_value={}):
        yield cfg, query


def snapshot(soc, age, current=True, source='MQTT'):
    return {'battery_soc':soc,'soc_valid':current,'current_mode':'AUTO',
            'zendure_soc_property_observations': {'selected': {'value':soc,'age_s':age,'current':current,'source':source}}}


def test_cache_hit_requalifies_current_point_and_keeps_history(day_cache):
    cfg, query = day_cache
    first=web_ui.build_storage_soc_day_payload(cfg,snapshot(55,2))
    second=web_ui.build_storage_soc_day_payload(cfg,snapshot(55,95,False))
    third=web_ui.build_storage_soc_day_payload(cfg,snapshot(61,3,source='HTTP'))
    assert query.call_count == 1
    assert second['cache_status'] == third['cache_status'] == 'hit'
    assert first['points'][-1]['zendure_soc_valid'] is True
    assert second['points'][-1]['zendure_soc_valid'] is False
    assert third['points'][-1]['zendure_soc'] == 61
    assert third['points'][-1]['zendure_soc_valid'] is True
    assert len(first['points']) == len(second['points']) == len(third['points']) == 2
    assert first['points'][0] == second['points'][0] == third['points'][0]
    assert not any(p.get('live') for p in web_ui._storage_day_cache['payload']['points'])
    assert web_ui._storage_day_cache['payload']['last_point_at'] == '00:00'


def test_cache_hit_does_not_retain_missing_live_soc(day_cache):
    cfg, query = day_cache
    web_ui.build_storage_soc_day_payload(cfg,snapshot(55,1))
    p=web_ui.build_storage_soc_day_payload(cfg,{})
    assert query.call_count == 1
    assert p['points'][-1]['live'] is True
    assert p['points'][-1]['zendure_soc'] is None
    assert p['points'][-1]['zendure_soc_valid'] is None


@pytest.mark.parametrize('historical', [False, True])
def test_history_cache_uses_monotonic_ttl_despite_wall_clock_shift(day_cache,historical):
    cfg, query = day_cache
    date=(datetime.now().date()-timedelta(days=2)).isoformat() if historical else None
    ttl=web_ui._STORAGE_DAY_HISTORY_TTL_S if historical else web_ui._STORAGE_DAY_TODAY_TTL_S
    with patch.object(web_ui.time,'time',return_value=1_000_000), patch.object(web_ui.time,'monotonic',return_value=10):
        first=web_ui.build_storage_soc_day_payload(cfg,snapshot(55,1),date)
    with patch.object(web_ui.time,'time',return_value=1_086_400), patch.object(web_ui.time,'monotonic',return_value=10+ttl-1):
        second=web_ui.build_storage_soc_day_payload(cfg,snapshot(56,1),date)
    with patch.object(web_ui.time,'time',return_value=913_600), patch.object(web_ui.time,'monotonic',return_value=10+ttl):
        third=web_ui.build_storage_soc_day_payload(cfg,snapshot(57,1),date)
    assert first['cache_status']=='rebuilt'
    assert second['cache_status']=='hit' and second['cache_age_s']==ttl-1
    assert third['cache_status']=='rebuilt' and third['cache_age_s']==0
    assert query.call_count==2
    if historical:
        assert all(not p.get('live') for payload in (first,second,third) for p in payload['points'])
