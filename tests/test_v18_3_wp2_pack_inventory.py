# SPDX-License-Identifier: AGPL-3.0-or-later
"""P2-F01/F07: explicit roster evidence and bounded observations."""
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from state import ControllerState, MAX_ZENDURE_TOPIC_RECORDS, MAX_LEGACY_MQTT_PACKS
from zendure_local_api import ZendureLocalApiConfigSnapshot, parse_local_api_report
from tests.test_v12_11_2_rc18_async_local_api import api_config, payload
from tests.test_v18_3_wp2_http_identity import make_snapshot
from tests.test_v18_3_wp2_mqtt_live_admission import bridge_for


def send(bridge, sn, prop='power', value='100'):
    bridge.on_message(None, None, SimpleNamespace(topic=f'Zendure/sensor/{sn}/{prop}',
        payload=value.encode(), retain=False))


def publish_report(controller, report, seq):
    worker = controller.zendure_api_worker
    wall, mono = time.time(), time.monotonic()
    worker._publish(config_generation=worker.config_generation, worker_state='IDLE',
        latest_attempt_ok=True, last_attempt_wall_epoch=wall, last_attempt_monotonic=mono,
        last_success_wall_epoch=wall, last_success_monotonic=mono,
        successful_data=parse_local_api_report(report, worker.current_config()),
        successful_data_config_generation=worker.config_generation, data_success_sequence=seq)


@pytest.mark.parametrize('packs,complete', [(None,False), ({},False), ([],True),
    ([{'sn':'PACK-A'}],True), ([{'sn':'PACK-A'},{'sn':'PACK-A'}],False),
    ([{'sn':'PACK-A'},{'maxTemp':40}],False), ([{'sn':'PACK/'+str(i)} for i in range(2)],False),
    ([{'sn':f'PACK-{i}'} for i in range(9)],False)])
def test_parser_distinguishes_complete_from_incomplete_inventory(packs, complete):
    cfg=ZendureLocalApiConfigSnapshot.from_config(api_config(),1)
    report=payload()
    if packs is None:
        report.pop('packData')
    else:
        report['packData']=packs
    assert parse_local_api_report(report,cfg).pack_inventory_complete is complete


def test_authoritative_report_excludes_foreign_and_admits_bound_mqtt():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    send(b,'FOREIGN','maxTemp','45')
    assert s.zendure_battery_details['FOREIGN']['pack_membership']=='UNBOUND'
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert 'FOREIGN' not in s.zendure_battery_details
    send(b,'FOREIGN','maxTemp','70'); send(b,'PACK-1','power','123')
    assert 'FOREIGN' not in s.zendure_battery_details
    assert s.zendure_battery_details['PACK-1']['power_w']==434  # explicit HTTP priority
    metrics=s.zendure_pack_property_observations()['PACK-1']['properties']['power_w']
    assert metrics['observations']['MQTT']['value']==123 and metrics['selected']['source']=='Lokale API'
    assert s.zendure_battery_details['PACK-1']['pack_membership']=='HTTP_BOUND'
    assert s.zendure_pack_inventory_rejected_count==1
    topics=json.loads(s.zendure_mqtt_topics_json())
    assert topics['Zendure/sensor/FOREIGN/maxTemp']['pack_membership']=='NOT_IN_HTTP_INVENTORY'
    assert topics['Zendure/sensor/PACK-1/power']['pack_membership']=='HTTP_BOUND'
    assert 'pack_power' in json.loads(s.zendure_mqtt_topic_groups_json())


def test_complete_empty_report_removes_disappeared_pack_and_blocks_reappearance():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(b,'PACK-1','power','123')
    report=payload();report['packData']=[]
    publish_report(c,report,2)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(b,'PACK-1','power','124')
    assert 'PACK-1' not in s.zendure_battery_details
    assert 'HEADUNIT-1' in s.zendure_battery_details
    assert s.snapshot()['zendure_http_pack_inventory_complete']


def test_incomplete_report_not_proof_of_absence():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    report=payload();report['packData']=[{'sn':'PACK-2'}, {'maxTemp':40}]
    publish_report(c,report,2)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(b,'PACK-1','power','123');send(b,'PACK-2','power','321')
    assert s.zendure_battery_details['PACK-1']['pack_membership']=='UNBOUND'
    assert s.zendure_battery_details['PACK-2']['pack_membership']=='HTTP_BOUND'
    assert not s.snapshot()['zendure_http_pack_inventory_complete']


