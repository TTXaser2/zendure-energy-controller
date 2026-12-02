# SPDX-License-Identifier: AGPL-3.0-or-later
"""Independent A7 membership anchor: selection must not certify itself."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import pytest
from tools import package_composition as c, package_review_contract as r


def digest(data):
    return hashlib.sha256(c.canonical_json(data)).hexdigest()


def sample(tmp_path, final=False):
    root = tmp_path/'root'; root.mkdir()
    selected = ['version.py','tools/install_zendure_controller.sh','tools/deployment_contract.py',
                'runtime.py','static/vendor/chart.js','docs/architecture/uml/manifest.json','docs/datasheet.pdf']
    if final:
        selected += ['V18_3_0_SOURCE_MANIFEST.sha256','validation/V18_3_0_BUILD_EVIDENCE.json']
    for n in selected + ['docs/history/old.png','validation/old.log']:
        p = root/n; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('fixture '+n)
    inv = c.inventory(root)
    # Independent fixture review; not derived from the plan object under test.
    review = {'schema':1,'review_id':'fixture-review','scope':'FINAL_CANDIDATE' if final else 'QA_CANDIDATE',
              'version':'18.3.0','build':'fixture-v18.3.0','reference_sha256':'1'*64,
              'installer_files':{n:inv[n] for n in selected}}
    cl = {n:{'disposition':'INSTALLER' if n in selected else 'EVIDENCE','reason':'synthetic reviewed fixture'} for n in inv}
    plan = c.create_plan(root,version='18.3.0',build='fixture-v18.3.0',classification=cl,required=selected)
    return root, plan, review


def verify(root, plan, review, **kwargs):
    return r.verify_reviewed_plan(root,plan,review,expected_review_sha256=digest(review),**kwargs)


def test_independent_review_and_full_archive_set(tmp_path):
    root, plan, review = sample(tmp_path)
    assert verify(root,plan,review)['membership']=='PASS'
    out = tmp_path/'out'; out.mkdir()
    for cls in c.CLASSES: c.build_archive(root,out,plan,cls)
    index = c.build_index(out,plan)
    result = r.verify_reviewed_archive_set(root,out,plan,review,index,expected_review_sha256=digest(review),expected_index_sha256=digest(index))
    assert result['archive_integrity']=='VERIFIED_LOCAL_BYTES_ONLY' and result['release_gate']=='NOT_EVALUATED'
    (out/c.archive_name(plan,'evidence')).unlink()
    with pytest.raises((OSError,c.CompositionError)):
        r.verify_reviewed_archive_set(root,out,plan,review,index,expected_review_sha256=digest(review),expected_index_sha256=digest(index))


@pytest.mark.parametrize('path',['runtime.py','static/vendor/chart.js','docs/architecture/uml/manifest.json','docs/datasheet.pdf','tools/deployment_contract.py'])
def test_reclassified_required_file_even_with_consistent_self_generated_plan(tmp_path,path):
    root,plan,review=sample(tmp_path)
    plan['files'][path]['disposition']='EVIDENCE'; plan['required'].remove(path)
    c.validate_plan(plan)  # Previous self-consistent plan would have passed.
    with pytest.raises(c.CompositionError,match='REVIEW_MEMBERSHIP_MISMATCH'):
        verify(root,plan,review)


def test_history_in_installer_and_incomplete_required_list(tmp_path):
    root,plan,review=sample(tmp_path); bad=deepcopy(plan)
    bad['files']['docs/history/old.png']['disposition']='INSTALLER'
    bad['required'].append('docs/history/old.png'); c.validate_plan(bad)
    with pytest.raises(c.CompositionError,match='REVIEW_MEMBERSHIP_MISMATCH'):
        verify(root,bad,review)
    plan['required'].remove('runtime.py'); c.validate_plan(plan)
    with pytest.raises(c.CompositionError,match='REVIEW_REQUIRED_SET_MISMATCH'):
        verify(root,plan,review)


@pytest.mark.parametrize('mutation',['content','mode'])
def test_new_consistent_plan_does_not_authorize_unreviewed_bytes_or_mode(tmp_path,mutation):
    root,plan,review=sample(tmp_path); p=root/'runtime.py'
    if mutation=='content': p.write_text('changed')
    else: p.chmod(0o755)
    plan['files']['runtime.py'].update(c.inventory(root)['runtime.py'])
    c.check_tree(root,plan)
    with pytest.raises(c.CompositionError,match='REVIEW_FILE_IDENTITY_MISMATCH'):
        verify(root,plan,review)


def test_anchor_and_scope_cannot_be_silently_changed(tmp_path):
    root,plan,review=sample(tmp_path); h=digest(review)
    with pytest.raises(c.CompositionError,match='FINAL_REVIEW_REQUIRED'):
        verify(root,plan,review,require_final=True)
    review['scope']='FINAL_CANDIDATE'
    with pytest.raises(c.CompositionError,match='EXTERNAL_REVIEW_HASH_MISMATCH'):
        r.verify_reviewed_plan(root,plan,review,expected_review_sha256=h)
    with pytest.raises(c.CompositionError,match='REVIEW_MANDATORY_FILES_MISSING'):
        verify(root,plan,review,require_final=True)


def test_final_review_requires_both_generated_files_but_is_not_release_pass(tmp_path):
    root,plan,review=sample(tmp_path,final=True)
    assert verify(root,plan,review,require_final=True)['release_gate']=='NOT_EVALUATED'
    for name in ('V18_3_0_SOURCE_MANIFEST.sha256','validation/V18_3_0_BUILD_EVIDENCE.json'):
        bad=deepcopy(review); del bad['installer_files'][name]
        with pytest.raises(c.CompositionError,match='REVIEW_MANDATORY_FILES_MISSING'):
            verify(root,plan,bad,require_final=True)


def test_identity_mismatch_and_tree_drift(tmp_path):
    root,plan,review=sample(tmp_path); bad=deepcopy(plan); bad['build']='other-build'
    with pytest.raises(c.CompositionError,match='PLAN_REVIEW_IDENTITY_MISMATCH'):
        verify(root,bad,review)
    (root/'unclassified.txt').write_text('not in plan')
    with pytest.raises(c.CompositionError,match='TREE_BYTES_MODES_INVENTORY_MISMATCH'):
        verify(root,plan,review)
