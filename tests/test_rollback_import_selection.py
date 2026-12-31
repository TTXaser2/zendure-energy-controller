"""Explicit rescue imports cannot fall back to all existing log files."""
import pytest
from tools import import_measurements_to_db as importer


@pytest.mark.parametrize('selection', ['missing.csv', 'empty/*.csv', 'not_a_csv.txt'])
def test_explicit_miss_never_discovers_fallback(tmp_path, monkeypatch, selection):
    (tmp_path/'not_a_csv.txt').write_text('not CSV')
    (tmp_path/'unrelated.csv').write_text('existing historic data')
    def fail(*args):
        pytest.fail('must not enumerate fallback directories')
    monkeypatch.setattr(importer, '_candidate_log_dirs', fail)
    with pytest.raises(ValueError, match='Explizite CSV-Auswahl ohne Treffer'):
        importer.find_csv_files({}, str(tmp_path), [str(tmp_path/selection)], ('*.csv',))


def test_partial_explicit_match_rejected_before_reset_or_import(tmp_path, monkeypatch):
    valid = tmp_path/'valid.csv'; valid.write_text('header\n')
    db = tmp_path/'data.sqlite3'; db.write_bytes(b'protected original')
    config = tmp_path/'config.json';config.write_text('{}')
    def fail(*args, **kwargs):
        pytest.fail('must not call import or reset')
    monkeypatch.setattr(importer, 'import_files', fail)
    rc = importer.main(['--config',str(config),'--db-path',str(db),'--reset',str(valid),str(tmp_path/'missing.csv')])
    assert rc == 2 and db.read_bytes() == b'protected original'


def test_existing_explicit_files_and_glob_still_supported(tmp_path):
    selected = tmp_path/'selected.csv'; selected.write_text('header\n')
    other = tmp_path/'other.csv';other.write_text('other\n')
    assert importer.find_csv_files({},None,[str(selected),str(tmp_path/'sel*.csv')],('*.csv',)) == [selected]