def test_http_membership_expiry_does_not_relabel_as_bound_or_reset_receipt():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    receipt=s._http_pack_inventory_receipt
    with patch('state.time.monotonic',return_value=receipt+s._http_pack_inventory_timeout+0.1):
        assert s.snapshot()['zendure_http_pack_inventory_current'] is False
        assert s.zendure_battery_details['PACK-1']['pack_membership']=='UNBOUND'
    assert s._http_pack_inventory_receipt==receipt


def test_context_loss_drops_membership_proof_preserving_independent_mqtt():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    send(b,'PACK-1','power','123')
    s.bind_command_readback_context('HEADUNIT-1',c.zendure_api_worker.config_generation,reject_http=True)
    assert s.zendure_battery_details['PACK-1']['power_w']==123
    assert s.zendure_battery_details['PACK-1']['pack_membership']=='UNBOUND'
    assert not s.snapshot()['zendure_http_pack_inventory_current']
    assert not s._http_pack_ids


def test_mqtt_only_bounded_without_eviction_of_existing_pack():
    b,s,cfg=bridge_for()
    for i in range(30):
        send(b,f'PACK-{i}')
    assert len(s.zendure_battery_details)==MAX_LEGACY_MQTT_PACKS
    assert all(e['pack_membership']=='UNBOUND' for e in s.zendure_battery_details.values())
    send(b,'PACK-0','power','456')
    assert s.zendure_battery_details['PACK-0']['power_w']==456
    assert s.zendure_pack_inventory_rejected_count==30-MAX_LEGACY_MQTT_PACKS
    send(b,'HEADUNIT-1','hyperTmp','40')
    assert s.zendure_battery_details['HEADUNIT-1']['pack_membership']=='HEADUNIT'


def test_critical_and_active_pack_watermarks_survive_optional_topic_flood():
    b,s,cfg=bridge_for()
    for prop,val in [('electricLevel','55'),('gridInputPower','0'),('outputHomePower','0')]:
        send(b,'HEADUNIT-1',prop,val)
    send(b,'PACK-0','power','321')
    reserved=set(s.zendure_mqtt_topics)
    for i in range(MAX_ZENDURE_TOPIC_RECORDS+50):
        send(b,f'FOREIGN-{i}','diagnostic','1')
    assert len(s.zendure_mqtt_topics)==MAX_ZENDURE_TOPIC_RECORDS
    assert set(s.zendure_mqtt_topics)==set(s._zendure_mqtt_topic_receipts)
    assert reserved <= set(s.zendure_mqtt_topics)
    assert s.zendure_mqtt_topic_inventory_evictions==54
    assert s.zendure_battery_details['PACK-0']['power_w']==321


@pytest.mark.parametrize('prop',['maxTemp','power','socLevel','state'])
def test_headunit_wildcard_not_pack(prop):
    b,s,_=bridge_for();send(b,'HEADUNIT-1',prop,'50')
    assert not s.zendure_battery_details


def test_partial_report_reserves_verified_slots_even_when_legacy_budget_is_full():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    for i in range(MAX_LEGACY_MQTT_PACKS):
        send(b,f'LEGACY-{i}')
    report=payload();report['packData']=[{'sn':f'BOUND-{i}','socLevel':60} for i in range(8)]+[{}]
    publish_report(c,report,2)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert all(s.zendure_battery_details[f'BOUND-{i}']['pack_membership']=='HTTP_BOUND' for i in range(8))
    assert len(s.zendure_battery_details)==17
    report['packData']=[{'sn':f'NEW-{i}','socLevel':60} for i in range(8)]+[{}]
    publish_report(c,report,3)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    assert len(s.zendure_battery_details)==17
    assert all(s.zendure_battery_details[f'NEW-{i}']['pack_membership']=='HTTP_BOUND' for i in range(8))


def test_mqtt_disconnect_preserves_independent_current_http_membership():
    c,s,cfg,_=make_snapshot('HEADUNIT-1'); b,_,_=bridge_for(s,cfg)
    assert c.update_zendure_telemetry_from_local_api_snapshot(cfg)
    s.mark_zendure_mqtt_disconnect()
    assert s.snapshot()['zendure_http_pack_inventory_complete']
    assert s.zendure_battery_details['PACK-1']['pack_membership']=='HTTP_BOUND'
