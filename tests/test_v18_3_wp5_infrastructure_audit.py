# SPDX-License-Identifier: AGPL-3.0-or-later
"""INF-01/02: actual script/unit scope in isolated fixtures, no host service actions."""
from pathlib import Path
import os
import re
import subprocess
import pytest
from tools import deployment_contract as dc

ROOT=Path(__file__).resolve().parents[1]
INSTALLER=(ROOT/'tools/install_zendure_controller.sh').read_text()
UNITS={'zendure-controller.service','zendure-replay.service','zendure-status-preview.service'}


def helper(name):
    return re.search(r'^'+name+r'\(\) \{\n.*?^\}',INSTALLER,re.M|re.S).group()


def test_unit_restart_scope_and_direct_installer_actions():
    for path in sorted((ROOT/'systemd').glob('*.service')):
        source=path.read_text()
        # No service-lifecycle propagation to an external broker or package daemon.
        for key in ('Wants','Requires','Requisite','BindsTo','PartOf','Conflicts','PropagatesStopTo','StopPropagatedFrom','Upholds','OnFailure','OnSuccess'):
            for value in re.findall(r'^'+key+r'=(.*)$',source,re.M):
                assert key=='Wants' and value=='network-online.target'
        assert not re.search(r'(?i)mosquitto|broker\.service',source)
        assert len(re.findall(r'^ExecStart=',source,re.M))==1
        assert not re.search(r'^Exec(?:Stop|Reload|StartPre|StartPost)=',source,re.M)
    restart=(ROOT/'systemd/zendure-controller-restart').read_text()
    assert [x.strip() for x in restart.splitlines() if x.strip() and not x.startswith('#')]==['set -euo pipefail','/bin/systemctl restart zendure-controller.service']
    for line in INSTALLER.splitlines():
        if line.lstrip().startswith('#') or 'systemctl ' not in line:continue
        assert not re.search(r'(?i)mosquitto|broker\.service|restart .*\*',line)
        # Every direct lifecycle operation is a known ZEC unit, except reload.
        if re.search(r'systemctl (?:start|stop|restart|enable|disable) ',line):
            units=set(re.findall(r'[\w-]+\.service',line))
            if not units:
                assert line.strip() in {'sudo systemctl stop "$unit" || return 1', 'sudo systemctl disable --now "$unit" || return 1'}
                owner = "stop_update_services" if " stop " in line else "rollback_fresh"
                assert line in helper(owner) and INSTALLER.count(line.strip()) == 1
                loop = re.search(r"for unit in (.*?)\; do", helper(owner))
                assert loop and set(loop.group(1).split()) == (UNITS - {"zendure-controller.service"} if owner == "stop_update_services" else UNITS) <= UNITS
            units=set(re.findall(r'[\w-]+\.service',line))
            if not units:
                assert line.strip() in {'sudo systemctl stop "$unit" || return 1', 'sudo systemctl disable --now "$unit" || return 1'}
                owner = "stop_update_services" if " stop " in line else "rollback_fresh"
                assert line in helper(owner) and INSTALLER.count(line.strip()) == 1
                loop = re.search(r"for unit in (.*?)\; do", helper(owner))
                assert loop and set(loop.group(1).split()) == (UNITS - {"zendure-controller.service"} if owner == "stop_update_services" else UNITS)


