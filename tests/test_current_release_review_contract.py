"""Release-current review obligations; no historical package or Pi interaction."""
import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from unittest.mock import patch
import pytest
from tests.test_v18_3_wp5_development_identity import EXPECTED
from tests.test_current_uml_deployment_contract import check_deployment_order
from tools import regular_field_acceptance as field
from tools.fast_capture_field_analysis import describe_contract
ROOT=Path(__file__).resolve().parents[1]
INSTALLER=ROOT/'tools/install_zendure_controller.sh'

def check_hold_prefix(path):
    assert path.is_file() and not path.is_symlink()
    text=path.read_text()
    key=EXPECTED['hold_key']; flag='1' if EXPECTED['stage']=='HELD' else '0'
    start=text.index(key+'='+flag+'\n'); end=text.index('\nfi',start)+3
    # Allow only the current nonmutating setup, exact assignments and version rejection.
    lines=[x.strip() for x in text[:end].splitlines() if x.strip() and not x.lstrip().startswith('#')]
    assert lines[0]=='set -Eeuo pipefail'
    assert lines[1:4]==['SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"','PACKAGE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"','source "$SCRIPT_DIR/root_artifact_transaction.sh"']
    # Clear inherited owner-lock metadata before any lock acquisition.
    assert lines[4]=='unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID'
    i=lines.index('VERSION="${1:-}"'); assignment_keys={'EXPECTED_VERSION_ARG','EXPECTED_SOURCE_VERSION','EXPECTED_SOURCE_BUILD_ID','EXPECTED_TARGET_VERSION','EXPECTED_TARGET_BUILD_ID','SOURCE_MANIFEST','TARGET','BOOTSTRAP','DOWNLOAD_DIR','DEFAULT_WEB_PORT'}
    assert {x.split('=',1)[0] for x in lines[5:i]}==assignment_keys and len(lines[5:i])==len(assignment_keys)
    assert all(re.fullmatch(r'[A-Z_]+=(?:"[A-Za-z0-9_./${}-]+"|[0-9]+)',x) for x in lines[5:i])
    assert lines[i+1]=='[ "$VERSION" = "$EXPECTED_VERSION_ARG" ] || {'
    assert lines[i+2].startswith('echo "FEHLER: Aufruf: ') and lines[i+2].endswith(' >&2') and '`' not in lines[i+2] and '$(' not in lines[i+2]
    assert lines[i+3:i+6]==['exit 2','}','shift || true']
    assert lines[i+6:i+8]==[key+'='+flag,'if [ "$'+key+'" -eq 1 ]; then']
    assert lines[i+8].startswith('echo "RELEASE_HOLD:') and lines[i+8].endswith(' >&2') and '`' not in lines[i+8] and '$(' not in lines[i+8]
    assert lines[i+9:]==['exit 78','fi']
    assert text.index('mkdir -p "$DOWNLOAD_DIR"')>end

def test_current_hold_prefix_rejects_symlink(tmp_path):
    path=tmp_path/'installer';path.symlink_to(INSTALLER)
    with pytest.raises(AssertionError):check_hold_prefix(path)

@pytest.mark.parametrize('fault',['mutation','hold_flip','exit_removed','owner_fd_unset_removed','deployment_fd_unset_removed','deployment_txid_unset_removed'])
def test_current_hold_prefix_rejects_mutation(tmp_path,fault):
    check_hold_prefix(INSTALLER)
    path=tmp_path/'installer';text=INSTALLER.read_text();key=EXPECTED['hold_key'];flag='1' if EXPECTED['stage']=='HELD' else '0'
    old,new={'mutation':('shift || true','shift || true\ntouch /tmp/never-executed'), 'hold_flip':(key+'='+flag+'\n',key+'='+('0' if flag=='1' else '1')+'\n'),'exit_removed':('    exit 78','    :'), 'owner_fd_unset_removed':('unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID','unset ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID'), 'deployment_fd_unset_removed':('unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID','unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_TXID'), 'deployment_txid_unset_removed':('unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD ZEC_DEPLOYMENT_TXID','unset ZEC_STOPPED_OWNER_FD ZEC_DEPLOYMENT_FD')}[fault]
    # Existing file indents by two spaces; match token without indent.
    old=old.strip() if fault=='exit_removed' else old
    assert old in text
    path.write_text(text.replace(old,new,1))
    with pytest.raises((AssertionError,ValueError)):check_hold_prefix(path)

def check_additional_guard(text):
    check_deployment_order(text)
    # Rollback lifecycle inspection must precede mode classification and any mutation.
    lifecycle='python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json'
    assert text.index('\nsystem_dependency_preflight\n') < text.index(lifecycle) < text.index('\nclassify_mode\n')
    for token in ("--exclude 'logs/'", 'start_support_capture "pre_rollback" "RC_${code}_LINE_${line}"', 'if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then'):
        assert token in text
    assert 'zec_restore_root_artifacts "$ROOT_ARTIFACT_BACKUP" "${ROOT_ARTIFACTS[@]}" || return 1' in text

