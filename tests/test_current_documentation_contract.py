"""Current documentation obligations, including known unresolved functional content."""
from tools.validate_release_datasheet import _docx_text, validate
from tools.verify_uml_release import check
from tests.test_v18_3_wp5_datasheet_candidate import ROOT, STEM, fixture_docs
from tests.test_v18_3_wp5_development_identity import EXPECTED
import shutil


def test_current_datasheet_semantic_limits():
    text = _docx_text(ROOT / 'docs' / (STEM + '.docx'))
    for term in ('Chart.js 4.6.1', 'Battery Care verstehen',
                 'Funktionsgrenzen und Datenqualität', 'PHYSICAL_POWER_OBSERVED'):
        assert term in text, term
    if EXPECTED['stage'] == 'HELD':
        # Current held datasheet explicitly identifies HOLD and requires a separately approved package.
        assert 'RELEASE_HOLD' in text
        assert 'Installation nur aus freigegebenem Paket.' in text


def test_current_datasheet_documents_free_overview():
    # Active supported graph view; canonical no-drop document contract.
    assert 'Freies Lagebild' in (ROOT / 'static/graph_v14_1.js').read_text()
    assert 'Freies Lagebild' in _docx_text(ROOT / 'docs' / (STEM + '.docx')), (
        'Current supported Freies Lagebild is missing from product datasheet; '
        'correct DOCX, regenerate PDF, review and bind current hashes before release.')


def test_current_docx_hash_tamper_rejected(tmp_path):
    docs = fixture_docs(tmp_path)
    with (docs / (STEM + '.docx')).open('ab') as fh:
        fh.write(b'changed bytes')
    assert 'METADATA_DOCX_SHA256_MISMATCH' in validate(tmp_path)['errors']


def test_current_uml_dot_rendering_and_source_binding():
    assert shutil.which('dot'), 'Required UML renderer unavailable'
    result = check(ROOT, require_manual=False, verify_dot=True)
    assert result['technical_gate'] == 'PASS', result
    assert not result['warnings'], result
    assert result['diagrams'] == 26
