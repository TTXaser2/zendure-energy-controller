# SPDX-License-Identifier: AGPL-3.0-or-later
"""Persistent authored-help contract, independent of the V17.1.3 count of 190."""
import json
from pathlib import Path

import settings_help as h
from settings_model import SECTION_SPECS
from settings_registry import iter_operational_settings, registry_snapshot

ROOT = Path(__file__).resolve().parents[1]


def test_each_operational_setting_has_individually_authored_effective_help():
    rows = tuple(iter_operational_settings())
    # 198 operational keys in the approved V18.3.0 inventory; adding new
    # settings must extend the same contract rather than waive it.
    assert len(rows) >= 198
    authors = (h.S3_USER_GUIDANCE, h.PRIMARY_HELP_VNEXT, h.EXPLICIT_PURPOSE_VNEXT,
               h.INTERFACE_PURPOSE_VNEXT, h.SYSTEM_PURPOSE_VNEXT, h.RICH_EXTENDED)
    for row in rows:
        key = row.key
        assert sum(key in mapping for mapping in authors) == 1, key
        authored = h.S3_USER_GUIDANCE.get(key) or h.PRIMARY_HELP_VNEXT.get(key)
        effective_short = (h.FAST_CAPTURE_PLAIN[key]['short'] if key in h.FAST_CAPTURE_PLAIN else
                           authored['short'] if authored else
                           h.GENERAL_SHORT_HELP_VNEXT.get(key) or h.SHORT_HELP.get(key))
        effective_purpose = (h.FAST_CAPTURE_PLAIN[key]['purpose'] if key in h.FAST_CAPTURE_PLAIN else
                             authored['purpose'] if authored else
                             next(mapping[key] for mapping in authors[2:] if key in mapping))
        assert effective_short and len(effective_short) >= 45, key
        assert len(effective_purpose) >= 110, key
        assert row.help.short_help == effective_short, key
        assert row.help.extended_help == effective_purpose, key
        for placeholder in ('Konfiguration für', 'Wirksamkeit nach Speichern:'):
            assert placeholder not in row.help.short_help, key
            assert placeholder not in row.help.extended_help, key


def test_each_active_section_has_canonical_individual_purpose():
    assert len(SECTION_SPECS) >= 74
    for key, section in SECTION_SPECS.items():
        assert key in h.SECTION_PURPOSE_VNEXT, key
        assert section.help_text == h.SECTION_PURPOSE_VNEXT[key], key
        assert len(section.help_text) >= 90, key
        for placeholder in ('zusammengehörige Parameter', 'Die Detailhilfe', 'Konfiguration für'):
            assert placeholder not in section.help_text, key


def test_display_ceiling_help_explains_live_precedence_and_history_without_control():
    row = next(s for s in iter_operational_settings() if s.key == 'SECOND_BATTERY_DISPLAY_MAX_SOC_PERCENT')
    text = row.help.extended_help
    for phrase in ('0 bis 100 %', 'niedrigere, gültige und aktuelle Ladegrenze', 'historische Messpunkte',
                   'schreiben die Vergangenheit nicht um', 'untere Entladegrenze', 'Lade- und Entladebefehle'):
        assert phrase in text
    assert row.help.extended_help == h.PRIMARY_HELP_VNEXT[row.key]['purpose']
    assert 'Wirksamkeit nach Speichern:' not in text


def test_generated_registry_matches_runtime_registry():
    snapshot = (ROOT / 'generated/SETTINGS_REGISTRY_SNAPSHOT.json').read_text(encoding='utf-8')
    assert snapshot == json.dumps(registry_snapshot(), ensure_ascii=False, sort_keys=True, indent=2) + '\n'
