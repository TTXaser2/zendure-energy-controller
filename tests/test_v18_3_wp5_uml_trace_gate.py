"""V18.3+ UML source trace fail-closed; older release semantics unchanged."""
import hashlib
import json
import shutil
from pathlib import Path
import pytest
from tools.verify_uml_release import check

ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture
def atlas(tmp_path):
    root=tmp_path/'pkg'
    shutil.copytree(ROOT/'docs/architecture/uml',root/'docs/architecture/uml')
    manifest=root/'docs/architecture/uml/manifest.json'
    m=json.loads(manifest.read_text())
    for d in m['diagrams']:
        for ref in d['source_symbols']:
            name=ref.split('::',1)[0];p=root/name
            if not p.exists():p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,p)
    from version import APP_VERSION_LABEL
    asbuilt = 'docs/architecture/ZEC_' + APP_VERSION_LABEL.replace('.', '_') + '_As_Built.md'
    for name in ('version.py','README.md','docs/INDEX.md','docs/architecture/README.md',asbuilt):
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,p)
    baseline = check(root,require_manual=False,verify_dot=False)
    assert baseline['gate']=='PASS', baseline['errors']
    return root,manifest,m

def result(root):return check(root,require_manual=False,verify_dot=False)

def test_referenced_source_byte_change_detected(atlas):
    root,_,_=atlas
    p=root/'manufacturer_soc_status.py';p.write_bytes(p.read_bytes()+b'\n# source change\n')
    assert 'TRACED_SOURCE_HASH_MISMATCH:26:manufacturer_soc_status.py' in result(root)['errors']

@pytest.mark.parametrize('alter',('missing','extra','invalid'))
def test_exact_hash_inventory(atlas,alter):
    root,p,m=atlas;d=m['diagrams'][-1];h=d['source_file_sha256'];key=next(iter(h))
    if alter=='missing':del h[key]
    elif alter=='extra':h['version.py']='0'*64
    else:h[key]='bogus'
    p.write_text(json.dumps(m));errors=result(root)['errors']
    assert ('SOURCE_HASH_INVENTORY_MISMATCH:26' in errors if alter!='invalid' else 'INVALID_SOURCE_HASH:26:'+key in errors)

def test_missing_new_sheet_fails(atlas):
    root,p,m=atlas;m['diagrams']=[d for d in m['diagrams'] if d['id']!='26'];p.write_text(json.dumps(m))
    assert 'DUPLICATE_OR_MISSING_HISTORIC_IDS' in result(root)['errors']

def test_unsafe_reference_rejected(atlas):
    root,p,m=atlas;m['diagrams'][-1]['source_symbols'].append('../outside.py');p.write_text(json.dumps(m))
    assert 'UNSAFE_TRACED_SOURCE:26:../outside.py' in result(root)['errors']

def test_review_requires_visual_and_nonhistorical(atlas):
    root,p,m=atlas
    m['review_gate']='MANUAL_SOURCE_REVIEW_PASS';m['status']='AS_BUILT_RELEASE_APPROVED'
    for d in m['diagrams']:d['diagram_semantic_status']='SOURCE_REVIEW_PASS';d['visual_review_status']='PASS'
    # Explicitly inject a historical-only sheet, independent of current atlas maturity.
    m['diagrams'][0]['status']='HISTORICAL_ONLY'
    p.write_text(json.dumps(m));assert check(root,verify_dot=False)['manual_gate']=='PENDING'
    for d in m['diagrams']:d['status']='REVIEWED_UNCHANGED'
    m['diagrams'][-1]['visual_review_status']='PENDING_NEW_RENDER';p.write_text(json.dumps(m))
    assert check(root,verify_dot=False)['manual_gate']=='PENDING'
    m['diagrams'][-1]['visual_review_status']='PASS';p.write_text(json.dumps(m))
    assert check(root,verify_dot=False)['gate']=='PASS'


def test_per_invocation_ast_cache(atlas,monkeypatch):
    import ast
    root,_,m=atlas
    real=ast.parse;calls=[]
    def spy(source,*args,**kwargs):
        calls.append(hashlib.sha256(source.encode('utf-8')).hexdigest())
        return real(source,*args,**kwargs)
    monkeypatch.setattr(ast,'parse',spy)
    paths={s.split('::',1)[0] for d in m['diagrams'] for s in d['source_symbols'] if '::' in s and s.split('::',1)[0].endswith('.py')}
    assert result(root)['gate']=='PASS'
    assert len(calls)==len(paths)
    calls.clear()
    p=root/'manufacturer_soc_status.py';p.write_bytes(p.read_bytes()+b'\n# changed after prior gate\n')
    assert 'TRACED_SOURCE_HASH_MISMATCH:26:manufacturer_soc_status.py' in result(root)['errors']
    assert len(calls)==len(paths)


def test_current_atlas_identity_and_review():
    from tests import test_v18_3_wp5_development_identity as current
    meta = json.loads((ROOT / 'docs/architecture/uml/manifest.json').read_text())
    assert meta['release'] == current.EXPECTED['label']
    assert meta['build_id'] == current.EXPECTED['build_id']
    tech = check(ROOT, require_manual=False, verify_dot=False)
    manual = check(ROOT, require_manual=True, verify_dot=False)
    assert tech['technical_gate'] == 'PASS', tech['errors']
    assert manual['manual_gate'] == 'PASS' and manual['gate'] == 'PASS', manual['errors']
    assert tech['diagrams'] == 26  # current V18.3.0 approved atlas inventory
    assert meta['separate_human_review_claimed'] is False
