# SPDX-License-Identifier: AGPL-3.0-or-later
"""SDK-08/C34: actual MQTT failure producer and crash/install/support ZIP wrappers."""
import json, os, subprocess, sys, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from tests import test_v12_11_2_rc18_async_local_api as bootstrap
from tests.test_operation_priority import base_cfg
from state import ControllerState
from mqtt_bridge import MqttBridge

SECRET='SYNTHETIC-SENSITIVE-EXCEPTION-6139'
DEVICE='SYNTHETIC-PRIVATE-DEVICE-4268'

@pytest.mark.parametrize('kind',['parse','publish','rc'])
def test_mqtt_failure_contains_no_raw_exception_or_topic_identity(kind):
    cfg=base_cfg(DEVICE_ID=DEVICE, MQTT_PASSWORD=SECRET,LOG_MQTT=False)
    s=ControllerState(); logger=Mock(); b=MqttBridge(s,lambda:cfg,logger)
    b.client=Mock();b.client.publish.return_value=SimpleNamespace(rc=0);b.start();b.on_connect(b.client,None,None,0)
    if kind=='parse':
        with patch.object(s,'observe_mqtt_soc',side_effect=ValueError(SECRET)):
            b.on_message(b.client,None,SimpleNamespace(topic=b.topics()['battery_soc'],payload=b'71',retain=False))
        assert s.last_error not in ('','none')
    else:
        if kind=='publish':b.client.publish.side_effect=RuntimeError(SECRET)
        else:b.client.publish.return_value=SimpleNamespace(rc=SECRET)
        assert not b.set_input_limit(500,force=True)
        assert s.mqtt_commands_sent==0 and not b.last_published_values
        assert s.last_mqtt_command_skipped.startswith('PUBLISH_FAILED:inputLimit')
    logs='\n'.join(str(call.args[1]) for call in logger.log.call_args_list)
    assert SECRET not in logs and DEVICE not in logs
    assert SECRET not in s.last_error and DEVICE not in s.last_error

@pytest.mark.parametrize('kind',['crash','install','support'])
def test_actual_wrapper_runs_shared_redactor_and_exports_zip(tmp_path,kind):
    root=Path.cwd();target=tmp_path/'target';target.mkdir();out=tmp_path/'output';out.mkdir();bin=tmp_path/'bin';bin.mkdir()
    cfg=target/'config.json';cfg.write_text(json.dumps({'DEVICE_ID':DEVICE,'MQTT_PASSWORD':SECRET,'MQTT_USER':'SYNTHETIC-PRIVATE-USER','WEB_PORT':8765}))
    (target/'version.py').write_text('APP_VERSION="18.2.0"\nAPP_BUILD_ID="v18.2.0-synthetic"\n');log=tmp_path/'installer.log';log.write_text(f'installer failure {SECRET} {DEVICE}\n')
    # Execute the real shell wrapper. The shim invokes the real Python CLI,
    # substitutes only its default /opt target/config, and mocks all external
    # system/network captures so no production path or local service is read.
    shim=bin/'python3'
    shim.write_text('#!'+sys.executable+'\n'+'''
import sys, os, json, io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
root=Path(os.environ['SYNTHETIC_ROOT']);sys.path.insert(0,str(root))
from tools import zec_support_bundle as s
args=sys.argv[2:];target=os.environ['SYNTHETIC_TARGET'];cfg=target+'/config.json'
assert Path(sys.argv[1]).resolve()==root/'tools/zec_support_bundle.py'
assert args[0]=='collect'
Path(os.environ['SYNTHETIC_ARGS']).write_text(json.dumps(args))
for k,v in [('--target',target),('--config',cfg)]:
    if k in args:args[args.index(k)+1]=v
    else:args.extend([k,v])
secret=os.environ['SYNTHETIC_SECRET'];device=os.environ['SYNTHETIC_DEVICE']
def external(command,**kw):
    return SimpleNamespace(returncode=0,stdout='synthetic capture '+secret+' '+device+' Zendure/sensor/'+device+'/power password=EXTERNAL-SYNTHETIC-MOUNT-PASSWORD\\n')
def http(url,timeout):
    assert url.startswith('http://127.0.0.1:8765/')
    if url.endswith('/ready'):return io.BytesIO(('invalid JSON '+secret).encode())
    return io.BytesIO(json.dumps({'device_id':device,'nested':{'password':secret,'raw_payload':secret},'mqtt_connected':True,'zendure_soc_source':'MQTT','soc_valid':True,'battery_soc':71,'last_error':secret}).encode())
with patch.object(s.subprocess,'run',side_effect=external),patch.object(s.urllib.request,'urlopen',side_effect=http),patch.object(s,'dependency_matrix',return_value={'ok':True}):
    raise SystemExit(s.main(args))
''');shim.chmod(0o700)
    env=dict(os.environ,PATH=str(bin)+os.pathsep+os.environ['PATH'],SYNTHETIC_ROOT=str(root),SYNTHETIC_TARGET=str(target),SYNTHETIC_ARGS=str(tmp_path/'args.json'),SYNTHETIC_SECRET=SECRET,SYNTHETIC_DEVICE=DEVICE,PYTHONDONTWRITEBYTECODE='1')
    script={'crash':'collect_zec_crash_package.sh','install':'collect_zec_install_diagnostics.sh','support':'collect_zec_support_bundle.sh'}[kind]
    args=['bash',str(root/'tools'/script),'--output-dir',str(out)]
    if kind=='install':args+=['--config',str(cfg),'--install-log',str(log)]
    result=subprocess.run(args,env=env,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,(result.stdout,result.stderr)
    archives=list(out.glob('*.zip'));assert len(archives)==1
    assert archives[0].stat().st_mode&0o777==0o600
    with zipfile.ZipFile(archives[0]) as z:
        assert z.testzip() is None
        names={Path(n).name:n for n in z.namelist()};assert 'config.json' not in names and 'ready.json' not in names
        assert 'ready.error.txt' in names and 'status.json' in names
        for n in z.namelist():
            body=z.read(n);assert all(v.encode() not in body for v in (SECRET,DEVICE,'SYNTHETIC-PRIVATE-USER','EXTERNAL-SYNTHETIC-MOUNT-PASSWORD')),n
        status=json.loads(z.read(names['status.json']));assert status['battery_soc']==71 and status['soc_valid'] is True and status['zendure_soc_source']=='MQTT'
        assert status['zendure_mqtt_current_evidence'] is None
        assert status['device_id'].startswith('<device-') and status['nested']['raw_payload'] is None
        assert json.loads(z.read(names['config.redacted.json']))['DEVICE_ID']==status['device_id']
        assert 'INVALID_DIAGNOSTIC_JSON' in z.read(names['ready.error.txt']).decode()
        meta=json.loads(z.read(names['bundle_metadata.json']));assert meta['stage']=={'crash':'manual_crash','install':'install_diagnostics','support':'manual_support'}[kind]
        if kind=='install':assert 'installer.log' in names
    assert json.loads(cfg.read_text())['MQTT_PASSWORD']==SECRET
