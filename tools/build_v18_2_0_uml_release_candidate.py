#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stage a fully source-bound V18.2.0 UML atlas without claiming manual signoff.

Historical RC1 and the published V18.1.1 atlas are immutable inputs.
Only 09, 21, and 23 carry edited DOT content, the 20 other pages remain
byte-identical to reviewed V18.1.1 originals. No release gate is set to PASS.
"""
from __future__ import annotations
import hashlib,json,shutil,subprocess
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from version import APP_VERSION_LABEL,APP_BUILD_ID
SRC=ROOT/'docs/releases/v18.2.0/uml_rc1'
OLD=ROOT/'docs/architecture/uml'
OUT=ROOT/'docs/releases/v18.2.0/uml_release_candidate'
MODIFIED={'09','21','23'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def transform(idx,s):
 if idx=='09':
  s=s.replace('V18.1.1 Source-Kandidat; physische Wirkung nur episodenspezifisch','V18.2.0-Quellenstand; physische Wirkung nur episodenspezifisch')
  s=s.replace('BATTERY CARE · V18.1.1 (Entwicklungsquelle)','BATTERY CARE · V18.2.0 (geschützter Reglerkern)')
  s=s.replace('V18.2.0 RC1: Graph-/Care-Consumer (read-only)','V18.2.0: Graph-/Care-Consumer (read-only)')
 elif idx=='21':
  s=s.replace('Getrennte Status-/Mess-/Regel-Takte (V18.1.1)','Getrennte Status-/Mess-/Regel-Takte (V18.2.0)')
  s=s.replace('BATTERY CARE · V18.1.1 (Source-Kandidat)','BATTERY CARE · V18.2.0 (Source)')
  s=s.replace('V18.2.0 RC1: Graph-Workspace','V18.2.0: Graph-Workspace')
  s=s.replace('Graph/Chart-Paritaet und Pi-3B+ Test OPEN (A01)','Offline-Chart.js 4.6.1 Browser PASS; realer Pi-Test ausstehend')
 elif idx=='23':
  s=s.replace('ZEC V18.2.0 RC1 | Historische Battery-Care-Evidenz (Entwurf)','ZEC V18.2.0 | Historische Battery-Care-Evidenz')
 return s

def build():
 if OUT.exists():raise ValueError('CANDIDATE_OUTPUT_EXISTS_REMOVE_ONLY_AFTER_REVIEW')
 if APP_VERSION_LABEL!='V18.2.0':raise ValueError('WRONG_VERSION')
 baseline=json.loads((OLD/'manifest.json').read_text())
 source=json.loads((SRC/'manifest.json').read_text())
 assert len(baseline['diagrams'])==22 and len(source['diagrams'])==23
 OUT.mkdir(parents=True)
 for extra in ('INDEX.md','INDEX.html','SOURCE_AND_VISUAL_REVIEW.md'):
  shutil.copy2(SRC/extra,OUT/extra)
 rows=[]
 for d in source['diagrams']:
  idx=d['id'];now=dict(d)
  old=next((x for x in baseline['diagrams'] if x['id']==idx),None)
  for k in ('source','rendered_svg','rendered_png'):
   a=SRC/d[k];dest=OUT/d[k];dest.parent.mkdir(parents=True,exist_ok=True)
   if sha(a)!=d[k+'_sha256']:raise ValueError('SRC_HASH_MISMATCH:'+idx+':'+k)
   shutil.copy2(a,dest)
  if idx in MODIFIED:
   dot=OUT/now['source'];oldbytes=dot.read_text();newbytes=transform(idx,oldbytes)
   if oldbytes==newbytes:raise ValueError('NO_CHANGE:'+idx)
   dot.write_text(newbytes)
   svg=OUT/now['rendered_svg'];png=OUT/now['rendered_png']
   for fmt,dest in [('svg',svg),('png',png)]:
    q=subprocess.run(['dot','-T'+fmt,str(dot),'-o',str(dest)],capture_output=True,timeout=25)
    if q.returncode:raise ValueError('DOT_RENDER:'+idx+':'+q.stderr.decode(errors='replace'))
   now['status']='ADAPTED_TECHNICAL_CANDIDATE' if idx!='23' else 'NEW_TECHNICAL_CANDIDATE'
  else:
   assert old is not None and all(old[k+'_sha256']==now[k+'_sha256'] for k in ('source','rendered_svg','rendered_png'))
   now['status']='INHERITED_REVIEWED_UNCHANGED_CANDIDATE'
  for k in ('source','rendered_svg','rendered_png'):
   now[k+'_sha256']=sha(OUT/now[k])
  for tr in now['source_traces']:
   p=ROOT/tr['symbol'].split('::')[0]
   if not p.is_file() or sha(p)!=tr['sha256']:raise ValueError('SOURCE_TRACE_MISMATCH:'+idx+':'+tr['symbol'])
  now['manual_review']='PENDING'
  rows.append(now)
 result={'schema':'ZEC_V18_2_0_UML_RELEASE_CANDIDATE_V1',
   'status':'SOURCE_BOUND_VISUAL_REVIEW_REQUIRED','manual_review':'PENDING',
   'release':APP_VERSION_LABEL,'build_id':APP_BUILD_ID,'release_gate':'RELEASE_HOLD',
   'parent_release':'V18.1.1','original_rc1_manifest_sha256':sha(SRC/'manifest.json'),
   'published_v18_1_1_manifest_sha256':sha(OLD/'manifest.json'),
   'changed_diagram_ids':sorted(MODIFIED),
   'inherited_byteidentical_count':20,'diagrams':rows}
 (OUT/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'gate':'TECHNICAL_CANDIDATE_PASS','manual_review':'PENDING','diagrams':len(rows),'modified':sorted(MODIFIED)},indent=2))
if __name__=='__main__':build()
