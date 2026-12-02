# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed missing Graph chart library contract, no false positive render evidence."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class ChartDependencyFailureContract(unittest.TestCase):
    def test_offline_chromium_real_page_missing_dependency(self):
        with tempfile.TemporaryDirectory(prefix='zec-chart-offline-') as tmp:
            p = subprocess.run([sys.executable, 'tools/v18_2_0_chart_dependency_offline_browser.py',tmp],
                cwd=ROOT,text=True,capture_output=True,timeout=90)
            self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
            report=json.loads((Path(tmp)/'report.json').read_text())
            self.assertEqual(report['status'],'PASS')
            self.assertEqual(report['chart_js_parity'],'NOT_EVALUABLE')
            self.assertEqual(report['pi_3b_performance'],'NOT_EVALUABLE')
            self.assertEqual(report['release'],'RELEASE_HOLD')
            self.assertEqual([x['width'] for x in report['checks']],[320,390,1280])
            self.assertTrue(all(x['notice']=='PASS' and x['invalid_global']=='PASS' and x['fetches']==0 for x in report['checks']))
    def test_cdn_dependency_gate_remains_explicitly_open(self):
        from tools.verify_v18_2_0_chartjs_vendor import audit
        from tests.test_v18_3_wp5_development_identity import EXPECTED
        self.assertEqual(audit(ROOT)['gate'], 'PASS')
        # Local vendor integrity is not native rendering or field acceptance.
        meta=json.loads((ROOT/'docs/ZEC_Technisches_Datenblatt.release.json').read_text())
        self.assertEqual(meta['field_acceptance'], 'NOT_EVALUABLE_BEFORE_INSTALLATION')
        self.assertEqual(meta['release_hold'], EXPECTED['stage']=='HELD')
    def test_missing_chart_guard_precedes_graph_fetch_and_preserves_release_hold(self):
        # Genuine dependency failure remains fail-closed even in released package.
        s=(ROOT/'static/graph_v14_1.js').read_text()
        self.assertIn('chartDependencyAvailable()',s)
        self.assertIn('markMissingChartDependency()',s)
        self.assertLess(s.index('async function init(){if(!chartDependencyAvailable()'),s.index("state.manifest=await api('/api/graph/v1/workspace'"))
        installer=(ROOT/'tools/install_zendure_controller.sh').read_text()
        from tests.test_v18_3_wp5_development_identity import EXPECTED
        self.assertIn(EXPECTED['hold_key'] + ('=1' if EXPECTED['stage']=='HELD' else '=0'), installer)
        self.assertIn('verify_build_evidence_at "$STAGED_ROOT"',installer)
        self.assertIn('verify_manifest_at "$STAGED_ROOT"',installer)

if __name__=='__main__': unittest.main()
