"""WP1 A3 workspace responsive browser regression on actual graph + isolated ASGI.
Usage: python tools/v18_3_0_wp1_graph_responsive_browser.py ROOT OUTPUT_JSON.
No native-origin claims; explicit storage double; graph HTML initialization precedes hash baseline.
"""
import sys, json, re, tempfile, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(sys.argv[1]).resolve();sys.path.insert(0,str(root));out=Path(sys.argv[2]);out.parent.mkdir(parents=True,exist_ok=True)
from tests.test_v18_2_0_care_real_api_integration import build_care_http_fixture
from fastapi.testclient import TestClient
from config_manager import ConfigManager,DEFAULT_CONFIG
from state import ControllerState
from web_ui import create_app,build_settings_page
results={}
def mount(page,html,css):
 page.route('**/*',lambda r:r.abort());page.set_content(re.sub(r'<link[^>]*href="/static/[^>]*>','',re.sub(r'<script[^>]*src="[^"\n]+"[^>]*></script>','',html)),wait_until='domcontentloaded')
 for file in css:page.add_style_tag(path=str(root/'static'/file))
def measure(page):
 return page.evaluate('''()=>{const width=innerWidth;return {viewport:width,root:document.documentElement.scrollWidth,body:document.body.scrollWidth,rootClient:document.documentElement.clientWidth,bodyOverflow:getComputedStyle(document.body).overflowX,main:[...document.querySelectorAll('.gf-three-column,.gf-temporal-workspace,.gf-analysis-toolbar,.gf-context-panel,.settings-main,.settings-category-sticky,.settings-section-nav')].map(e=>({cls:e.className,rect:e.getBoundingClientRect().toJSON(),client:e.clientWidth,scroll:e.scrollWidth,grid:getComputedStyle(e).gridTemplateColumns})),outliers:[...document.querySelectorAll('body *')].filter(e=>{let r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.right>width+1}).map(e=>{let r=e.getBoundingClientRect(),s=getComputedStyle(e);return {id:e.id,cls:String(e.className).slice(0,100),tag:e.tagName,right:r.right,width:r.width,left:r.left,position:s.position,overflow:s.overflowX,display:s.display,visibility:s.visibility,scroll:e.scrollWidth,client:e.clientWidth}}).sort((a,b)=>b.right-a.right).slice(0,20)}}''')
with tempfile.TemporaryDirectory(prefix='zec-differential-') as tmp,sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
 try:
  c,_,g,j=build_care_http_fixture(Path(tmp)/'graph');h=c.get('/graph').text;before=[hashlib.sha256(x.read_bytes()).hexdigest() for x in (g,j)];page=b.new_page(viewport={'width':768,'height':900},reduced_motion='reduce');mount(page,h,['status_v2.css','graph_v14_1.css'])
  def read(_,url):
   if not url.startswith('/api/graph/v1/'):raise ValueError('unexpected')
   r=c.get(url);return {'status':r.status_code,'data':r.json()}
  page.expose_binding('__read',read);page.evaluate('''()=>{const d={};Object.defineProperty(window,'localStorage',{value:{getItem:k=>d[k]??null,setItem:(k,v)=>d[k]=String(v)}});window.fetch=async u=>{const r=await window.__read(String(u));return {ok:r.status===200,status:r.status,json:async()=>r.data}}}''');lock=json.loads((root/'static/vendor/chartjs/chartjs.lock.json').read_text());page.add_script_tag(path=str(root/lock['path']));page.add_script_tag(path=str(root/'static/graph_v14_1.js'));page.wait_for_function("()=>window.Chart?.getChart(document.querySelector('#gfPowerChart')) && document.querySelector('#gfBusyBadge').hidden",timeout=30000);page.locator('[data-gf-investigation="care"]').click();page.locator('#gfBusyBadge').wait_for(state='hidden',timeout=30000);page.wait_for_timeout(200);
  widths=(320,375,390,430,760,761,768,820,900,1024,1080,1081,1120,1129,1130,1131,1140,1180,1280,1769,1920)
  rows=[]
  for kind in ('grid','storage','control','free','care'):
   page.set_viewport_size({'width':1280,'height':900});page.locator('[data-gf-investigation="'+kind+'"]').click();page.locator('#gfBusyBadge').wait_for(state='hidden',timeout=30000)
   for w in widths:
    page.set_viewport_size({'width':w,'height':900});page.wait_for_timeout(90);m=measure(page);m['investigation']=kind
    # Intermediate and desktop workspace must not overflow. On mobile the
    # page uses existing intentionally bounded internal scrollers; check
    # document root and toolbar, not the width of their offscreen children.
    boxes=[x for x in m['main'] if x['cls']=='gf-analysis-toolbar' or (w>760 and x['cls'] in ('gf-three-column','gf-temporal-workspace','gf-context-panel'))]
    m['passed']=m['root']<=w+1 and m['body']<=w+1 and all(x['scroll']<=x['client']+1 for x in boxes)
    rows.append(m);print(kind,w,'PASS' if m['passed'] else 'FAIL',m['root'],[(x['cls'],x['scroll'],x['client']) for x in boxes if x['scroll']>x['client']+1],flush=True)
  results['geometry']=rows;results['graph_db_unchanged_after_page_init']=before==[hashlib.sha256(x.read_bytes()).hexdigest() for x in (g,j)];page.close();c.close()
 finally:b.close()
results['scope']='real Chromium DOM, pinned Chart.js and real read-only ASGI Graph API; explicit Storage double; no field evidence'
results['source_sha256']={f:hashlib.sha256((root/f).read_bytes()).hexdigest() for f in ('static/graph_v14_1.css','static/graph_v14_1.js','graph_ui/page.py')}
results['pass']=sum(r['passed'] for r in results['geometry']);results['fail']=len(results['geometry'])-results['pass']
out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n');print(out,results['pass'],results['fail']);sys.exit(0 if results['fail']==0 and results['graph_db_unchanged_after_page_init'] else 1)
