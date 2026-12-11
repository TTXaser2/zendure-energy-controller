"""Current UML and deployment safety; no previous release archive inputs."""
import json
import re
import subprocess
import sys
import stat
from pathlib import Path
import pytest
from tools.verify_uml_release import check
from tests.test_v18_3_wp5_uml_trace_gate import atlas
from tests.test_v18_3_wp5_development_identity import EXPECTED

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('fault', ['svg_bytes', 'missing_png', 'empty_traces', 'forged_hash', 'dot_hash'])
def test_current_uml_rejects_asset_and_trace_faults(atlas, fault):
    root, manifest, data = atlas
    d = next(x for x in data['diagrams'] if x['id'] == '23')
    u = manifest.parent
    if fault == 'svg_bytes':
        (u/d['rendered_svg']).write_text('<svg/>')
        expected = 'HASH_MISMATCH:23:rendered_svg'
    elif fault == 'missing_png':
        (u/d['rendered_png']).unlink()
        expected = 'MISSING_FILE:23:' + d['rendered_png']
    elif fault == 'empty_traces':
        d['source_symbols'] = []
        expected = 'NO_SOURCE_TRACE:23'
    elif fault == 'forged_hash':
        d['rendered_svg_sha256'] = 'a'*64
        expected = 'HASH_MISMATCH:23:rendered_svg'
    else:
        d['source_sha256'] = 'a'*64
        expected = 'HASH_MISMATCH:23:source'
    manifest.write_text(json.dumps(data))
    result = check(root, require_manual=False, verify_dot=False)
    assert result['technical_gate'] == 'FAIL' and result['gate'] == 'FAIL'
    assert expected in result['errors']


def test_current_uml_semantics_and_source_symbols():
    u = ROOT/'docs/architecture/uml'
    m = json.loads((u/'manifest.json').read_text())
    ids = {d['id']:d for d in m['diagrams']}
    assert set(ids) == {f'{n:02d}' for n in range(1,27)}
    for idx, terms in {'09': ('read-only', 'keine Care-Kausalität', 'Keine neue Command-Autorität'),
                       '21': ('1-s-Poll ≠ 1-Hz-Messung', 'kein Command'),
                       '23': ('Battery-Care-Evidenz','nicht Publish / Readback / Istleistung','keine Care-Kausalität')}.items():
        d=ids[idx]
        text=(u/d['source']).read_text()
        assert all(t in text for t in terms)
        if idx in ('09','23'):
            assert 'web_ui.py::graph_v1_battery_care_episodes' in d['source_symbols']


def test_current_uml_cli_is_technical_evidence_not_field_approval():
    p = subprocess.run([sys.executable,'-m','tools.verify_uml_release','--technical-only','--no-dot','--json'],
                       cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert p.returncode == 0, p.stderr + p.stdout
    result=json.loads(p.stdout)
    assert result['technical_gate']=='PASS' and result['release']==EXPECTED['label']
    assert not {'field_gate','installable','release_approval'}.intersection(result)


@pytest.mark.parametrize('path,mode', sorted(json.loads((ROOT/'tests/fixtures/current_required_executable_modes.json').read_text()).items()))
def test_current_executable_mode(path, mode):
    p=ROOT/path
    assert p.is_file() and not p.is_symlink()
    assert stat.S_IMODE(p.stat().st_mode)==int(mode,8)


def test_deferred_care_balance_remains_in_release_snapshot():
    text=(ROOT/'docs/ZEC_Master_Backlog.md').read_text()
    sections=re.findall(r'^### ZEC-BL-GRAPH-BATCARE-BALANCE-001(?:[ \t]+–[^\n]+)?[ \t]*\n([\s\S]*?)(?=^#{1,3} |\Z)', text,re.M)
    assert any('DEFERRED_STAGE_B' in s and 'NO_SOURCE_AUTHORIZATION' in s for s in sections)


def check_deployment_order(text):
    sequence=('\npackage_preflight\n','\nsystem_dependency_preflight\n','\nclassify_mode\n',
              '\nmode_specific_preflight\n','PREFLIGHT_RESULT=PASS','SAFE_TO_INSTALL=yes',
              'INSTALLATION_STARTED=1','sudo tar -czf "$BACKUP" zendure-controller',
              'BACKUP_CREATED=1','UPDATE_TREE_MUTATED=1','rsync -a --checksum --delete')
    positions=[text.index(token) for token in sequence]
    assert positions==sorted(positions)
    copy_pos=text.index('rsync -a --checksum --delete')
    early_verify=text.index('verify_manifest_at "$TARGET"',copy_pos)
    assert copy_pos < early_verify < text.index('python3 tools/migrate_config_to_current.py',copy_pos)
    assert early_verify < text.index('sudo install -o root -g root',copy_pos)
    package=text.split('package_preflight() {',1)[1].split('\n}',1)[0]
    for token in ('verify_manifest_at "$STAGED_ROOT"','verify_build_evidence_at "$STAGED_ROOT"',
                  'verify_release_tree_hygiene_at "$STAGED_ROOT"','verify_runtime_readiness_smoke "$STAGED_ROOT"'):
        assert token in package
    for token in ("--exclude 'config.json'", "--exclude 'config.json.last-good*'", "--exclude 'logs/'",
                  "--exclude 'config-states/'", "--exclude '*.sqlite3'", '"$BASHPID" != "$MAIN_BASHPID"',
                  'ROLLBACK_STARTED=1', "trap 'on_error $? $LINENO' ERR", "trap 'on_error $? $LINENO' EXIT",
                  'if [ "$INSTALL_MODE" = "CLEAN_FRESH_INSTALL" ] && [ "$FRESH_ASSERT" -ne 1 ]; then',
                  'if [ "$WEB_PORT_EXPLICIT" -eq 1 ] && [ "$INSTALL_MODE" != "CLEAN_FRESH_INSTALL" ]; then'):
        assert token in text


def test_current_deployment_order_and_preservation():
    text=(ROOT/'tools/install_zendure_controller.sh').read_text()
    check_deployment_order(text)
    for script in ('install_zendure_controller.sh','update_zendure_controller.sh','uninstall_zendure_controller.sh','root_artifact_transaction.sh'):
        p=subprocess.run(['bash','-n',str(ROOT/'tools'/script)],capture_output=True,timeout=6)
        assert p.returncode==0,p.stderr
    assert 'tools/regular_field_acceptance.py' in (ROOT/f'README_INSTALLATION_{EXPECTED["label"].replace(".","_")}.md').read_text()


@pytest.mark.parametrize('fault', ['backup','preflight','config','manifest'])
def test_current_deployment_order_rejects_missing_guard(fault):
    text=(ROOT/'tools/install_zendure_controller.sh').read_text()
    old={'backup':'sudo tar -czf "$BACKUP" zendure-controller','preflight':'\nmode_specific_preflight\n',
         'config':"--exclude 'config.json'",'manifest':'verify_manifest_at "$STAGED_ROOT"'}[fault]
    assert old in text
    with pytest.raises((AssertionError,ValueError)):
        check_deployment_order(text.replace(old,'# removed for negative fixture',1))
