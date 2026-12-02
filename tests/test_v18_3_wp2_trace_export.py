# SPDX-License-Identifier: AGPL-3.0-or-later
"""CP116: execute the packaged shell trace with synthetic subprocesses and HTTP."""
import json
import os
from pathlib import Path
import stat
import shlex
import sys
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'tools/collect_zec_trace.sh'


@pytest.fixture
def fixture(tmp_path):
    install=tmp_path/'install'; install.mkdir()
    logs=install/'logs'; logs.mkdir()
    out=tmp_path/'out'; out.mkdir()
    bin_dir=tmp_path/'bin'; bin_dir.mkdir()
    shim=tmp_path/'shim'; shim.mkdir()
    cfg={'DEVICE_ID':'SYNTHETIC-HEAD-PRIVATE','MQTT_USER':'SYNTHETIC-USER-PRIVATE',
         'MQTT_PASSWORD':'SYNTHETIC-PASSWORD-PRIVATE'}
    (install/'config.json').write_text(json.dumps(cfg))
    (install/'version.py').write_text('APP_VERSION="SYNTHETIC"\n')
    (logs/'zendure_runtime.log').write_text('pack SYNTHETIC-PACK-PRIVATE and SYNTHETIC-PASSWORD-PRIVATE\n')
    for command in ('systemctl','uname','uptime','vcgencmd','df','findmnt','ip','hostname'):
        path=bin_dir/command;path.write_text('#!/bin/sh\nprintf "synthetic read-only fixture\\n"\n');path.chmod(0o755)
    path=bin_dir/'journalctl';path.write_text('''#!/bin/sh
if [ "${SYNTHETIC_INVALID_LOG:-0}" = 1 ]; then printf '\\377'; else printf 'Zendure/sensor/SYNTHETIC-UNSEEN-PRIVATE/power SYNTHETIC-USER-PRIVATE\\n'; fi
''');path.chmod(0o755)
    path=bin_dir/'date';path.write_text('#!/bin/sh\nprintf "20261126_223400\\n"\n');path.chmod(0o755)
    path=bin_dir/'curl';path.write_text('''#!/bin/sh
case " $* " in *" -o /dev/null "*) printf 'http=200 time_total=0.01s\\n';; *) printf 'SYNTHETIC-RAW-HTTP-BODY'; exit 2;; esac
''');path.chmod(0o755)
    runner=shim/'runner.py'
    runner.write_text('''import io, json, urllib.request
from urllib.parse import urlsplit

def fetch(url, timeout=0):
    assert urlsplit(url).hostname == '127.0.0.1'
    path=urlsplit(url).path
    if path == '/status':
        data={'zendure_pack_property_observations':{'SYNTHETIC-PACK-PRIVATE':{'membership':'HTTP_BOUND'}},
              'zendure_battery_details':[{'pack_sn':'SYNTHETIC-PACK-PRIVATE','temperature_raw':'SYNTHETIC-RAW-PAYLOAD'}],
              'MQTT_PASSWORD':'SYNTHETIC-PASSWORD-PRIVATE',
              'passwd':'SYNTHETIC-PASSWD-PRIVATE',
              'large_before_recovery':'x'*21000,
              'zendure_mqtt_recovery':{'phase':'STABLE','stable':True,'required_s':90}}
    elif path == '/ready':
        data={'pack_sn':'SYNTHETIC-PACK-PRIVATE','soc_valid':False,'battery_soc':0}
    elif path == '/measurement-db-status':
        return io.BytesIO(b'<html>SYNTHETIC-RAW-HTTP-BODY</html>')
    else:
        raise AssertionError('Unexpected endpoint')
    return io.BytesIO(json.dumps(data).encode())
urllib.request.urlopen=fetch
import sys
source=sys.stdin.read()
sys.argv=['-']+sys.argv[1:]
exec(compile(source,'synthetic trace heredoc','exec'),{})
''')
    python=bin_dir/'python3'
    python.write_text(f'#!/bin/sh\nif [ "$1" = "-" ]; then shift; exec {shlex.quote(sys.executable)} {shlex.quote(str(runner))} "$@"; fi\nexec {shlex.quote(sys.executable)} "$@"\n')
    python.chmod(0o755)
    env=os.environ.copy();env.update(PATH=str(bin_dir)+os.pathsep+env['PATH'],PYTHONPATH="",
                                  PYTHONDONTWRITEBYTECODE='1',HOME=str(tmp_path))
    args=['bash',str(SCRIPT),'--install-dir',str(install),'--log-dir',str(logs),'--output-dir',str(out)]
    return args,env,out


