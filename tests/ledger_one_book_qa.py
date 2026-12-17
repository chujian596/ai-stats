# -*- coding: utf-8 -*-
"""一套账目联通性：飞单页、上家结算单、账单、实际盈亏、总飞必须同一数。
F-319 自留口径：自动飞关时客户二三本金自留、不上家；只有手飞/多飞算飞出去。
自动飞开时客户二三整包飞上家，再叠加手飞/多飞。期望按新口径实测重造。"""
import sys, re
from playwright.sync_api import sync_playwright
FAIL=[]
def chk(n,c,d=''):
    print(('PASS ' if c else 'FAIL ')+n+(('  '+str(d)) if d else ''))
    if not c: FAIL.append(n)

def setup(pg, manual, undone, special, autoFly):
    pg.evaluate("""([manual,undone,special,autoFly])=>{
      localStorage.clear(); var p=selfFlyPeriod();
      orders=[{id:'c1',customer:'散客',raw:'三中三 12.24.48 各375',
        lines:[{r:'三中三 12.24.48 各375',a:375,hk:false}],price:375,qty:1,amount:375,
        codes:['三中三:12,24,48'],codeAmts:{'三中三:12,24,48':375},
        createdAt:'2026/11/27 04:50:00',originShop:'A'}]; hkOrders=[];
      flownPerPos={}; flownReal={};
      if(special>0){ flownPerPos['22']=special; flownReal['22']=special; }
      if(manual>0) localStorage.setItem(sk('manualFlyHistory'),JSON.stringify([{id:1,p:p,
        txt:'三中三 12-24-37 / 12-23-36 各组10 ×4',
        batch:[{k:'_em_total',amt:manual}],applied:true,undone:undone}]));
      localStorage.setItem(sk('autoFlyOn'), autoFly?'1':'0');
      autoFlyOn=autoFly; renderAll();
    }""",[manual,undone,special,autoFly])
    pg.wait_for_timeout(400)

# (名称, 手飞amt, 撤销手飞, 特号飞位置, 自动飞, 二三em期望, 总飞期望, 明细块对平额)
# 数据层 em/总飞 按自留口径；明细块展示全量二三注码（客户单+手飞），对平额另算。
SCEN=[
  ('客户375+手飞40 自动飞关', 40, False, 0,   0, 40,  40,  415),
  ('客户375+手飞40 自动飞开', 40, False, 0,   1, 415, 415, 415),
  ('撤销手飞 自动飞关',       40, True,  0,   0, 0,   0,   375),
  ('撤销手飞 自动飞开',       40, True,  0,   1, 375, 375, 375),
  ('特号1000叠加 自动飞关',   40, False, 1000,0, 40,  1040, 415),
  ('特号1000叠加 自动飞开',   40, False, 1000,1, 415, 1415, 415),
]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/local/bin/chromium',args=['--no-sandbox'])
    for name,manual,undone,special,autoFly,emExpect,total,blockChk in SCEN:
        pg=b.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        pg.goto('http://127.0.0.1:8765/app-pro.html?nock=1&cb=led'+str(manual)+str(undone)+str(autoFly)+str(special),wait_until='load')
        setup(pg,manual,undone,special,autoFly)
        data=pg.evaluate("""()=>{
          const FB=flyBook(null), D=upSettleData(), B=buildBill(), A=actualPnL();
          return {em:FB.em, emBack:FB.emBack, fly:D.totalFly, emFly:(D.cats.filter(c=>c.k==='em')[0]||{}).fly,
            detailEm:(D.detail.em||[]).reduce((s,x)=>s+(Number(x.amt)||0),0), detailText:JSON.stringify(D.detail.em||[]),
            billFly:B.fly, billEm:((B.cats||[]).filter(c=>c.k==='em')[0]||{}).fly,
            pnlFly:A.flyOut, allFly:totalFlownReal(), copy:window._upCopy||''};
        }""")
        txt=pg.locator('#upDetail').inner_text(); flat=re.sub(r'\s+',' ',txt)
        chk(name+'：明细对平'+str(blockChk), ('✓ 明细对平：'+str(blockChk)) in flat, flat[-100:])
        chk(name+'：页面合计'+str(special+blockChk), ('='+str(special+blockChk)) in flat.replace(' ',''), flat[-100:])
        chk(name+'：flyBook.em='+str(emExpect), data['em']==emExpect, data['em'])
        chk(name+'：上家结算em='+str(emExpect), data['emFly']==emExpect, data['emFly'])
        chk(name+'：上家结算总飞='+str(total), data['fly']==total, data['fly'])
        chk(name+'：账单飞='+str(total), data['billFly']==total, data['billFly'])
        chk(name+'：账单二三='+str(emExpect), data['billEm']==emExpect, data['billEm'])
        chk(name+'：实际盈亏飞='+str(total), data['pnlFly']==total, data['pnlFly'])
        chk(name+'：总飞='+str(total), data['allFly']==total, data['allFly'])
        chk(name+'：上家明细合计='+str(emExpect), data['detailEm']==emExpect, data['detailEm'])
        if not undone:
            chk(name+'：明细有手飞二三', '手飞二三' in txt)
            chk(name+'：复制文本有手飞二三', '手飞二三' in data['copy'])
            chk(name+'：表头标了手飞40', ('＋手飞40' in flat.replace(' ','')) or ('手飞 40' in data['copy']))
        else:
            chk(name+'：撤销不显示手飞', ('手飞二三' not in txt) and ('手飞二三' not in data['copy']))
        chk(name+'：无 JS 报错', not errs, errs[:2])
        pg.close()
    b.close()
print('\nFAILS',len(FAIL)); sys.exit(1 if FAIL else 0)
