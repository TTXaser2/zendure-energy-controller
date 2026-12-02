# SPDX-License-Identifier: AGPL-3.0-or-later
"""Current package hygiene and immutable source binding, isolated fixtures."""
import hashlib
import json
from pathlib import Path
import shutil
import pytest
from tools import deployment_contract as dc
from tools.validate_release_datasheet import validate
from tests.test_v18_3_wp5_datasheet_candidate import fixture_docs, STEM
from tests.test_v18_3_wp5_development_identity import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = EXPECTED['label'].replace('.', '_') + '_SOURCE_MANIFEST.sha256'


@pytest.mark.parametrize('name', ['logs/events.sqlite3', 'runtime.db', 'nested/store.sqlite'])
def test_runtime_database_never_accepted_as_release_input(tmp_path, name):
    (tmp_path/'version.py').write_text('fixture')
    path = tmp_path/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(b'fixture DB')
    assert not dc.release_tree_hygiene(root=tmp_path)['ok']
    assert not dc.build_source_manifest(root=tmp_path,manifest_name=MANIFEST)['ok']
    assert not (tmp_path/MANIFEST).exists()
    path.unlink()
    assert dc.build_source_manifest(root=tmp_path,manifest_name=MANIFEST)['ok']
    assert dc.verify_source_manifest(root=tmp_path,manifest_name=MANIFEST)['ok']


@pytest.mark.parametrize('rel',['README.md','battery_care_policy.py','tools/install_zendure_controller.sh'])
def test_current_manifest_rejects_unauthorized_source_change(tmp_path, rel):
    path = tmp_path/rel; path.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(ROOT/rel,path)
    assert dc.build_source_manifest(root=tmp_path,manifest_name=MANIFEST)['ok']
    path.write_bytes(path.read_bytes()+b'\n# unauthorized change\n')
    assert not dc.verify_source_manifest(root=tmp_path,manifest_name=MANIFEST)['ok']


def test_pdf_magic_required_even_with_matching_metadata_hash(tmp_path):
    docs=fixture_docs(tmp_path); pdf=docs/(STEM+'.pdf'); raw=pdf.read_bytes(); pdf.write_bytes(b'NOTPDF'+raw[6:])
    meta=docs/(STEM+'.release.json'); data=json.loads(meta.read_text()); data['pdf_sha256']=hashlib.sha256(pdf.read_bytes()).hexdigest(); meta.write_text(json.dumps(data))
    result=validate(tmp_path)
    assert result['status']=='FAIL' and 'PDF_INVALID_OR_IMPLAUSIBLY_SMALL' in result['errors']