@pytest.mark.parametrize('fault',['logs','diagnostic','fresh','reorder','lifecycle_removed','lifecycle_late'])
def test_current_deployment_additional_guard_faults(fault):
    text=INSTALLER.read_text();check_additional_guard(text)
    old,new={'logs':("--exclude 'logs/'","--exclude 'other/'"),'diagnostic':('start_support_capture "pre_rollback" "RC_${code}_LINE_${line}"','echo no-diagnostic'),'fresh':('if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then','if false; then'),'reorder':('\npackage_preflight\nsystem_dependency_preflight\n','\nsystem_dependency_preflight\npackage_preflight\n'), 'lifecycle_removed':('python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json','echo no-lifecycle'), 'lifecycle_late':('python3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json\nclassify_mode\n','classify_mode\npython3 "$ZEC_DEPLOYMENT_TOOL" rollback-lifecycle --target "$TARGET" --record "$ZEC_DEPLOYMENT_RECORD" --json\n')}[fault]
    assert old in text
    with pytest.raises((AssertionError,ValueError)):check_additional_guard(text.replace(old,new,1))

def test_current_help_contract_declared_without_mutation():
    text=INSTALLER.read_text()
    assert all(token in text for token in ('--preflight-only','--fresh-install','--web-port'))
    if EXPECTED['stage']=='HELD':
        arg='v'+EXPECTED['version'].replace('.','_')
        p=subprocess.run(['bash',str(INSTALLER),arg,'--help'],capture_output=True,text=True,timeout=5)
        assert p.returncode==78 and 'RELEASE_HOLD' in p.stderr
    # Actual final help invocation belongs to the release package QA.

def test_current_contract_only_no_persistent_field_evidence(tmp_path):
    p=subprocess.run([sys.executable,str(ROOT/'tools/regular_field_acceptance.py'),'--version',EXPECTED['version'],'--build-id',EXPECTED['build_id'],'--external-contract',str(tmp_path/'missing.json'),'--external-contract-sha256','a'*64,'--contract-only','--output',str(tmp_path/'out.json')],cwd=tmp_path,capture_output=True,text=True,timeout=15)
    assert p.returncode==78,p.stderr
    result=json.loads(p.stdout)
    assert result['status']=='RELEASE_HOLD' and result['physical_care_effect']=='NOT_EVALUABLE'
    assert result['commands_published_by_this_tool']==result['configuration_mutations_by_this_tool']==0
    assert not result['rollback_execution_by_this_tool'] and not list(tmp_path.iterdir())

def test_both_field_phases_require_current_release_gate(tmp_path):
    tree=ast.parse((ROOT/'tools/regular_field_acceptance.py').read_text())
    for name in ('run_acceptance','run_first_install_acceptance'):
        fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
        calls=[x.func.id for x in ast.walk(fn) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name)]
        assert '_field_start' in calls and '_append_release_gate' in calls
    expect=field.ReleaseExpectation(EXPECTED['version'],EXPECTED['build_id'],tmp_path/'none.json','a'*64)
    with patch.object(field.ReleaseExpectation,'audit',return_value={'gate':'RELEASE_HOLD'}):
        checks=[];field._append_release_gate(checks,expect)
        assert checks[0]['status']=='FAIL' and checks[0]['detail']=='RELEASE_HOLD'

def test_fast_capture_legacy_versions_remain_supported():
    c=describe_contract();assert {'17.1.3','18.0.0','18.0.1','18.1.0','18.1.1',EXPECTED['version']}<=set(c['supported_controller_versions'])
    assert c['read_only'] and c['commands_published']==0 and c['configuration_mutations']==0

def test_current_readme_release_entrypoints():
    tag=EXPECTED['label'].replace('.','_');ver=EXPECTED['version']
    assert (ROOT/'README_INSTALLATION.md').read_bytes()==(ROOT/f'README_INSTALLATION_{tag}.md').read_bytes()
    for rel in ('README.md','docs/INDEX.md',f'docs/architecture/ZEC_{tag}_As_Built.md',f'docs/releases/v{ver}/RELEASE_INFO_{tag}.md',f'docs/releases/v{ver}/BUILD_VALIDATION_{tag}.md'):
        assert EXPECTED['label'] in (ROOT/rel).read_text(),rel

def test_current_diagnostic_ui_contract():
    from web_ui import _resource_health_view
    assert callable(_resource_health_view)
    source=(ROOT/'static/status_v2.js').read_text()
    assert all(x in source for x in ('gridDirection','setGridAppearance','gridDirectionText'))
    assert 'hold' in (ROOT/'web_ui.py').read_text().lower()
