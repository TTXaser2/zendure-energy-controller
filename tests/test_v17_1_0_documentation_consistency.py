"""The generic release entrypoints and architecture match the current candidate."""
import hashlib
from tools.verify_arch_history import validate
from version import APP_VERSION, APP_VERSION_LABEL, APP_BUILD_ID
from tests.test_v18_3_wp5_development_identity import ROOT, EXPECTED


def test_release_readme_and_installer_guide_match_current_version():
    readme=(ROOT/'README.md').read_text(encoding='utf-8')
    guide=(ROOT/'README_INSTALLATION.md').read_bytes()
    assert (APP_VERSION, APP_VERSION_LABEL, APP_BUILD_ID) == (EXPECTED['version'], EXPECTED['label'], EXPECTED['build_id'])
    assert APP_VERSION_LABEL in readme and APP_BUILD_ID in readme
    tag=EXPECTED['label'].replace('.', '_')
    assert guide==(ROOT/f'README_INSTALLATION_{tag}.md').read_bytes()
    assert APP_BUILD_ID.encode() in guide
    from tools.release_notes_contract import installer_contract
    version_arg = 'v' + EXPECTED['version'].replace('.', '_')
    source = (ROOT / 'tools/install_zendure_controller.sh').read_text()
    assert installer_contract(source)['EXPECTED_VERSION_ARG'] == version_arg
    if EXPECTED['stage'] == 'HELD':
        assert b'RELEASE_HOLD' in guide and b'Exit 78' in guide
        assert b'Keine Installationsfreigabe' in guide
        assert (EXPECTED['hold_key'] + '=1\n') in source
    else:
        assert EXPECTED['stage'] == 'FINAL'
        assert version_arg.encode() in guide
        assert (EXPECTED['hold_key'] + '=0\n') in source


def test_release_architecture_documentation_gate(tmp_path):
    assert 'EXTERNAL_CANONICAL_LEDGER_REQUIRED' in validate(ROOT)['errors']
    # Independent minimal fixture only. Real canonical ledger is checked at freeze.
    master=tmp_path/'canonical.md'
    master.write_text('ZEC-BL-CTRL-NIGHT-MINSOC-GRID-001\nZEC-BL-GRID-SMA-OBIS-001\nZEC-HIST-BASE-001\n')
    result=validate(ROOT, master_ledger=master, ledger_sha256=hashlib.sha256(master.read_bytes()).hexdigest())
    assert result['ok'] and result['gate']=='PASS', result
