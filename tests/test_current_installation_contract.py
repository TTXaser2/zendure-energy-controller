"""Current release deployment contracts, independent of historical release archives."""
import re
from pathlib import Path
import version
from settings_registry import SCHEMA_VERSION, registry_contract_sha256
from tools import deployment_contract as dc
from tests.test_v18_3_wp5_development_identity import EXPECTED
ROOT=Path(__file__).resolve().parents[1]

def test_release_schema_and_registry_independent():
    assert not hasattr(version, 'CSV_SCHEMA')
    assert SCHEMA_VERSION and re.fullmatch('[0-9a-f]{64}', registry_contract_sha256())
    assert (version.APP_VERSION, version.APP_BUILD_ID)==(EXPECTED['version'], EXPECTED['build_id'])

def test_readiness_timeout_and_transitional_streak():
    text=(ROOT/'tools/install_zendure_controller.sh').read_text()
    for token in ('READY_DEADLINE=$((SECONDS + 90))','while [ "$SECONDS" -lt "$READY_DEADLINE" ]','TRANSITIONAL_STREAK=0','evaluate_installation_readiness.py','PYTHONWARNINGS="error::ResourceWarning"'):
        assert token in text

def test_shared_identity_parser_current_and_mismatched():
    path=ROOT/'version.py'
    assert dc.verify_release_identity(path,expected_version=EXPECTED['version'],expected_build=EXPECTED['build_id'])['ok']
    assert not dc.verify_release_identity(path,expected_version=EXPECTED['update_source_version'],expected_build=EXPECTED['update_source_build_id'])['ok']

def test_current_datasheet_is_required_by_installer():
    text=(ROOT/'tools/install_zendure_controller.sh').read_text()
    assert 'validate_release_datasheet.py' in text
    for suffix in ('.pdf','.docx','.release.json'):
        assert (ROOT/'docs'/('ZEC_Technisches_Datenblatt'+suffix)).is_file()
