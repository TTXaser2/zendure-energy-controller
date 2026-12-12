#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""GH5: render German notes for the exact registered and field-reviewed release.

Uses the existing delivery and Bash contracts. Review bytes and source identity
are checked, not the authenticity of approval or the truth of reviewed prose.
No network, package execution, publication or implicit release authorization.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import urllib.parse
import zipfile

from tools import delivery_identity_gate as delivery
from tools import publication_asset_contract as assets
from tools.package_composition import safe_path, check_paths, canonical_json
from tools.publication_tree_contract import blob_identity, require
from tools.release_notes_contract import installer_contract, render_install_block

SCHEMA = 'ZEC_RELEASE_NOTES_REVIEW_V1'
MAX_REVIEW = 1024 * 1024
MAX_FIELD = 16 * 1024 * 1024
SECTIONS = ('description', 'supported_systems', 'changes', 'hardware_requirements',
            'software_requirements', 'migration_and_limits', 'field_summary')
DOCUMENTS = ('README_INSTALLATION.md', 'docs/Zendure_Energy_Controller_Handbuch.pdf',
             'docs/ZEC_Technisches_Datenblatt.pdf', 'docs/ZEC_Technisches_Datenblatt.docx')


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _pinned_json(path, pin, maximum):
    require(assets._valid_sha(pin), 'NOTES_PIN_REQUIRED')
    path = Path(path)
    ident = blob_identity(path)
    require(0 < ident['size'] <= maximum and ident['sha256'] == pin, 'NOTES_INPUT_IDENTITY_MISMATCH')
    with path.open('rb') as f:
        raw = f.read(maximum + 1)
    require(len(raw) == ident['size'] and _sha(raw) == pin, 'NOTES_INPUT_READ_DRIFT')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=delivery.unique_object)


def _text(value):
    # The reviewed input is plain text, not executable Markdown or arbitrary
    # links. Only the renderer emits links, headings and shell blocks.
    require(isinstance(value, str) and value == value.strip() and 0 < len(value) <= 4000
            and all(c.isprintable() for c in value) and not re.search(
                r'\{\{|\}\}|\$\{|<|>|`|https?://|\b(?:TODO|TBD|PLACEHOLDER|PLATZHALTER)\b', value, re.I),
            'NOTES_REVIEW_TEXT_INVALID')
    return re.sub(r'([\\*_\[\]#|~!])', r'\\\1', value)


def _paragraphs(rows):
    require(isinstance(rows, list) and 1 <= len(rows) <= 80, 'NOTES_REQUIRED_SECTION_EMPTY')
    return '\n'.join('- ' + _text(row) for row in rows)


def _public_file(root, rel, *, sha=None, size=None):
    safe_path(rel)
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), 'NOTES_PUBLIC_ROOT_INVALID')
    path = root / rel
    for p in path.parents:
        if p == root:
            break
        require(stat.S_ISDIR(p.lstat().st_mode), 'NOTES_PUBLIC_PATH_SYMLINK')
    ident = blob_identity(path)
    require(ident['size'] > 0 and (sha is None or ident['sha256'] == sha)
            and (size is None or ident['size'] == size), 'NOTES_PUBLIC_FILE_DRIFT')
    return ident


