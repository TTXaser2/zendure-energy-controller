"""A7 compact release documentation gates; external canonical source stays authoritative."""
import hashlib
import json
from pathlib import Path
from tools.verify_arch_history import verify_current_ledger
from tools.verify_uml_release import check

LEDGER='ZEC-BL-CTRL-NIGHT-MINSOC-GRID-001\nZEC-BL-GRID-SMA-OBIS-001\nZEC-HIST-V18_2_0_CP1\nZEC-HIST-V18_2_0_CP2\n'

def test_external_ledger_exact_identity_and_complete_historical_ids(tmp_path):
    root=tmp_path/'package';(root/'docs').mkdir(parents=True);master=tmp_path/'05_ZEC_BACKLOG_AND_ROADMAP.md';master.write_text(LEDGER)
    snapshot=root/'docs/ZEC_Master_Backlog.md';snapshot.write_text(LEDGER)
    digest=hashlib.sha256(master.read_bytes()).hexdigest()
    assert verify_current_ledger(root,master,digest)==[]
    assert verify_current_ledger(root,None,None)==['EXTERNAL_CANONICAL_LEDGER_REQUIRED']
    assert verify_current_ledger(root,snapshot,digest)==['EXTERNAL_CANONICAL_LEDGER_NOT_INDEPENDENT']
    assert verify_current_ledger(root,master,'0'*64)==['EXTERNAL_CANONICAL_LEDGER_HASH_MISMATCH']
    snapshot.write_text(LEDGER.replace('ZEC-HIST-V18_2_0_CP2\n',''))
    assert verify_current_ledger(root,master,digest)==['LEDGER_IDS_DROPPED:ZEC-HIST-V18_2_0_CP2']


def test_current_uml_outer_ref_not_historical_asbuilt(tmp_path):
    root=tmp_path;u=root/'docs/architecture/uml';u.mkdir(parents=True)
    (root/'version.py').write_text('APP_VERSION_LABEL="V18.3.0"\nAPP_BUILD_ID="v18.3.0-20261127"\n')
    (u/'manifest.json').write_text(json.dumps({'release':'V18.3.0','build_id':'v18.3.0-20261127','schema':'ZEC_UML_ATLAS_V1','diagrams':[]}))
    (root/'README.md').write_text('docs/architecture/uml/INDEX.md')
    (root/'docs/INDEX.md').write_text('architecture/uml/INDEX.md')
    (root/'docs/architecture/README.md').write_text('uml/INDEX.md')
    (root/'docs/architecture/ZEC_V18_3_0_As_Built.md').write_text('uml/INDEX.md')
    errors=check(root,require_manual=False,verify_dot=False)['errors']
    assert not any(x.startswith('OUTER_REFERENCE_MISSING:') for x in errors)
    (root/'docs/architecture/ZEC_V18_3_0_As_Built.md').unlink()
    (root/'docs/architecture/ZEC_V17_1_3_As_Built.md').write_text('uml/INDEX.md')
    assert 'OUTER_REFERENCE_MISSING:docs/architecture/ZEC_V18_3_0_As_Built.md' in check(root,require_manual=False,verify_dot=False)['errors']
    (root/'version.py').write_text('APP_VERSION_LABEL="V18.2.0"\nAPP_BUILD_ID="v18.2.0-20261112"\n')
    assert not any(x.startswith('OUTER_REFERENCE_MISSING:') for x in check(root,require_manual=False,verify_dot=False)['errors'])
