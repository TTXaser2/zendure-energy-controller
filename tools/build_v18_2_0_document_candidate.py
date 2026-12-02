#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build a version-bound, explicitly unapproved V18.2.0 datasheet candidate.

The pre-existing historical RC1 draft is immutable input. This tool never
changes canonical docs/ZEC_Technisches_Datenblatt.* or installer gates.
DOCX/PDF visual approval and release identity must be reevaluated after the
final source freeze; this is a documentation development artifact only.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
from docx import Document
from docx.shared import RGBColor, Pt

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from version import APP_VERSION,APP_VERSION_LABEL,APP_BUILD_ID
SOURCE=ROOT/'docs/releases/v18.2.0/ZEC_Technisches_Datenblatt_V18_2_0_RC1_ENTWURF.docx'
OUT=ROOT/'docs/releases/v18.2.0/datasheet_release_candidate'
FILE=OUT/'ZEC_Technisches_Datenblatt_V18_2_0_PRE_RELEASE_REVIEW.docx'

PARA={
 2:f'{APP_VERSION_LABEL} · {APP_BUILD_ID} · sourcegebundene technische Vorabprüfung 12.11.2026',
 3:'TECHNISCHER DOKUMENTENKANDIDAT · noch keine Release- oder Installationsfreigabe',
 4:'Dieses Datenblatt beschreibt ausschließlich den aktuellen V18.2.0-Quellstand. Der finale Release-Build, das Installationspaket und die reale Feldabnahme werden separat verifiziert.',
 7:'Battery Care ist eine standardmäßig deaktivierte, saisonal aktivierbare Schutz- und Pflegepolicy. V18.2.0 ergänzt die historische Untersuchung und Evidenzdarstellung, ohne neue BMS-Overrides, direkte Primärspeicher-Ladekommandos oder geänderte zentrale Device-Command-Arbitration.',
 14:'Referenzplattform Raspberry Pi 3B+ mit Raspberry Pi OS/Linux, erreichbarem Heimnetz, unterstützter Zendure-Headunit und gültiger Netzleistungsmessung. Netzwerk, persistenter Speicher und stabile Systemzeit sind für die historische Ereigniskorrelation relevant. Die endgültige lokale Ressourcen-Feldabnahme erfolgt gesondert auf dem Pi.',
 16:'Linux mit systemd, Python 3, FastAPI/Uvicorn, erreichbarem MQTT-Broker (lokal oder extern), erforderlichen Python- und Systemabhängigkeiten sowie modernem Browser. Graph Core V3 verwendet SQLite; Chart.js 4.6.1 UMD wird mit festem SHA256 lokal ausgeliefert und benötigt keinen CDN-Zugriff. Installation und Updates erfordern ein separat freigegebenes, manifestgeprüftes Paket.',
 23:'Neben den vier unveränderten Graph-Untersuchungen bietet V18.2.0 die fünfte Ansicht „Battery Care verstehen“ mit Episoden-/Phasenspur und Inspector. Der historische Inspector zeigt gültige Care-Grenzen, Saison und Cap-Provenienz. Im „Freien Lagebild“ werden nur tatsächlich numerisch belegte Reihen angeboten; Care-Stufen sind kategoriale Ereignisse, keine synthetischen Kurven.',
 27:'Graph-GAP, Retentionverlust, Neustart, unbekannte Quellenfrische oder widersprüchliche Stage-Identität sperren positive Kontinuitätsbehauptungen. Eine publizierte Anforderung ist weder Readback noch physische Batteriewirkung. Eine langfristige Energie-/Erfolgsbilanz (Stufe B) ist kein Bestandteil von V18.2.0.',
 29:'Die Untersuchung beschreibt Anforderung, Geräte-Readback und beobachtete Leistung unabhängig voneinander. Ohne belastbare historische Quellenfrische ist ein Zeitabschnitt ausdrücklich unbestimmt; weder Grafiken noch Zahlen stellen eine physische Wirkung automatisch als erwiesen dar.',
 30:'Funktionen mit unzureichender Mess- oder Historiengrundlage sind sichtbar eingeschränkt und werden nicht zu erfundenen Erfolgswerten verdichtet. Die 48-Stunden-Abfragegrenze und begrenzte read-only SQLite-Abfragen schützen die lokale Ausführung vor ungebundenem Historienzugriff.',
 32:'Die eigentliche Gerätesteuerung bleibt gegenüber dem vorherigen Steuerungskern unverändert; History-Auswertungen erzeugen keine zusätzlichen Device-Commands. Erst ein gesonderter Feldtest kann die Laufzeit- und Hardwarewirkung einer konkreten Installation nachweisen.',
 34:'Die Software wird mit einem manifestgeprüften Installer, einem versionsgebundenen technischen Datenblatt, einer Offline-UML-Architekturübersicht und einer fest eingebetteten Chart.js-4.6.1-Bibliothek ausgeliefert. Die Benutzerkonfiguration und historischen Messdaten sind beim unterstützten Update zu erhalten; Backup und Rollback gehören zum vorgesehenen Installationsvertrag.',
}
TABLE4={
 0:('Funktionsgrenze','Gültige Aussage'),
 1:('Historische Messwerte','Nur echte Daten unter Gültigkeits-, Frische-, Lücken- und Retentionsprüfung; keine stillen Ersatzwerte.'),
 2:('Care-Episoden','Anforderung, Publish, Readback und Leistungsbeobachtung bleiben unabhängige Evidenzstufen.'),
 3:('Diagrammdarstellung','Chart.js 4.6.1 ist lokal enthalten; für die Graphansicht ist kein externes CDN erforderlich.'),
 4:('Lokale Ressourcen','Read-only-Abfragen und 48-Stunden-Grenze reduzieren die Last auf begrenzte Zeitbereiche.'),
 5:('Care-Netzpflege','Eine gemessene Leistung ist ohne unabhängigen Kausalnachweis kein Beweis der Care-Wirkung.'),
 6:('Steuerung','Die neue historische Untersuchung ändert weder Controller-/Safety-Priorität noch Gerätebefehle.'),
 7:('Betrieb','Vorgesehene Installations- und Backup-/Rollback-Verträge bleiben getrennt von Analysefunktionen.'),
}