def _field_summary(report, record):
    version, build = record['version'], record['build_id']
    require(isinstance(report, dict) and report.get('format') ==
            'ZEC_V' + version.replace('.', '_') + '_FIELD_ACCEPTANCE_V1'
            and report.get('release') == dict(version=version, label='V'+version, build_id=build),
            'NOTES_FIELD_RELEASE_IDENTITY_MISMATCH')
    require(report.get('status') == 'PASS' and type(report.get('failure_count')) is int
            and report['failure_count'] == 0 and type(report.get('warning_count')) is int
            and report['warning_count'] >= 0, 'NOTES_FIELD_NOT_ACCEPTED')
    require(all(type(report.get(k)) is int and report[k] == 0 for k in
                ('commands_published_by_this_tool', 'configuration_mutations_by_this_tool'))
            and report.get('rollback_execution_by_this_tool') is False, 'NOTES_FIELD_TOOL_MUTATIONS')
    rows = report.get('checks')
    require(isinstance(rows, list) and 0 < len(rows) <= 2000, 'NOTES_FIELD_CHECKS_INVALID')
    by_id = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'] not in by_id
                and row.get('status') in ('PASS', 'WARN'), 'NOTES_FIELD_CHECK_INVALID')
        by_id[row['id']] = row
    require(sum(row['status']=='WARN' for row in rows) == report['warning_count'], 'NOTES_FIELD_WARNING_COUNT_DRIFT')
    needed = ('release_identity', 'release_datasheet', 'regular_release_readiness')
    phase = report.get('phase')
    require(phase in (None, 'normal', 'first-install'), 'NOTES_FIELD_PHASE_INVALID')
    needed += (('health_first_install', 'install_report_first_install', 'first_install_runtime', 'first_install_bootstrap') if phase == 'first-install'
               else ('health', 'controller_readiness_acceptance', 'install_report', 'rollback_backup_integrity'))
    require(all(by_id.get(k, {}).get('status') == 'PASS' for k in needed), 'NOTES_FIELD_REQUIRED_CHECK_MISSING')
    readiness = by_id['regular_release_readiness'].get('readiness')
    require(isinstance(readiness, dict) and readiness.get('gate') == 'ELIGIBLE_FOR_FIELD_TEST'
            and readiness.get('candidate') == dict(version=version, build_id=build)
            and readiness.get('released_package_sha256') == record['installer_sha256']
            and readiness.get('external_contract_sha256') == record['external_contract_sha256'],
            'NOTES_FIELD_PACKAGE_IDENTITY_MISMATCH')
    # Current regular field tool cannot prove these physical effects. A future
    # schema must explicitly define them instead of silently turning them green.
    require(report.get('physical_care_effect') == 'NOT_EVALUABLE'
            and report.get('physical_manufacturer_calibration') == 'NOT_EVALUABLE',
            'NOTES_FIELD_EFFECT_SCHEMA_UNSUPPORTED')
    return dict(status='PASS_WITH_WARNINGS' if report['warning_count'] else 'PASS',
                warnings=report['warning_count'], checks=len(rows), phase=phase or 'normal',
                physical_care_effect='NOT_EVALUABLE', physical_manufacturer_calibration='NOT_EVALUABLE')


