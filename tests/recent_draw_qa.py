"""首页订单输入区「最近开奖」10/30 期：能开、能切、最新一期优先、无 JS 错。
断言不写死期号/开奖号码，全部读页面当前真实数据，只校验结构与排序。"""
import re, sys
from playwright.sync_api import sync_playwright
FAIL=[]
def chk(n,c,d=''):
    print(('PASS ' if c else 'FAIL ')+n+(('  '+str(d)) if d else ''))
    if not c: FAIL.append(n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox'])
    pg=b.new_page(viewport={'width':430,'height':900}); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto('http://127.0.0.1:8765/app-pro.html?nock=1&cb=rdqa',wait_until='load'); pg.wait_for_timeout(400)
    chk('首页有「最近开奖」入口', pg.locator('#recentDrawToggle').count()==1)
    pg.click('#recentDrawToggle'); pg.wait_for_timeout(900)
    chk('默认展示10期', pg.locator('.rd-row').count()==10, pg.locator('.rd-row').count())
    meta=pg.locator('#recentDrawMeta').inner_text()
    chk('总数标成历史库而不是已载入', '历史库' in meta, meta)
    m=re.search(r'历史库\s*(\d+)\s*期', meta)
    chk('历史库总数为正整数', bool(m) and int(m.group(1))>0, meta)
    sh=pg.evaluate("getComputedStyle(document.querySelector('.rd-sp')).boxShadow")
    chk('特码没有金色光圈', '251, 191, 36' not in sh and '2px' not in sh, sh)
    head=pg.locator('.rd-row').first.inner_text()
    chk('首行带期号格式', bool(re.search(r'\d+期', head)), head[:40])
    x0=pg.evaluate("()=>{var L=recentDrawList(); return L.length?L[0]:null;}")
    chk('首条 6 个平码', bool(x0) and len(x0['regularNums'])==6, x0 and x0['regularNums'])
    chk('首条特码 1–49 且带生肖', bool(x0) and 1<=x0['specialNum']<=49 and bool(x0['specialZod']),
        x0 and (x0['specialNum'], x0['specialZod']))
    pg.click("text=30期"); pg.wait_for_timeout(300)
    chk('切到30期',pg.locator('.rd-row').count()==30,pg.locator('.rd-row').count())
    # 本机新一期：在当前最大期号上 +1，应排最前，且不挤掉展示条数
    maxP=pg.evaluate("()=>Math.max.apply(null, recentDrawList().map(x=>x.p))")
    newP=maxP+1
    pg.evaluate("(p)=>{lastDraw={specialNum:12,regularNums:[1,2,3,4,5,6],period:p};saveLastDraw();}",newP)
    pg.wait_for_timeout(300)
    rows=pg.locator('.rd-row').count()
    first2=pg.locator('.rd-row').first.inner_text()
    chk('本机新一期排最前', f'{newP}期' in first2 and '12' in first2, first2)
    chk('新一期不挤掉总数',rows==30,rows)
    chk('无 JS 报错',not errs,errs[:2])
    b.close()
print('FAILS',len(FAIL)); sys.exit(1 if FAIL else 0)
