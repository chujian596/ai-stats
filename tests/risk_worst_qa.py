"""特号最坏必须扫全部 49 个号的实际自留，不能只拿注额最大的号。"""
import sys
from playwright.sync_api import sync_playwright
FAIL=[]
def chk(n,c,d=''):
    print(('PASS ' if c else 'FAIL ')+n+(('  '+str(d)) if d else ''))
    if not c: FAIL.append(n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox'])
    pg=b.new_page(viewport={'width':430,'height':1000}); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://127.0.0.1:8765/app-pro.html?nock=1&cb=rwqa',wait_until='load'); pg.wait_for_timeout(300)
    pg.evaluate("()=>{localStorage.clear();localStorage.setItem('ai_preview_enabled','0');}")
    pg.goto('http://127.0.0.1:8765/app-pro.html?nock=1&cb=rwqa2',wait_until='load'); pg.wait_for_timeout(400)
    pg.evaluate("(t)=>{document.getElementById('input').value=t;doSave();}",'02 700\n08 300'); pg.wait_for_timeout(400)
    # 注额最大的 02 飞得多、只剩 30；08 注额小但只剩 50。最坏应取 50，而不是 02 的 30。
    pg.evaluate("""()=>{
      splitTakeAll=100;
      flownPerPos={'02':670,'08':250}; flownReal={'02':670,'08':250};
      localStorage.setItem(sk('flownPerPos'),JSON.stringify(flownPerPos));
      localStorage.setItem(sk('flownReal'),JSON.stringify(flownReal));
      renderRisk();
    }""")
    pg.wait_for_timeout(400)
    rows=pg.evaluate("()=>Array.from(document.querySelectorAll('#rkGroupTable tbody tr')).map(r=>Array.from(r.children).map(x=>x.innerText.trim().replace(/,/g,'')))")
    spec=rows[0]
    chk('特号下注/已飞/自留=1000/920/80',spec[1:5]==['1000','920','0','80'],spec)
    chk('特号最坏=-2270（80-47×50）',spec[5]=='-2270',spec)
    chk('整盘最坏同口径',rows[4][5]=='-2270',rows[4])
    chk('按当前最坏按钮取实际值',pg.evaluate("()=>window.__curWorst")==-2270,pg.evaluate("()=>window.__curWorst"))
    chk('无 JS 报错',not errs,errs[:2])
    b.close()
print('FAILS',len(FAIL)); sys.exit(1 if FAIL else 0)
