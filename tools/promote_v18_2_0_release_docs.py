#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prepare actual V18.2.0 datasheet and 23-sheet UML for final manual review.

Source binding and render metadata are machine-checked, but this program
*never* grants release authorization, manual UML signoff or installer unlock.
Build-host tool only; no runtime dependency on python-docx or Graphviz.
"""
from __future__ import annotations
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
from docx import Document
from docx.shared import RGBColor
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from version import APP_VERSION,APP_VERSION_LABEL,APP_BUILD_ID
SOURCE=ROOT/'docs/releases/v18.2.0/datasheet_release_candidate/ZEC_Technisches_Datenblatt_V18_2_0_PRE_RELEASE_REVIEW.docx'
ATLAS=ROOT/'docs/releases/v18.2.0/uml_release_candidate'
TARGET=ROOT/'docs/architecture/uml'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def setpara(p,text):p.clear();p.add_run(text)

def datasheet():
    if not APP_BUILD_ID.startswith('v18.2.0-') or 'rc' in APP_BUILD_ID:raise ValueError('RELEASE_BUILD_ID_NOT_FINAL')
    doc=Document(SOURCE)
    setpara(doc.paragraphs[2],f'{APP_VERSION_LABEL} · {APP_BUILD_ID}')
    setpara(doc.paragraphs[3],'Lokale Steuerungs-, Analyse- und Diagnosesoftware')
    setpara(doc.paragraphs[4],'Der Zendure Energy Controller verbindet eine lokale Speicherregelung mit transparenter Live- und Historienanalyse, einer optionalen Primärspeicherquelle und nachvollziehbaren Schutz- und Messgrenzen.')
    setpara(doc.paragraphs[32],'Die historische Auswertung verändert keine Geräte-Kommandos und ersetzt keine gesonderte physische Feldmessung. Ohne gültige Messwerte oder lückenlose Quelle gibt die Oberfläche keinen positiven Wirkungsnachweis aus.')
    setpara(doc.sections[0].footer.paragraphs[0],f'ZEC  |  {APP_VERSION_LABEL} · {APP_BUILD_ID}')
    doc.sections[0].footer.paragraphs[0].runs[0].font.color.rgb=RGBColor(91,111,120)
    f=ROOT/'docs/ZEC_Technisches_Datenblatt.docx'; doc.save(f)
    lo=shutil.which('libreoffice') or shutil.which('soffice')
    if not lo:raise RuntimeError('LIBREOFFICE_BUILD_HOST_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='zec_v18_2_datasheet_') as tmp:
        p=subprocess.run([lo,'-env:UserInstallation=file://'+tmp+'/lo-profile','--headless','--convert-to','pdf','--outdir',tmp,str(f)],capture_output=True,timeout=90)
        if p.returncode:raise RuntimeError('PDF_RENDER:'+p.stderr.decode(errors='replace'))
        rendered=Path(tmp)/f.with_suffix('.pdf').name
        if not rendered.is_file() or rendered.stat().st_size<20000:raise RuntimeError('PDF_NOT_RENDERED')
        shutil.copy2(rendered,ROOT/'docs/ZEC_Technisches_Datenblatt.pdf')
    pdf=ROOT/'docs/ZEC_Technisches_Datenblatt.pdf'
    meta={'release_version':APP_VERSION,'release_label':APP_VERSION_LABEL,'build_id':APP_BUILD_ID,
          'document_status':'FINAL_CONTENT_RENDERED_MANUAL_REVIEW_PENDING',
          'docx_sha256':sha(f),'pdf_sha256':sha(pdf),
          'source_candidate':str(SOURCE.relative_to(ROOT)),
          'field_acceptance':'NOT_EVALUABLE_BEFORE_INSTALLATION'}
    (ROOT/'docs/ZEC_Technisches_Datenblatt.release.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    return meta

def uml():
    source=json.loads((ATLAS/'manifest.json').read_text())
    assert source['manual_review']=='PENDING' and len(source['diagrams'])==23
    for dirname in ('diagrams','rendered'):
        for f in (ATLAS/dirname).iterdir():
            if f.is_file():shutil.copy2(f,TARGET/dirname/f.name)
    docs=[('INDEX.md','INDEX.md'),('INDEX.html','INDEX.html'),('SOURCE_AND_VISUAL_REVIEW.md','SOURCE_AND_VISUAL_REVIEW.md')]
    for a,b in docs:
        text=(ATLAS/a).read_text()
        text=text.replace('V18.2.0 RC1','V18.2.0').replace('V18.2.0 (RC1)','V18.2.0')
        (TARGET/b).write_text(text)
    rows=[]
    for s in source['diagrams']:
        idx=s['id']
        kind='NEW' if idx=='23' else ('UPDATED' if idx in ('09','21') else 'REVIEWED_UNCHANGED')
        d={'id':idx,'name':s['name'],'status':kind,
           'reason':('Current V18.2.0 read-only Graph/Battery-Care consumer and evidence boundaries.' if idx in ('09','21','23') else 'Protected V18.1.1 control/source semantics unchanged; exact DOT/SVG/PNG bytes inherited.'),
           'source_symbols':[x['symbol'] for x in s['source_traces']],
           'source':s['source'],'rendered_svg':s['rendered_svg'],'rendered_png':s['rendered_png'],
           'diagram_semantic_status':'PENDING_MANUAL_REVIEW'}
        for k in ('source','rendered_svg','rendered_png'):
            p=TARGET/d[k]
            if sha(p)!=s[k+'_sha256']:raise ValueError('UML_CANDIDATE_SHA_MISMATCH:'+idx+':'+k)
            d[k+'_sha256']=sha(p)
        for trace in s['source_traces']:
            f=ROOT/trace['symbol'].split('::',1)[0]
            if not f.is_file() or sha(f)!=trace['sha256']:raise ValueError('UML_CURRENT_SOURCE_TRACE_MISMATCH:'+idx)
        rows.append(d)
    manifest={'schema':'ZEC_UML_ATLAS_V1','status':'AS_BUILT_RELEASE_REVIEW_PENDING',
              'review_gate':'MANUAL_SOURCE_REVIEW_PENDING','release':APP_VERSION_LABEL,'build_id':APP_BUILD_ID,
              'source_baseline_controller_sha256':sha(ROOT/'controller_logic.py'),
              'historical_origin':{'atlas_version':'V18.1.1','release':'V18.1.1','status':'INHERITED_SOURCE_CHECKED'},
              'diagrams':rows}
    (TARGET/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    (TARGET/'README.md').write_text(f'# ZEC UML Atlas – {APP_VERSION_LABEL}\n\n'
        '23 sourcegebundene DOT/SVG/PNG-Diagramme, davon 20 fachlich unveränderte, '
        'gegen den aktuellen Code geprüfte V18.1.1-Blätter und 09/21/23 mit neuer Graph-/Care-Semantik. '
        '**Manuelle Einzelbild-/Fachreview steht aus.** Dieses technische Quellenmanifest ist **keine** Installer-/Releasefreigabe.\n\n'
        'Offline-Index: [Atlas](INDEX.md). Controller/Command/Safety-Quellpfade bleiben unverändert.\n')
    (TARGET/'CHANGE_IMPACT.md').write_text('# V18.2.0 UML Impact\n\n'+''.join(
        f'- {d["id"]}: {d["status"]}; {d["reason"]}\n' for d in rows))
    (TARGET/'RELEASE_TRACEABILITY.md').write_text('# V18.2.0 UML Source Traceability\n\n'+''.join(
        f'- {d["id"]}: '+', '.join(d['source_symbols'])+'\n' for d in rows))
    (TARGET/'SOURCE_REVIEW_V18_2_0_20261112.md').write_text(
        '# V18.2.0 UML Review – technische Sourceprüfung\n\n'
        'Alle 23 manifestierten DOT/SVG/PNG-Assets und Source-Symbole wurden gegen den '
        'vorhandenen Entwicklungsbaum verifiziert. Die manuelle fachliche Freigabe bleibt '
        '`PENDING`, weil Quellhashes und ein Renderdurchlauf keine vollständige individuelle Bildfreigabe ersetzen.\n'
        'Einzelheiten und visuelle Grenzen sind in `docs/releases/v18.2.0/CP44_UML_CANDIDATE_TRACE_REVIEW_20261112.md` festgehalten.\n')
    return manifest

if __name__=='__main__':
 print(json.dumps({'datasheet':datasheet()['document_status'],
                   'uml':uml()['review_gate'],'installer':'STILL_HARD_RELEASE_HOLD'},ensure_ascii=False,indent=2))
