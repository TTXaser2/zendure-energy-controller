"""Current product datasheet contract, without historical fixed release labels."""
from pathlib import Path
import hashlib
import json
import shutil
from zipfile import ZipFile

import version
from tools.validate_release_datasheet import REQUIRED_TEXT, validate
from tools.verify_release_identity_readiness import check, shell_installer_identity

ROOT = Path(__file__).resolve().parents[1]
STEM = "ZEC_Technisches_Datenblatt"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fixture_docs(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    shutil.copyfile(ROOT / "version.py", tmp_path / "version.py")
    for ext in ("pdf", "docx", "release.json"):
        shutil.copyfile(ROOT / "docs" / f"{STEM}.{ext}", docs / f"{STEM}.{ext}")
    return docs

def test_current_runtime_installer_identity():
    assert version.APP_VERSION_LABEL == "V" + version.APP_VERSION
    assert version.APP_BUILD_ID.startswith("v" + version.APP_VERSION + "-")
    identity = shell_installer_identity(ROOT)
    assert identity["EXPECTED_TARGET_VERSION"] == version.APP_VERSION
    assert identity["EXPECTED_TARGET_BUILD_ID"] == version.APP_BUILD_ID
    assert identity["EXPECTED_SOURCE_VERSION"] != version.APP_VERSION

def test_current_datasheet_identity_paths_hashes_and_required_content():
    result = validate(ROOT)
    assert result["status"] == "PASS", result
    assert result["release_identities_in_docx"] == [version.APP_VERSION_LABEL]
    assert result["required_text_count"] == len(REQUIRED_TEXT) >= 8
    docs = ROOT / "docs"
    meta = json.loads((docs / f"{STEM}.release.json").read_text())
    assert (meta["release_version"], meta["release_label"], meta["build_id"]) == (version.APP_VERSION, version.APP_VERSION_LABEL, version.APP_BUILD_ID)
    for ext in ("pdf", "docx"):
        path = docs / f"{STEM}.{ext}"
        assert path.is_file() and path.stat().st_size > 0
        assert meta[f"{ext}_sha256"] == digest(path)

def test_tampered_pdf_rejected(tmp_path):
    docs = fixture_docs(tmp_path)
    with (docs / f"{STEM}.pdf").open("ab") as out:
        out.write(b"\n% changed\n")
    assert "METADATA_PDF_SHA256_MISMATCH" in validate(tmp_path)["errors"]

def test_stale_docx_with_refreshed_digest_rejected(tmp_path):
    docs = fixture_docs(tmp_path)
    docx = docs / f"{STEM}.docx"
    altered = docs / "altered.docx"
    stale = "V0.0.0" if version.APP_VERSION_LABEL != "V0.0.0" else "V0.0.1"
    with ZipFile(docx) as source, ZipFile(altered, "w") as target:
        for member in source.infolist():
            data = source.read(member)
            if member.filename.startswith("word/") and member.filename.endswith(".xml"):
                data = data.replace(version.APP_VERSION_LABEL.encode(), stale.encode())
            target.writestr(member, data)
    altered.replace(docx)
    metadata = docs / f"{STEM}.release.json"
    meta = json.loads(metadata.read_text())
    meta["docx_sha256"] = digest(docx)
    metadata.write_text(json.dumps(meta))
    result = validate(tmp_path)
    assert result["status"] == "FAIL"
    assert "DOCX_CURRENT_RELEASE_LABEL_MISSING" in result["errors"]
    assert "DOCX_STALE_RELEASE_IDENTITIES:" + stale in result["errors"]

def test_candidate_metadata_does_not_substitute_for_final_identity_evidence(tmp_path):
    fixture_docs(tmp_path)
    (tmp_path / "tools").mkdir()
    for rel in ("version.py", "tools/install_zendure_controller.sh"):
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    i = shell_installer_identity(ROOT)
    result = check(tmp_path, version=version.APP_VERSION, build_id=version.APP_BUILD_ID,
                   source_version=i["EXPECTED_SOURCE_VERSION"], source_build_id=i["EXPECTED_SOURCE_BUILD_ID"])
    assert result["gate"] == "FAIL" and not result["installable"]
    assert "SOURCE_MANIFEST_MISSING" in result["errors"]
    assert "BUILD_EVIDENCE_MISSING" in result["errors"]


def test_stale_metadata_or_missing_metadata_rejected(tmp_path):
    from tests import test_v18_3_wp5_development_identity as current
    docs = fixture_docs(tmp_path)
    path = docs / f"{STEM}.release.json"
    meta = json.loads(path.read_text())
    meta['release_version'] = current.EXPECTED['update_source_version']
    meta['release_label'] = 'V' + current.EXPECTED['update_source_version']
    meta['build_id'] = current.EXPECTED['update_source_build_id']
    path.write_text(json.dumps(meta))
    result = validate(tmp_path)
    assert result['status'] == 'FAIL'
    assert any(e.startswith('METADATA_RELEASE_VERSION_MISMATCH:') for e in result['errors'])
    path.unlink()
    assert 'MISSING:docs/ZEC_Technisches_Datenblatt.release.json' in validate(tmp_path)['errors']


def test_datasheet_metadata_never_claims_physical_field_pass():
    from tests import test_v18_3_wp5_development_identity as current
    meta = json.loads((ROOT / 'docs' / f'{STEM}.release.json').read_text())
    assert meta['field_acceptance'] == 'NOT_EVALUABLE_BEFORE_INSTALLATION'
    if current.EXPECTED['stage'] == 'HELD':
        assert meta['release_hold'] is True
