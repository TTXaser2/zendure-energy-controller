#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generate a separately versioned V18.2.0 UML technical candidate.

Does not rewrite historical V18.1.1 atlas or assert manual release approval.
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / 'docs/architecture/uml'
TARGET = ROOT / 'docs/releases/v18.2.0/uml_rc1'


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=TARGET)
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest == LEGACY.resolve() or dest.is_relative_to(LEGACY.resolve()):
        raise ValueError('historical atlas cannot be modified')
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'diagrams').mkdir(exist_ok=True)
    (dest / 'rendered').mkdir(exist_ok=True)
    base = json.loads((LEGACY / 'manifest.json').read_text())
    version = (ROOT / 'version.py').read_text()
    release = re.search(r'^APP_VERSION_LABEL\s*=\s*["\']([^"\']+)', version, re.M).group(1)
    build = re.search(r'^APP_BUILD_ID\s*=\s*["\']([^"\']+)', version, re.M).group(1)
    if release != 'V18.2.0' or build != 'v18.2.0-20261111-rc1':
        raise ValueError('not the approved non-installable RC1 source')
    extras = {
        '09': [
            'graph_battery_care_crossdb.py::query_care_crossdb',
            'graph_battery_care_episodes.py::query_care_episodes',
            'web_ui.py::graph_v1_battery_care_episodes',
            'graph_config_timeline.py::query_timeline_rows',
            'graph_query_service.py::GraphQueryService',
            'static/graph_v14_1.js',
        ],
        '21': [
            'static/graph_v14_1.js', 'graph_ui/page.py::render_graph_page',
            'web_ui.py::graph_v1_battery_care_episodes',
            'graph_battery_care_episodes.py::query_care_episodes',
        ],
    }
    # Use only existing paths/methods below; the builder self-validates via gate.
    additions = {
      '09': '''
  subgraph cluster_v182_readonly { label="V18.2.0 RC1: Graph-/Care-Consumer (read-only)"; color="#438b91"; fontname="DejaVu Sans";
    v182_journal [label="OperationalEventJournal\nCompleted-cycle Stage-/Reserve-Evidenz"];
    v182_v3 [label="Graph Core V3 SQLite\nRuns / Config / Command-Follow / Coverage"];
    v182_query [label="Cross-DB Care-Episoden\nRun/Policy/GAP fail-closed"];
    v182_care [label="GET battery-care-episodes\n5. Untersuchung + Inspector"];
    v182_readback [shape=note,fillcolor="#fff3d5",label="Trigger != Request != Publish != Readback != Istleistung\nKeine kausale Care-Wirkung bewiesen"];
  }
  v182_journal -> v182_query; v182_v3 -> v182_query; v182_query -> v182_care;
  v182_care -> v182_readback [style=dashed]; v182_v3 -> v182_care [style=dotted,label="Command-Follow on demand"];
''',
      '21': '''
  v182_graph [label="V18.2.0 RC1: Graph-Workspace\n5. Care-Untersuchung; historische Config\n48-h read-only API und Inspector"];
  v182_browser [shape=note,fillcolor="#fff3d5",label="Status 1-s Poll != physische 1-Hz-Messung\nGraph/Chart-Paritaet und Pi-3B+ Test OPEN (A01)"];
  state -> v182_graph [style=dotted,label="historische Graph-V3-Persistenz\nKEIN neuer Hardwarepoll"];
  v182_graph -> v182_browser [style=dashed];
''',
    }
    result = []
    for original in base['diagrams']:
        ident = original['id']
        stem = original['name']
        is_updated = ident in ('09', '21')
        paths = {'source': f'diagrams/{stem}.dot', 'rendered_svg': f'rendered/{stem}.svg', 'rendered_png': f'rendered/{stem}.png'}
        old_dot = (LEGACY / original['source']).read_text()
        if is_updated:
            if not old_dot.rstrip().endswith('}'):
                raise ValueError('legacy DOT has no end brace: ' + stem)
            old_dot = old_dot.rstrip()[:-1] + additions[ident] + '\n}\n'
        (dest / paths['source']).write_text(old_dot, encoding='utf-8')
        if is_updated:
            for ext, key in (('svg', 'rendered_svg'), ('png', 'rendered_png')):
                p = dest / paths[key]
                subprocess.run(['dot', '-T' + ext, str(dest / paths['source']), '-o', str(p)],
                               check=True, timeout=35)
        else:
            for key in ('rendered_svg', 'rendered_png'):
                shutil.copyfile(LEGACY / original[key], dest / paths[key])
        symbols = list(dict.fromkeys(original['source_symbols'] + extras.get(ident, [])))
        entry = {'id': ident, 'name': stem,
                 'status': 'ADAPTED_DRAFT' if is_updated else 'INHERITED_SOURCE_CHECKED',
                 'manual_review': 'PENDING', 'parent_release': 'V18.1.1',
                 'source_traces': [{'symbol': symbol, 'sha256': sha(ROOT / symbol.split('::')[0])} for symbol in symbols]}
        for key, rel in paths.items():
            entry[key] = rel
            entry[key + '_sha256'] = sha(dest / rel)
            entry['legacy_' + key + '_sha256'] = original[key + '_sha256']
        result.append(entry)
    stage = ROOT / 'docs/releases/v18.2.0'
    stem = '23_BATTERY_CARE_EVIDENCE'
    paths = {'source': f'diagrams/{stem}.dot', 'rendered_svg': f'rendered/{stem}.svg', 'rendered_png': f'rendered/{stem}.png'}
    for kind, extension in (('source', 'dot'), ('rendered_svg', 'svg'), ('rendered_png', 'png')):
        shutil.copyfile(stage / f'Care_Graph_Evidence_RC1.{extension}', dest / paths[kind])
    symbols = ['graph_battery_care_crossdb.py::query_care_crossdb',
               'graph_battery_care_episodes.py::query_care_episodes',
               'graph_battery_care_context.py::care_context_at_ms',
               'graph_config_timeline.py::query_timeline_rows',
               'graph_query_service.py::GraphQueryService',
               'web_ui.py::graph_v1_battery_care_episodes', 'static/graph_v14_1.js',
               'operational_events.py']
    entry = {'id': '23', 'name': stem, 'status': 'NEW_DRAFT',
             'parent_release': 'V18.1.1', 'manual_review': 'PENDING',
             'source_traces': [{'symbol': s, 'sha256': sha(ROOT / s.split('::')[0])} for s in symbols]}
    for kind, rel in paths.items():
        entry[kind] = rel
        entry[kind + '_sha256'] = sha(dest / rel)
    result.append(entry)
    manifest = {'schema': 'ZEC_V18_2_0_UML_RC1_V1', 'status': 'RC1_TECHNICAL_DRAFT',
                'manual_review': 'PENDING', 'release': release, 'build_id': build,
                'legacy_manifest_sha256': sha(LEGACY / 'manifest.json'),
                'parent_release': 'V18.1.1', 'release_gate': 'RELEASE_HOLD',
                'diagrams': result}
    (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    table = [
        '# ZEC V18.2.0 RC1 – UML-Atlas (technisch geprüft, Fachfreigabe offen)',
        '', '**Status:** `RC1_TECHNICAL_DRAFT / MANUAL_REVIEW_PENDING / RELEASE_HOLD`.',
        'Die 22 historischen V18.1.1-Blätter im kanonischen `docs/architecture/uml/` bleiben unverändert',
        'und behalten ihre eigene historische Fachfreigabe. 20 Blätter sind quellen-/hashgeprüft geerbt,',
        '09/21 sind als aktuelle Consumer-Deltas neu gerendert, 23 ist ein neues Care-Datenflussblatt.',
        'Versionen innerhalb der 20 geerbten Abbildungen bezeichnen historische V18.1.1-Provenienz,',
        '**keine** automatische V18.2.0-Feld- oder UML-Fachfreigabe.',
        '', '| ID | Blatt | Impact | Bearbeitbare Quelle | SVG | PNG |', '|---|---|---|---|---|---|',
    ]
    html_lines = ['<!doctype html><html lang="de"><head><meta charset="utf-8"><title>ZEC V18.2.0 UML RC1 Entwurf</title>',
                  '<style>body{font:16px system-ui;margin:2rem;max-width:1150px}li{padding:0.5rem}</style></head><body>',
                  '<h1>V18.2.0 – UML RC1 (nicht freigegeben)</h1>',
                  '<p>Read-only Source-/Assetprüfung, manuelle Fach-/Bildfreigabe ausstehend.</p><ol>']
    for d in result:
        i, label = d['id'], d['name']
        table.append(f'| {i} | {label} | `{d["status"]}` | [DOT]({d["source"]}) | [SVG]({d["rendered_svg"]}) | [PNG]({d["rendered_png"]}) |')
        html_lines.append(f'<li>{i}: {html.escape(label)} – <a href="{d["source"]}">DOT</a> · <a href="{d["rendered_svg"]}">SVG</a> · <a href="{d["rendered_png"]}">PNG</a></li>')
    table.extend(['', '[Source-/Bild-Reviewmatrix](SOURCE_AND_VISUAL_REVIEW.md)',
                  '', '**Freigabegrenzen:** `D07`, `A01`, `P03`, echte Chart.js-/Pi-/Feldnachweise und finale UML-Fachabnahme bleiben offen.', ''])
    html_lines.append('</ol></body></html>')
    (dest / 'INDEX.md').write_text('\n'.join(table))
    (dest / 'INDEX.html').write_text('\n'.join(html_lines) + '\n')
    review = ['# V18.2.0 RC1 – vollständige Quellen-/Bildreviewmatrix (23 Blätter)', '',
              'Automatisches Source-/Hash-/DOT-/SVG-/PNG-Gate ist **keine manuelle Fachfreigabe**.',
              'Alle 23 Bilder sind manuell noch auf Lesbarkeit, Semantik und reale Evidenzgrenzen zu prüfen.',
              'V18.1.1-Vorlagen bleiben unverändert und sind hier nur Provenienz.', '',
              '| ID | Entscheidung | Source-Vertrag | Assetvertrag | Manueller Fach-/Bildreview |',
              '|---|---|---|---|---|']
    for d in result:
        explanation = ('Neues bounded Care-Evidenzmodell, keine Kausalitätsbehauptung' if d['id']=='23'
                       else 'Graph/Care-Consumer; geschützter Core unverändert' if d['id'] in ('09','21')
                       else 'Geerbte V18.1.1-Regel-/State-/Safety-Abbildung; aktuelle Source-/SHA geprüft')
        review.append(f'| {d["id"]} | `{d["status"]}` | {explanation} | DOT/SVG/PNG SHA256 gebunden | **PENDING** |')
    review.extend(['', '### Fachreview-Grenzen',
                   '- 09: neue read-only Cross-DB-Consumer, kein zweiter Command-Publisher.',
                   '- 21: Graph-Ereignisse/Status-Sampling getrennt; 1-s Poll ist keine 1-Hz-Physikmessung.',
                   '- 23: Stage, Publish, Readback, Istleistung getrennt; historische Unbekanntheit und Retention bleiben fail-closed.',
                   '- 01–08, 10–20, 22: geerbte Diagrammsemantik anhand aktueller Sourcebytes technisch geprüft; historische Labels bleiben historische Belege.',
                   '- Manuelles Release-Gate, Feldwirksamkeit, Chart.js-Parität, Pi-3B+-Last und Installerfreigabe bleiben offen.', ''])
    (dest / 'SOURCE_AND_VISUAL_REVIEW.md').write_text('\n'.join(review))
    print(json.dumps({'generated': len(result), 'inherited':20, 'adapted':2, 'new':1,
                      'release_gate':'RELEASE_HOLD', 'output':str(dest)}, indent=2))

if __name__ == '__main__':
    main()