def render_release_notes(*, archive, contract_path, contract_sha256, register_path, register_sha256,
                         version, build_id, review_path, review_sha256, field_path, field_sha256,
                         public_root, asset_root):
    """Return exact Markdown bytes and a bounded identity report, no publication PASS."""
    identity = delivery.verify_delivery(archive=archive, contract_path=contract_path,
              contract_sha256=contract_sha256, register_path=register_path, register_sha256=register_sha256,
              version=version, build_id=build_id, intent='retry')
    require(identity['gate'] == 'PASS' and identity['decision'] == 'EXACT_RETRY', 'NOTES_REGISTERED_RELEASE_REQUIRED')
    record = identity['record']; archive = Path(archive); tag = 'v'+version
    review = _pinned_json(review_path, review_sha256, MAX_REVIEW)
    require(isinstance(review, dict) and set(review) == set(SECTIONS) | {
        'schema','record','repository','title','release_date','field_report_sha256','manual_version','screenshots'},
        'NOTES_REVIEW_SCHEMA')
    require(review['schema'] == SCHEMA and review['record'] == record
            and review['field_report_sha256'] == field_sha256, 'NOTES_REVIEW_BINDING_DRIFT')
    repo = review['repository']
    require(isinstance(repo, str) and assets.REPO.fullmatch(repo) and repo.split('/')[1] not in {'.','..'}, 'NOTES_REPOSITORY_INVALID')
    require(isinstance(review['release_date'], str) and date.fromisoformat(review['release_date']).isoformat() == review['release_date'],
            'NOTES_DATE_INVALID')
    title = _text(review['title']); sections = {k:_paragraphs(review[k]) for k in SECTIONS}
    delivery.version_tuple(review['manual_version'])
    require(delivery.version_tuple(review['manual_version']) <= delivery.version_tuple(version), 'NOTES_MANUAL_VERSION_INVALID')
    field = _field_summary(_pinned_json(field_path, field_sha256, MAX_FIELD), record)
    asset_root = Path(asset_root)
    require(asset_root.is_dir() and not asset_root.is_symlink() and archive.resolve() == (asset_root/archive.name).resolve(),
            'NOTES_ASSET_ROOT_INVALID')
    sidecar = asset_root / (archive.name+'.sha256')
    expected_sidecar = (record['installer_sha256']+'  '+archive.name+'\n').encode('ascii')
    _public_file(asset_root, sidecar.name, sha=_sha(expected_sidecar), size=len(expected_sidecar))
    prefix='zendure_controller_v'+version.replace('.', '_')+'/'
    docs = {}
    with zipfile.ZipFile(archive) as z:
        # The existing delivery verifier has already checked exact member shape,
        # manifest, identity and build evidence. Bind links to those same bytes.
        def read(rel, cap):
            i=z.getinfo(prefix+rel)
            require(0 < i.file_size <= cap, 'NOTES_PACKAGE_MEMBER_SIZE_INVALID')
            return z.read(i)
        source = read('tools/install_zendure_controller.sh', 2*1024*1024).decode('utf-8')
        c = installer_contract(source)
        require(c['version'] == version and c['EXPECTED_TARGET_BUILD_ID'] == build_id, 'NOTES_INSTALLER_IDENTITY_DRIFT')
        for path in DOCUMENTS:
            i=z.getinfo(prefix+path)
            require(0 < i.file_size <= delivery.MAX_PACKAGE_BYTES, 'NOTES_DOCUMENT_EMPTY')
            h=hashlib.sha256()
            with z.open(i) as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
            docs[path]=_public_file(public_root,path,sha=h.hexdigest(),size=i.file_size)
        meta=json.loads(read('docs/ZEC_Technisches_Datenblatt.release.json', MAX_REVIEW), object_pairs_hook=delivery.unique_object)
        require(meta.get('release_version') == version and meta.get('release_label') == 'V'+version
                and meta.get('build_id') == build_id and meta.get('release_hold') is False
                and meta.get('pdf_sha256') == docs[DOCUMENTS[2]]['sha256']
                and meta.get('docx_sha256') == docs[DOCUMENTS[3]]['sha256'], 'NOTES_DATASHEET_IDENTITY_MISMATCH')
        evidence=json.loads(read('validation/V'+version.replace('.','_')+'_BUILD_EVIDENCE.json', MAX_REVIEW),
                            object_pairs_hook=delivery.unique_object)
        tests=evidence['full_regression']['tests']; subtests=evidence['full_regression']['subtests']
    screenshots = review['screenshots']
    require(isinstance(screenshots,list) and 3 <= len(screenshots) <= assets.MAX_ASSETS-3, 'NOTES_SCREENSHOT_INVENTORY_INVALID')
    image_rows=[]; roles=[]; slug=version.replace('.','_')
    for item in screenshots:
        require(isinstance(item,dict) and set(item)=={'role','name','caption','sha256','size'}, 'NOTES_SCREENSHOT_SCHEMA')
        role,name=item['role'],item['name']; roles.append(role)
        require(role in ('status','graph','settings','additional') and isinstance(name,str)
                and assets.NAME.fullmatch(name) and name.startswith('ZEC_V'+slug+'_') and name.endswith('.png')
                and assets._valid_sha(item['sha256']) and type(item['size']) is int and 24 <= item['size'] <= delivery.MAX_PACKAGE_BYTES,
                'NOTES_SCREENSHOT_IDENTITY_INVALID')
        path='docs/releases/'+tag+'/screenshots/'+name
        _public_file(public_root,path,sha=item['sha256'],size=item['size'])
        _public_file(asset_root,name,sha=item['sha256'],size=item['size'])
        with (asset_root/name).open('rb') as f:header=f.read(24)
        require(len(header)==24 and header[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                and all(0<x<=32768 for x in struct.unpack('>II',header[16:])), 'NOTES_SCREENSHOT_HEADER_INVALID')
        image_rows.append(dict(item,path=path,caption=_text(item['caption'])))
    require(all(roles.count(r)==1 for r in ('status','graph','settings')), 'NOTES_SCREENSHOT_REQUIRED_ROLES')
    check_paths([r['name'] for r in image_rows]); image_rows.sort(key=lambda r:({'status':0,'graph':1,'settings':2,'additional':3}[r['role']],r['name']))
    # No final link availability or visual review is inferred from local bytes.
    web='https://github.com/'+repo; download=web+'/releases/download/'+tag+'/'
    def doc_url(path):return web+'/blob/'+tag+'/'+urllib.parse.quote(path,safe='/')
    def png_url(path):return 'https://raw.githubusercontent.com/'+repo+'/'+tag+'/'+urllib.parse.quote(path,safe='/')
    def link(label,url):return '['+label+']('+url+')'
    notes_name='RELEASE_NOTES_V'+slug+'.md'
    fresh=render_install_block(source,repository=repo,package_sha256=record['installer_sha256'],fresh=True)
    update=render_install_block(source,repository=repo,package_sha256=record['installer_sha256'],fresh=False)
    manual_label=('Benutzerhandbuch V'+review['manual_version'] if review['manual_version']==version else
                  'Benutzerhandbuch V'+review['manual_version']+' (historische Referenz, kein aktuelles Bedienhandbuch)')
    lines=[f'# ZEC V{version} – {title}',f'Build: `{build_id}` · {review["release_date"]}',
        '## ZEC im Überblick',sections['description'],'## Unterstützte Anlagen und Messpfade',sections['supported_systems'],
        '## Neu in dieser Version',sections['changes'],'## Benutzeroberfläche',
        '![Statusübersicht mit SOC-Tagesgraph]('+png_url(image_rows[0]['path'])+')',image_rows[0]['caption']]
    lines += [link(r['caption'],png_url(r['path'])) for r in image_rows[1:]]
    lines += ['## Voraussetzungen und unterstützte Updatequellen','**Hardware und Infrastruktur**',sections['hardware_requirements'],
              '**Software und Dienste**',sections['software_requirements'],
              f'Unterstützte Updatequelle laut Installer: V{c["EXPECTED_SOURCE_VERSION"]}, Build `{c["EXPECTED_SOURCE_BUILD_ID"]}`.',
              '## Neuinstallation','Nur bei einer sauberen Neuinstallation verwenden.','```bash\n'+fresh+'```',
              '## Update','Nur für die oben genannte unterstützte Ausgangsversion.','```bash\n'+update+'```',
              '## Migration, bekannte Einschränkungen, Preflight, Backup und Rollback',sections['migration_and_limits'],
              'Der Installer führt seine eigene Vorprüfung aus. Beim unterstützten Update werden die vorgesehenen Sicherungs- und Rollbackpfade verwendet. Bei Fehlern nicht blind erneut installieren.',
              '## Abnahme',f'Technische Build-Evidenz: reguläre und strenge Regression jeweils {tests} Tests und {subtests} Subtests, PASS.',
              (f'Feldbericht zur Ersteinrichtung: {field["status"]}, {field["checks"]} Prüfungen, {field["warnings"]} Warnungen; keine Fehler. Kein Nachweis aktiver Regelung.'
               if field['phase']=='first-install' else
               f'Allgemeiner Feldbericht: {field["status"]}, {field["checks"]} Prüfungen, {field["warnings"]} Warnungen; keine Fehler.'),
              'Physische Battery-Care-Wirkung und Herstellerkalibrierung: nicht ausreichend beobachtet (NOT_EVALUABLE). Die allgemeine Feldabnahme ist kein physischer Wirkungsnachweis.',
              sections['field_summary'],'## Dokumentation',link('Installationsanleitung',doc_url(DOCUMENTS[0])),
              link(manual_label,doc_url(DOCUMENTS[1])),link('Technisches Datenblatt (PDF)',doc_url(DOCUMENTS[2])),
              link('Technisches Datenblatt (DOCX)',doc_url(DOCUMENTS[3])),
              '## Downloads',link('Installer-ZIP',download+archive.name),link('SHA256-Datei',download+sidecar.name),
              'Installer-SHA256: `'+record['installer_sha256']+'`',link('Release Notes (Markdown)',download+notes_name)]
    lines += [link(r['name'],download+r['name']) for r in image_rows]
    raw=('\n\n'.join(lines)+'\n').encode('utf-8')
    require(_pinned_json(review_path,review_sha256,MAX_REVIEW)==review
            and _field_summary(_pinned_json(field_path,field_sha256,MAX_FIELD),record)==field
            and blob_identity(archive)['sha256']==record['installer_sha256'], 'NOTES_FINAL_INPUT_DRIFT')
    # Preserve exact public document/screenshot identity at end of rendering.
    for path,ident in docs.items(): _public_file(public_root,path,sha=ident['sha256'],size=ident['size'])
    for row in image_rows:
        _public_file(public_root,row['path'],sha=row['sha256'],size=row['size'])
        _public_file(asset_root,row['name'],sha=row['sha256'],size=row['size'])
    _public_file(asset_root,sidecar.name,sha=_sha(expected_sidecar),size=len(expected_sidecar))
    report=dict(status='NOTES_BYTES_RENDERED',repository=repo,tag=tag,record=record,review_sha256=review_sha256,
                field_report_sha256=field_sha256,field=field,notes=dict(name=notes_name,role='notes',sha256=_sha(raw),size=len(raw)),
                document_identities=docs,screenshots=[{k:r[k] for k in ('name','path','sha256','size','role')} for r in image_rows],
                upstream_authority='PINNED_REVIEW_ONLY',visual_review='NOT_EVALUATED',public_links='NOT_EVALUATED',
                publication_gate='NOT_EVALUATED',remote_write_authorized=False)
    return raw,report


def assemble_asset_manifest(*, commit, tree, **inputs):
    """Produce the existing GH3 manifest format from reverified GH5 bytes.

    The supplied Git object IDs are the reviewed target, not a proof of remote
    state or authorization. The existing GH3 tree/readback/approval checks
    remain mandatory. No file discovery or implicit addition of assets.
    """
    require(all(isinstance(x,str) and assets.OID.fullmatch(x) for x in (commit,tree)),
            'NOTES_ASSET_TARGET_INVALID')
    raw, report = render_release_notes(**inputs)
    root = Path(inputs['asset_root']); record = report['record']
    archive = Path(inputs['archive']); sidecar = archive.name+'.sha256'
    expected_sidecar = (record['installer_sha256']+'  '+archive.name+'\n').encode('ascii')
    rows = [dict(name=archive.name,role='installer',sha256=record['installer_sha256'],size=record['installer_bytes']),
            dict(name=sidecar,role='sidecar',sha256=_sha(expected_sidecar),size=len(expected_sidecar)),
            report['notes']]
    rows.extend(dict(name=r['name'],role='screenshot',sha256=r['sha256'],size=r['size']) for r in report['screenshots'])
    check_paths([r['name'] for r in rows])
    for r in rows: assets._regular_identity(root/r['name'],r)
    # The previously materialized notes must equal this exact deterministic
    # rendering, not merely a caller-supplied digest in a renderer report.
    require((root/report['notes']['name']).read_bytes()==raw,'NOTES_RENDERED_BYTES_DRIFT')
    require(_sha(raw)==report['notes']['sha256'],'NOTES_RENDERED_HASH_DRIFT')
    return canonical_json(dict(schema=assets.SCHEMA,repository=report['repository'],commit=commit,
                               tree=tree,tag=report['tag'],record=record,notes_sha256=_sha(raw),assets=rows))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('archive','contract-path','contract-sha256','register-path','register-sha256','version','build-id',
              'review-path','review-sha256','field-path','field-sha256','public-root','asset-root'):
        p.add_argument('--'+n,required=True)
    p.add_argument('--manifest-only',action='store_true',help='emit candidate GH3 manifest for existing exact notes, no file writes')
    p.add_argument('--commit');p.add_argument('--tree')
    args=vars(p.parse_args()); manifest_only=args.pop('manifest_only'); commit=args.pop('commit');tree=args.pop('tree')
    try:
        if manifest_only:
            import sys
            sys.stdout.buffer.write(assemble_asset_manifest(commit=commit,tree=tree,**args));return 0
        require(commit is None and tree is None,'NOTES_MANIFEST_MODE_REQUIRED')
        raw,report=render_release_notes(**args)
        # Exclusive output: cannot silently replace an already approved asset.
        with (Path(args['asset_root'])/report['notes']['name']).open('xb') as f:f.write(raw)
        print(json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True));return 0
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile):
        print(json.dumps({'status':'NOTES_RENDER_HOLD','publication_gate':'NOT_EVALUATED','remote_write_authorized':False}));return 1


if __name__=='__main__':raise SystemExit(main())
