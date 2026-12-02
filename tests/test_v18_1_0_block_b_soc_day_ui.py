"""V18.1.0 Block B: scoped read-only G01/G02/G04 UI contracts."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'static/status_v2.js').read_text(encoding='utf-8')
CSS = (ROOT / 'static/status_v2.css').read_text(encoding='utf-8')
PAGE = (ROOT / 'status_page_v2.py').read_text(encoding='utf-8')


class SocDayBlockBContracts(unittest.TestCase):
    def test_g01_storage_names_and_pairing_without_unverified_power(self):
        self.assertIn('s.label)}-SoC', JS)
        self.assertIn('s.label)}-Leistung', JS)
        self.assertIn('powerKey:', JS)
        self.assertIn("key:'zendure_unit_2_soc',powerKey:'zendure_unit_2_power_w'", JS)
        self.assertNotIn("nearest.zendure_power_w))}</b></div>${primaryPowerRow}", JS)

    def test_g01_keeps_unknown_historical_primary_limit_visible(self):
        # V18.3 A5 supersedes the former config-derived historical primary
        # limit; the visible unknown contract is retained independently per bound.
        self.assertIn("point?.primary_limits||{}", JS)
        self.assertIn("low=validSoc(evidence.minimum?.value_percent)", JS)
        self.assertIn("high=validSoc(evidence.maximum?.value_percent)", JS)
        self.assertIn("Entladeboden ${low===null?'—':fmtSoc(low)}", JS)
        self.assertIn("Anzeige-Max ${high===null?'—':fmtSoc(high)}", JS)
        self.assertNotIn("primaryLimits=known&&number(cfgSeg.primary_min_soc)", JS)
        self.assertIn('SoC-Grenzen', JS)
        self.assertIn('Nachtreserve', JS)

    def test_g01_compact_event_summary_preserves_failure_signal(self):
        self.assertIn("item.kind==='failure_confirmed'", JS)
        self.assertIn('Ladung nicht wirksam', JS)
        self.assertIn('Anforderungswechsel, Wirkung offen', JS)
        self.assertIn('Ursache offen', JS)
        self.assertIn('escapeHtml(eventSummary)', JS)
        self.assertIn('markers.length', JS)

    def test_g02_vertical_hover_selection_unchanged_and_hysteresis(self):
        self.assertIn('this.hoverX=Math.max(0,Math.min(rect.width,e.clientX-rect.left))', JS)
        self.assertIn('this.hoverY=Math.max(0,Math.min(rect.height,e.clientY-rect.top))', JS)
        self.assertIn("ratio<.42", JS)
        self.assertIn("ratio>.58", JS)
        self.assertIn("this.mobileQuery.matches&&this.mobileDetails", JS)
        self.assertIn('window.innerWidth', JS)
        self.assertIn('window.innerHeight', JS)

    def test_g03_marker_drawing_contract_is_not_clustered(self):
        self.assertIn('for(const marker of this.careMarkers())', JS)
        self.assertIn('ctx.setLineDash([3,3]);ctx.beginPath()', JS)
        self.assertNotIn('clusterMarkers', JS)

    def test_g04_spinner_uses_existing_request_without_new_poll(self):
        self.assertIn('id="storageSocLoading"', PAGE)
        self.assertIn('id="storageSocLoadingText"', PAGE)
        self.assertIn('zec-soc-spinner', PAGE)
        self.assertIn('setSocDayBusy(dateChanged?', JS)
        self.assertIn("if(requestId===dayRequestSequence)setSocDayBusy(null)", JS)
        self.assertIn("busy.classList.toggle('is-background',mode==='background')", JS)
        self.assertIn('.zec-soc-loading[hidden]{display:none}', CSS)
        self.assertIn('@media(prefers-reduced-motion:reduce)', CSS)
        self.assertEqual(JS.count('/storage-soc-day-data?date='), 1)

    def test_frozen_protected_modules_are_not_required(self):
        self.assertNotIn('smartMode', JS)
        self.assertNotIn('acMode', JS)
        self.assertNotIn('inputLimit', JS)
        self.assertNotIn('outputLimit', JS)


if __name__ == '__main__':
    unittest.main()
