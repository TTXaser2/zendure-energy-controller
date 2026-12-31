# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import time
from unittest.mock import Mock, patch
import pytest
import paho.mqtt.client as mqtt
from tests.test_p0_paho_qos0_outcomes import bridge
from zen_http_command import LocalWriter, binding, selected, SELECTOR

CFG = dict(ZENDURE_LOCAL_API_ENABLED=True,ZENDURE_LOCAL_API_USE_FOR_TELEMETRY=True,
           ZENDURE_LOCAL_IP="192.168.0.41",MQTT_BROKER="192.168.0.40",DEVICE_ID="TEST",
           MAX_DISCHARGE_POWER_W=2100,MAX_CHARGE_POWER_W=2000,MIN_SOC_PERCENT=20,MAX_SOC_PERCENT=99)


def report(mid=1, **change):
    fields = dict(smartMode=1,acMode=2,dataReady=1,gridState=1,faultLevel=0,is_error=0,
                  outputHomePower=0,gridInputPower=0,inputLimit=0,outputLimit=0,electricLevel=45)
    fields.update(change)
    return dict(sn='TEST',product='solarFlow2400AC+',timestamp=int(time.time()),messageId=mid,properties=fields)


def test_select_private(tmp_path):
    assert selected(CFG,tmp_path) is None
    p=tmp_path/SELECTOR
    p.write_text(json.dumps(binding(CFG)))
    p.chmod(0o644)
    with pytest.raises(ValueError):
        selected(CFG,tmp_path)
    p.chmod(0o600)
    assert selected(CFG,tmp_path).identity==binding(CFG)
    with pytest.raises(ValueError):
        selected(dict(CFG,DEVICE_ID="other"),tmp_path)


@pytest.mark.parametrize('bad',[dict(inputLimit=1),dict(smartMode=0),dict(faultLevel=1),
                                dict(acMode=1),dict(electricLevel=20),dict(gridInputPower=50)])
def test_veto(bad):
    w=LocalWriter(binding(CFG))
    w.request=Mock(return_value=report(**bad))
    with pytest.raises(ValueError):
        w.prepare(CFG,"output_limit",200)
    w.request.assert_called_once_with()


@pytest.mark.parametrize('field,value,mode,body',[("output_limit",200,2,{"outputLimit":200}),
    ("input_limit",200,1,{"inputLimit":200}),("ac_mode","Input mode",2,{"acMode":1}),
    ("output_limit",0,2,{"outputLimit":0}),("smart_mode","ON",2,{"smartMode":1})])
def test_wire(field,value,mode,body):
    w=LocalWriter(binding(CFG))
    with patch('http.client.HTTPConnection') as conn, patch("time.sleep"):
        client=conn.return_value
        response=client.getresponse.return_value
        response.status=200
        response.getheader.return_value=None
        extra = dict(gridOffMode=0,gridOffPower=0,packInputPower=0,outputPackPower=0)
        response.read.side_effect=[json.dumps(report(acMode=mode,smartMode=0 if field=="smart_mode" else 1,**extra)).encode(),b'OK',
                                   json.dumps(report(2,**dict({"acMode":mode},**body),**extra)).encode()]
        w.write(w.prepare(CFG,field,value))
        assert [x.args[0] for x in client.request.call_args_list]==["GET","POST","GET"]
        call=client.request.call_args_list[1]
        assert call.args[1]=="/properties/write" and json.loads(call.args[2])==dict(sn="TEST",properties=body)


@pytest.mark.parametrize("failure",["none","timeout","wrong_sn","stale","mismatch","preflight"])
def test_exclusive(bridge,failure):
    b=bridge
    b.config_getter().update(CFG)
    b.client._sock=Mock()
    b.client._state=mqtt._ConnectionState.MQTT_CS_CONNECTED
    b.state.instance_owner_active=True
    b.state.mqtt_connected=True
    b.command_write_preflight=lambda cfg:True
    b.http_writer=LocalWriter(binding(CFG))
    after=report(2,outputLimit=200)
    if failure=="stale":
        after["messageId"]=1
    result=[dict(report(),sn="BAD") if failure=="wrong_sn" else report(),
            TimeoutError() if failure=="timeout" else None,after]
    if failure=="mismatch":
        result=[report(),None,report(2),report(3),report(4)]
    b.http_writer.request=Mock(side_effect=result)
    with patch.object(b.client,"publish") as publish, patch("time.sleep"):
        receipt=b.publish_command_receipt("output_limit",200,force=True,expected_context=b.command_context(),
            dispatch_sequence_id=5,attempt_preflight=lambda:failure!="preflight")
        publish.assert_not_called()
        assert receipt.accepted==(failure=="none")
        assert receipt.attempted==(failure not in ("wrong_sn","preflight"))
        if receipt.attempted and not receipt.accepted:
            assert receipt.status=="OUTCOME_UNKNOWN"
        assert len([x for x in b.http_writer.request.call_args_list if x.args])==int(receipt.attempted)