def test_full_standard_trace_no_raw_ids_or_timing_bodies(fixture):
    args,env,out=fixture
    p=subprocess.run(args,env=env,capture_output=True,text=True,timeout=20)
    assert p.returncode==0,p.stderr
    latest=out/'zec_trace_latest.txt'; regular=next(f for f in out.glob('zec_trace_*.txt') if f!=latest)
    assert regular.read_bytes()==latest.read_bytes()
    assert stat.S_IMODE(regular.stat().st_mode)==stat.S_IMODE(latest.stat().st_mode)==0o600
    text=latest.read_text()
    for marker in ('SYNTHETIC-HEAD-PRIVATE','SYNTHETIC-PACK-PRIVATE','SYNTHETIC-PASSWORD-PRIVATE',
                   'SYNTHETIC-PASSWD-PRIVATE','SYNTHETIC-USER-PRIVATE','SYNTHETIC-UNSEEN-PRIVATE','SYNTHETIC-RAW-PAYLOAD','SYNTHETIC-RAW-HTTP-BODY'):
        assert marker not in text,marker
    assert 'first_bytes: <redacted>' in text and 'http=200' in text
    assert 'REQUEST_FAILED: INVALID_DIAGNOSTIC_JSON' in text
    ready=json.loads(text.split('===== HTTP / READY =====\n',1)[1].split('\n===== ',1)[0])
    data=json.loads(text.split('===== HTTP / STATUS =====\n',1)[1].split('\n===== ',1)[0])
    alias=ready['pack_sn'];assert alias in data['zendure_pack_property_observations']
    assert data['zendure_battery_details'][0]['pack_sn']==alias
    assert ready['battery_soc']==0 and ready['soc_valid'] is False
    assert data['zendure_mqtt_recovery']['stable'] is True
    assert data['zendure_mqtt_current_evidence'] is None
    assert not list(out.glob('.zec_trace_work.*'))


def test_private_opt_in_does_not_replace_standard_latest(fixture):
    args,env,out=fixture
    latest=out/'zec_trace_latest.txt';latest.write_text('prior sanitized trace')
    result=subprocess.run(args+['--include-sensitive'],env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr
    private=next(out.glob('zec_trace_sensitive_*.txt'))
    assert stat.S_IMODE(private.stat().st_mode)==0o600
    text=private.read_text();assert 'PRIVATE_SENSITIVE_CAPTURE' in text
    assert 'SYNTHETIC-PACK-PRIVATE' in text and 'SYNTHETIC-PASSWORD-PRIVATE' in text
    data=json.loads(text.split('===== HTTP / STATUS =====\n',1)[1].split('\n===== ',1)[0])
    assert data['zendure_mqtt_recovery']['stable'] is True
    assert data['zendure_mqtt_current_evidence'] is None
    assert 'SYNTHETIC-PACK-PRIVATE' in data['zendure_pack_property_observations']
    assert data['passwd']=='SYNTHETIC-PASSWD-PRIVATE'
    assert 'SYNTHETIC-RAW-HTTP-BODY' not in text
    assert latest.read_text()=='prior sanitized trace'
    assert not list(out.glob('.zec_trace_work.*'))


def test_failed_redaction_publishes_no_trace(fixture):
    args,env,out=fixture;env['SYNTHETIC_INVALID_LOG']='1'
    result=subprocess.run(args,env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode!=0
    assert 'no trace published' in result.stderr
    assert not list(out.iterdir())