def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()

def build():
    if APP_VERSION!='18.2.0' or not SOURCE.is_file():raise ValueError('SOURCE_VERSION_OR_RC1_DOCX_MISSING')
    doc=Document(SOURCE)
    for idx,content in PARA.items():
        p=doc.paragraphs[idx]
        p.clear();p.add_run(content)
    doc.paragraphs[28].clear();doc.paragraphs[28].add_run('8. Funktionsgrenzen und Datenqualität')
    doc.paragraphs[33].clear();doc.paragraphs[33].add_run('9. Bereitstellung und Wartung')
    table=doc.tables[4]
    for idx,(left,right) in TABLE4.items():
        table.rows[idx].cells[0].text=left
        table.rows[idx].cells[1].text=right
        if idx==0:
            for cell in table.rows[0].cells:
                for pp in cell.paragraphs:
                    for run in pp.runs:
                        run.bold=True;run.font.color.rgb=RGBColor(255,255,255);run.font.size=Pt(8)
    footer=doc.sections[0].footer.paragraphs[0]
    footer.clear();r=footer.add_run(f'ZEC  |  {APP_VERSION_LABEL} · {APP_BUILD_ID} · Dokumentenkandidat');r.font.color.rgb=RGBColor(91,111,120)
    OUT.mkdir(parents=True,exist_ok=True)
    doc.save(FILE)
    meta={'schema':'ZEC_V18_2_0_DATASHEET_CANDIDATE_V1','status':'SOURCE_REVIEW_REQUIRED_NOT_RELEASED',
          'version':APP_VERSION,'label':APP_VERSION_LABEL,'build_id':APP_BUILD_ID,
          'source_checkpoint':'CP42','source_checkpoint_sha256':'f442b3a36d69c06c9b75cff864e2dbe00ff29b0228401e3d383606dd74373cbe',
          'origin_rc1_sha256':sha(SOURCE),'docx_sha256':sha(FILE),
          'pdf_sha256':None,'rendered_visual_review':'PENDING',
          'canonical_release_datasheet_unchanged':True,'release_gate':'RELEASE_HOLD'}
    (OUT/'provenance.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(FILE)
if __name__=='__main__':build()