@pytest.mark.parametrize('mode',['rollback_update','rollback_fresh','restore_previous_services'])
def test_actual_rollback_service_helpers_use_only_zec_units(tmp_path,mode):
    log=tmp_path/'commands'; backup=tmp_path/'backup.tar.gz'; backup.write_text('fixture only')
    # All sudo actions are captured (including rm/tar), never executed.
    script='''set -eu
sudo() { printf '%s\\n' "$*" >> "$TRACE"; }
systemctl() { [ "$1" = is-active ] && [ "$2" = --quiet ]; }
zec_verify_stopped_unit() { :; }
zec_acquire_stopped_owner_lock() { :; }
zec_release_stopped_owner_lock() { :; }
zec_command_history_absent() { :; }
zec_restore_installation_tree() { printf 'restore_tree %s\\n' "$*" >> "$TRACE"; }
zec_restore_root_artifacts() { printf 'restore_root %s\\n' "$*" >> "$TRACE"; }
ROOT_ARTIFACTS=(/fixture/zec.service)
CONTROLLER_WAS_ACTIVE=1
REPLAY_WAS_ACTIVE=1
PREVIEW_WAS_ACTIVE=0
BACKUP_CREATED=1
UPDATE_TREE_MUTATED=1
BACKUP_SHA256=fixture-sha
BACKUP_SIZE=12
ROOT_ARTIFACTS_BACKED_UP=1
'''+ '\n'.join(helper(n) for n in ('restore_previous_services','stop_update_services','rollback_safety_hold','rollback_update','rollback_fresh'))+'\n'+mode+'\n'
    env=dict(os.environ,TRACE=str(log),BACKUP=str(backup),TARGET=str(tmp_path/'target'),ROOT_ARTIFACT_BACKUP=str(tmp_path/'root-backup'))
    p=subprocess.run(['bash'],input=script,text=True,capture_output=True,env=env,timeout=10)
    assert p.returncode==0,p.stderr
    lines=log.read_text().splitlines(); lifecycle=[x for x in lines if x.startswith('systemctl ')]
    assert lifecycle
    for x in lifecycle:
        if x=='systemctl daemon-reload':continue
        found=set(re.findall(r'[\w-]+\.service',x));assert found and found<=UNITS
    if mode=='rollback_update':
        assert lifecycle[:3]==['systemctl stop '+u for u in ('zendure-controller.service','zendure-replay.service','zendure-status-preview.service')]
        assert lifecycle[3]=='systemctl daemon-reload'
        assert lifecycle[-2:]==['systemctl start zendure-controller.service','systemctl start zendure-replay.service']
        assert f'restore_tree {tmp_path / "target"} {backup} fixture-sha 12' in lines
        assert lines.index(lifecycle[2]) < next(i for i,x in enumerate(lines) if x.startswith('restore_tree ')) < lines.index(lifecycle[3])
    elif mode=='rollback_fresh':
        assert lifecycle==['systemctl disable --now '+u for u in ('zendure-controller.service','zendure-replay.service','zendure-status-preview.service')]+['systemctl daemon-reload']
    else:assert lifecycle==['systemctl start zendure-controller.service','systemctl start zendure-replay.service']


def test_dependency_preflight_prints_hint_never_runs_apt(tmp_path):
    # Actual dependency contract: missing modules -> user-visible suggestion only.
    matrix=dc.dependency_matrix(tool_lookup=lambda n: True,module_lookup=lambda l,m: False)
    assert not matrix['ok'] and matrix['install_hint'].startswith('sudo apt update && sudo apt install -y ')
    assert 'mosquitto' not in matrix['install_hint']
    # Execute the actual helper against real deployment_contract.py, with an
    # isolated module-lookup environment stub (no actual apt/service writes).
    import json
    stage=tmp_path/'stage'; stage.mkdir(); (stage/'tools').mkdir(); trace=tmp_path/'commands'
    (stage/'tools/deployment_contract.py').write_text('import json\nprint('+repr(json.dumps(matrix))+')\n')
    script='''set -eu
require_basic_contract() { :; }
sudo() { printf '%s\\n' "$*" >> "$TRACE"; return 99; }
apt() { printf '%s\\n' "$*" >> "$TRACE"; return 99; }
apt-get() { printf '%s\\n' "$*" >> "$TRACE"; return 99; }
'''+helper('system_dependency_preflight')+'\nsystem_dependency_preflight\n'
    env=dict(os.environ,STAGE_BASE=str(stage),STAGED_ROOT=str(stage),TRACE=str(trace))
    p=subprocess.run(['bash'],input=script,text=True,capture_output=True,env=env,timeout=10)
    assert p.returncode!=0 and not trace.exists()
    assert matrix['install_hint'] in p.stdout
