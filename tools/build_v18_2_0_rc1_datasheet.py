#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Render an explicitly NON-RELEASE RC1 datasheet DOCX (PDF via docs build tool).

This script never writes the canonical released datasheet; it only creates
an audit-friendly staged draft for later manual source/visual review.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from version import APP_VERSION, APP_VERSION_LABEL, APP_BUILD_ID
STAGED = ROOT / 'docs/releases/v18.2.0'
DOCX = STAGED / 'ZEC_Technisches_Datenblatt_V18_2_0_RC1_ENTWURF.docx'
PROVENANCE = STAGED / 'ZEC_Technisches_Datenblatt_V18_2_0_RC1_ENTWURF.provenance.json'
ACCENT = RGBColor(12, 106, 115)
NAVY = RGBColor(30, 55, 70)
GREY = RGBColor(91, 111, 120)


def cell_shading(cell, fill: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd'); shd.set(qn('w:fill'), fill); tcPr.append(shd)


def para(doc, value, *, bold=False, size=9.2, color=None):
    p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(6)
    run=p.add_run(value); run.bold=bold; run.font.size=Pt(size)
    if color: run.font.color.rgb=color
    return p


def heading(doc, text, level=1):
    p=doc.add_paragraph(style='Heading %d'%level);p.add_run(text)
    return p


def tbl(doc, rows):
    table=doc.add_table(rows=1, cols=len(rows[0]));table.style='Light Shading Accent 1';table.alignment=WD_TABLE_ALIGNMENT.CENTER
    for j,x in enumerate(rows[0]):
        c=table.rows[0].cells[j];c.text=x;cell_shading(c,'164857');c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for p in c.paragraphs:
            for run in p.runs:run.bold=True;run.font.color.rgb=RGBColor(255,255,255);run.font.size=Pt(8)
    for vals in rows[1:]:
        cells=table.add_row().cells
        for j,s in enumerate(vals):
            cells[j].text=s
            for p in cells[j].paragraphs:
                for run in p.runs:run.font.size=Pt(8.1)
    doc.add_paragraph('')


def create():
    assert APP_VERSION == '18.2.0' and APP_VERSION_LABEL == 'V18.2.0' and 'rc1' in APP_BUILD_ID
    d=Document()
    section=d.sections[0];section.top_margin=Cm(1.8);section.bottom_margin=Cm(1.75)
    section.left_margin=Cm(2.1);section.right_margin=Cm(2.0)
    styles=d.styles
    styles['Normal'].font.name='Aptos'; styles['Normal'].font.size=Pt(9)
    styles['Normal'].font.color.rgb=NAVY
    for nm,sz in [('Title',20),('Heading 1',12.5),('Heading 2',10)]:
        st=styles[nm]; st.font.name='Aptos Display' if nm=='Title' else 'Aptos'
        st.font.size=Pt(sz);st.font.bold=True;st.font.color.rgb=ACCENT
        st.paragraph_format.space_before=Pt(9);st.paragraph_format.space_after=Pt(5)
    footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('ZEC  |  V18.2.0 RC1 · Entwurf · NICHT INSTALLIEREN').font.color.rgb=GREY
    p=d.add_paragraph();p.add_run('ZENDURE ENERGY CONTROLLER').bold=True;p.runs[0].font.color.rgb=ACCENT
    p=d.add_paragraph(style='Title');p.add_run('Technisches Datenblatt')
    para(d,f'{APP_VERSION_LABEL} · {APP_BUILD_ID} · Source-Entwicklungsstand vom 12.11.2026',size=10.8,color=GREY)
    para(d,'RC1-DOKUMENTENENTWURF – RELEASE_HOLD / NICHT INSTALLIEREN',bold=True,size=10.3,color=RGBColor(157,78,28))
    para(d,'Dieses Dokument beschreibt die tatsächlich implementierten Funktionen im nicht freigegebenen RC1-Sourcebaum. Es ersetzt weder das produktive Datenblatt V18.1.1 noch Installer-, Chart.js-, Hardware- oder Feldabnahme.',size=9.3)

    heading(d,'1. Produkt und Anwendungsbereich')
    para(d,'ZEC ist eine lokal betriebene Regel- und Diagnosesoftware für einen aktiv gesteuerten Zendure-Speicher im Haushalt mit unabhängiger Netzleistungsmessung. Ein optionaler Primärspeicher kann über einen separaten, sourcegebundenen Messpfad in die Strategie eingebunden werden; Gerätehoheit und Sicherheitsgrenzen bleiben unverändert.')
    para(d,'Battery Care ist eine standardmäßig deaktivierte, saisonal aktivierbare Schutz- und Pflegepolicy. Die RC1-Entwicklung ergänzt die historische Untersuchung und Evidenzdarstellung, ohne neue BMS-Overrides, direkte Primärspeicher-Ladekommandos oder geänderte zentrale Device-Command-Arbitration.')
    heading(d,'2. Aufbau und Messpfade')
    tbl(d,[('Baustein','Technischer Zweck / unterstützter Kontext'),
        ('Controller','Raspberry Pi / Linux mit systemd; Python-3-Anwendung mit lokaler Weboberfläche und persistenten Daten.'),
        ('Zendure','Unterstützte SolarFlow-Headunit; MQTT-Commandpfad, getrennte Istleistung/Readback. Referenz: SolarFlow 2400 AC/AC+.'),
        ('Netzmessung','SMA Energy Meter / Sunny Home Manager (Speedwire/UDP) oder Shelly Pro 3EM bzw. Shelly-kompatibler HTTP-Messpfad.'),
        ('Primärspeicher (optional)','Unabhängige Leistung-/SoC-Quelle, u. a. SMA Sunny Island via Modbus TCP mit passendem Template.'),
        ('Graph/Evidenz','Graph Core V3 und getrenntes Betriebsjournal, historische Policy-Timeline, Read-only-Cross-DB-Korrelation.')])
    heading(d,'3. Betriebs- und Safety-Modell')
    para(d,'AUTO regelt die Netzbilanz innerhalb gültiger SoC-, Leistungs- und Safety-Grenzen. NIGHT schützt eine gesonderte Entladereserve; STOP/HOLD fordert Neutralisierung an. Manuelle Vorgaben, S3-Strategie, Cross-Charge-Veto, Readback-, Rate-Limit- und Recoveryverträge werden nicht durch die neue Care-Untersuchung geändert.')
    heading(d,'4. Technische Voraussetzungen und Anlagenkonstellationen')
    heading(d,'4.1 Hardware und Infrastruktur',2)
    para(d,'Referenzplattform Raspberry Pi 3B+ mit Raspberry Pi OS/Linux, erreichbarem Heimnetz, unterstützter Zendure-Headunit und gültiger Netzleistungsmessung. Netzwerk, persistenter Speicher und stabile Systemzeit sind für historische Ereigniskorrelation relevant. Die reale RC1-CPU-/RAM-Abnahme auf Pi 3B+ ist noch ausstehend.')
    heading(d,'4.2 Software und Dienste',2)
    para(d,'Linux mit systemd, Python 3, FastAPI/Uvicorn, MQTT-Broker (lokal oder erreichbar extern), notwendige Python- und Systemabhängigkeiten, moderner Browser. Graph Core V3 verwendet SQLite. Der RC1-Installer führt keine Installation aus und endet mit RELEASE_HOLD / Exit 78.')
    heading(d,'4.3 Anlagenkonstellationen und Unterstützungsstatus',2)
    tbl(d,[('Anlagenform','Gültige Aussage / Einschränkung'),
        ('Eine Zendure allein','Lokaler Regler-/Messpfad für unterstützte Hardware; reale Battery-Care-Wirkung separat abnehmen.'),
        ('Zendure mit Primärspeicher','Messquelle/Profil mit SoC- und Leistungsfrische erforderlich; keine direkte Care-Befehlssteuerung an Primärspeicher.'),
        ('Zwei Zendure-Einheiten','Oberfläche kann Entities darstellen; dies ist keine Freigabe aktiver Dual-Headunit-Regelung.'),
        ('Weitere Quellen','Nur konkret konfigurierte und geprüfte Messprofile; Shelly-kompatibler HTTP-Gridpfad bleibt berücksichtigt.')])
    heading(d,'5. Battery Care – Funktion und Schutzgrenzen')
    para(d,'Konfigurierbare Reserve R sowie N-/E-Grenzen und Saison steuern innerhalb der bestehenden Sicherheitskette die Möglichkeiten zu PV-Vorrang, Netzpflege und Notladung. Optionaler Netzlade-Cap wird historisch als Wert, nachweislich unset oder unbekannt unterschieden. Eine historische unbekannte Policy wird nie als OFF oder als heutiger Default ausgegeben.')
    tbl(d,[('Stufe','Bedeutung / Evidenzgrenze'),
        ('PV-Priorität','Anforderung für Umverteilung verfügbarer Ladeleistung; PV-HOLD-/Retry wird nur mit belegtem SoC-Verlauf unter R verknüpft.'),
        ('Netzpflege','Bedingte Netzladeanforderung innerhalb zulässiger Limits; kein automatisch belegter Energiegewinn.'),
        ('Notladung','Priorisierte Sicherheitsanforderung bei kritischerem SoC; BMS-/Device-Safety bleibt vorrangig.'),
        ('Reserve/STOP','0-W-Anforderung; Readback und gültige gemessene Neutralität werden getrennt ausgewiesen.')])
    heading(d,'6. Graph, Status und Betriebsjournal')
    para(d,'Neben den vier unveränderten Graph-Untersuchungen gibt es im RC1 die fünfte Ansicht „Battery Care verstehen“ mit Episoden-/Phasenspur und Inspector. Der historische Inspector zeigt gültige Care-Grenzen, Saison und Cap-Provenienz. Im „Freien Lagebild“ werden nur tatsächlich numerisch belegte Reihen angeboten; Care-Stufen sind kategoriale Ereignisse, keine synthetischen Kurven.')
    para(d,'Command-Follow besitzt begrenzte Vor-/Zurück-Navigation für PUBLISHED innerhalb Run, Entity und Zeitfenster; Einzelbelege werden nur auf Nutzerklick gelesen. Hoverkarten, Markierung und Cursorabstände sind für Graph/Status angepasst. Rein informative offene Journalereignisse erhalten keine Warnfarbe.')
    heading(d,'7. Nachweis- und Wirkungsgrenzen')
    tbl(d,[('Evidenzstufe','Was tatsächlich nachweisbar ist'),
        ('TRIGGER_OBSERVED','Historischer, qualitätsbewerteter Anlass.'),
        ('CARE_REQUESTED','Abgeschlossener Controller-Zyklus mit Care-Anforderung.'),
        ('COMMAND_PUBLISHED','Persistiertes Publish-Ereignis; nicht allein kausal Care zuzuordnen.'),
        ('DEVICE_READBACK_OBSERVED','Gültiger Gerätezustand nach Publish, sofern zeitlich belegbar.'),
        ('PHYSICAL_POWER_OBSERVED','Valide gemessene Leistung; keine exklusive Care-Ursachenbestätigung.')])
    para(d,'Graph-GAP, Retentionverlust, Neustart, unbekannte Quellenfrische oder widersprüchliche Stage-Identität sperren positive Kontinuitätsbehauptungen. Eine publizierte Anforderung ist weder Readback noch physische Batteriewirkung. Eine langfristige Energie-/Erfolgsbilanz (Stufe B) gehört nicht zu diesem RC1-Scope.')
    heading(d,'8. Freigabe und Prüfstatus')
    para(d,'V18.2.0 RC1 ist ein nicht installierbarer Source-Entwicklungsstand. Anwendbare CP32-Regression: 1.181 Tests + 1.266 Subtests in regulärem und Strict-Modus, ergänzend 345 V18.2.0-Strict-Tests + 47 Subtests. Dies sind Software-QA-Belege, keine erfolgreiche Installation.')
    para(d,'Offen bleiben sechs finale Release-Assertions sowie D07 (vollständige Care-Quellen-/Wirkungsevidenz), A01 (echte Chart.js- und Pi-3B+-Abnahme) und P03 (finale UML-Fachfreigabe, Datenblatt-, Manifest-, Installer-/Rollback-, Fresh-Extract-/Feldevidenz). Keine Produktivinstallation oder physische Wirkung wird behauptet.')
    tbl(d,[('Abnahmebereich','Stand RC1 / notwendiger Exit'),
        ('Software-Regression','CP32 anwendbare Tests bestanden; erneuter vollständiger Lauf am finalen Releasepaket Pflicht.'),
        ('Historische Ausnahmen','93 konkrete Entscheidungen; 6 echte Releasebelege weiterhin offen.'),
        ('Chart.js / UI','DOM-/API-Browsertests vorhanden; echter Chart.js-Lauf und Layoutparität stehen aus.'),
        ('Hardware / Raspberry Pi','Build-seitige 48-h-Lastfixture positiv; echte Pi-3B+-Ressourcenmessung steht aus.'),
        ('D07 / Care-Wirkung','Quellenfrische und natürliche physische Care-Kausalität nicht abschließend nachgewiesen.'),
        ('Installer / Feld','RC1-Lock Exit 78; keine Freigabe von Update, Fresh Install oder Rollback.'),
        ('UML / Datenblatt','22 Altblätter als Review-Basis vorhanden; RC1-Unterlagen sind Entwürfe, Fachreview offen.')])
    para(d,'Für reale Installationen ist ausschließlich die gesondert freigegebene Version mit zugehörigem extern geprüftem Paket-Hash zulässig. Dieses RC1-Dokument kann nicht als Installationsfreigabe verwendet werden.',bold=True,color=RGBColor(157,78,28))
    heading(d,'9. Quellenbindung')
    para(d,'Tatsächlich geprüfter RC1-Sourcebaum CP32; version.py, graph_battery_care_episodes.py, graph_battery_care_crossdb.py, graph_config_timeline.py, graph_query_service.py, web_ui.py, operational_events.py, static/graph_v14_1.js, tools/install_zendure_controller.sh. Vollständige SHA256 der Pfade stehen im RC1-As-built; kanonischer Master-Backlog ist Projektquelle 05.')
    STAGED.mkdir(parents=True,exist_ok=True);d.save(DOCX)
    PROVENANCE.write_text(json.dumps({
        'schema':'ZEC_RC1_DATASHEET_DRAFT_V1','document_status':'RC1_DRAFT_NOT_RELEASE_APPROVED',
        'release_version':APP_VERSION,'release_label':APP_VERSION_LABEL,'build_id':APP_BUILD_ID,
        'source_basis':'CP32 extern verifiziert; neue CP33 Dokumentationsarbeiten',
        'docx_sha256':hashlib.sha256(DOCX.read_bytes()).hexdigest(),
        'pdf_sha256':None,'visual_review':'PENDING', 'release_gate':'RELEASE_HOLD',
        'authoritative_released_datasheet_unchanged':True},indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(DOCX)

if __name__=='__main__':create()
