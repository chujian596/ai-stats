#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F-335 生肖价口径门禁：按字面走（各肖/斜杠=每肖，各数/各号=每号），
没写清的按号但随行标记「口径待定」，在对照表里行内二选一改口径（真实 DOM 点击）。
用法：PAGE=app-pro.html python3 tests/f335_qa.py
"""
import os, sys, threading
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME", "/usr/local/bin/chromium")
PAGE = os.environ.get("PAGE", "app-pro.html")

STUB = """
window.showPreviewDlg=(d,ok)=>{try{ok&&ok()}catch(e){}};
window.myAlert=function(){};
window.myConfirm=function(m,ok){try{ok&&ok(true)}catch(e){}};
window.myChoice=function(a,b,c,d){try{(typeof c==='function'?c:d)&&(typeof c==='function'?c:d)(0)}catch(e){}};
window.showParseFailDialog=function(){};window.showFixDialog=function(){};window.showMultiDlg=function(){};
window.showAmbigAmountDlg=function(){window._waveChoice='perNum';window._texiaoChoice='perZod';};
"""

fails = []
def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, ("" if cond else str(extra)[:400]))
    if not cond: fails.append(name)

JSSAVE = """(a)=>{
  localStorage.clear();
  zdanCtx.on=true; zdanCtx.partner='T'; doSave(a.s); zdanCtx.on=false; zdanCtx.partner='';
  var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
  var list=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
  var o=list[list.length-1]||null;
  var u=Object.keys(localStorage).filter(x=>x.indexOf('zdan_unrecog')>=0)[0];
  var ul=u?JSON.parse(localStorage.getItem(u)||'[]'):[];
  return o?{amt:Math.round(o.amount*100)/100, qty:o.qty, codes:(o.codes||[]).slice(),
            lines:(o.lines||[]).map(l=>({a:Math.round((l.a||0)*100)/100, n:(l.codes||[]).length, codes:(l.codes||[]).slice()})),
            un:ul.length}:{amt:null, lines:[], codes:[], un:ul.length};
}"""

def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/%s?nock=1" % (httpd.server_address[1], PAGE)
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 430, "height": 900})
        pg.goto(base, wait_until="load", timeout=30000)
        pg.evaluate("try{localStorage.clear()}catch(e){}")
        pg.evaluate(STUB)
        pg.set_default_timeout(8000)

        # A1 龙虎兔100（没写各/肖）→ 按号 12 号 1200
        r = pg.evaluate(JSSAVE, {"s": "龙虎兔100"})
        chk("A1 龙虎兔100 按号 1200", r["amt"] == 1200 and r["qty"] == 12 and r["un"] == 0, r)

        # A2 蛇马羊虎100 → 17 号 1700
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎100"})
        chk("A2 蛇马羊虎100 按号 1700", r["amt"] == 1700 and r["qty"] == 17, r)

        # A3 各肖 → 400，四注各 100，号码表为该肖号码
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎各肖100"})
        chk("A3 各肖 400 四注", r["amt"] == 400 and len(r["lines"]) == 4 and all(l["a"] == 100 for l in r["lines"]), r)

        # A4 斜杠没写各肖 = 按号 → 17 号 1700（F-347，客户拍板：不注明就不猜，列表点「修改」选）
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎/100"})
        chk("A4 生肖/价 1700 十七号", r["amt"] == 1700 and r["qty"] == 17, r)

        # A5 各肖 + 斜杠 同时写 → 400（旧版算成 650）
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎各肖/100"})
        chk("A5 各肖+斜杠 仍 400", r["amt"] == 400 and len(r["lines"]) == 4, r)

        # A6 各数 = 每号 → 120（不受每肖影响）
        r = pg.evaluate(JSSAVE, {"s": "特虎各数30"})
        chk("A6 各数 120 一号一价", r["amt"] == 120 and len(r["lines"]) == 1 and r["lines"][0]["n"] == 4, r)

        # A7 号码核对：各肖四注号码并集 = 17 个，且每注只含该肖号
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎各肖100"})
        union = sorted(set(c for l in r["lines"] for c in l["codes"]))
        chk("A7 各肖号码并集 17 个无杂质", len(union) == 17 and r["qty"] == 17, union)
        chk("A7b 每注号数 4/5/4/4", sorted([l["n"] for l in r["lines"]]) == [4, 4, 4, 5], [l["n"] for l in r["lines"]])

        # A8 同一单里混写各肖/各数：各按各的字面，不互相串台
        r = pg.evaluate(JSSAVE, {"s": "特虎100\n蛇马羊虎各肖100"})
        chk("A8 混写 特虎100+各肖100 = 800 五注", r["amt"] == 800 and len(r["lines"]) == 5 and r["un"] == 0, r)

        # A9 反向混写：各肖在前、裸生肖价在后 => 400 + 1200 = 1600
        r = pg.evaluate(JSSAVE, {"s": "蛇马羊虎各肖100\n龙虎兔100"})
        chk("A9 混写 各肖100+龙虎兔100 = 1600 五注", r["amt"] == 1600 and len(r["lines"]) == 5 and r["un"] == 0, r)

        # B 对照表：口径待定标记 + 行内改口径（真实 DOM 点击）
        pg.evaluate("""()=>{
          localStorage.clear();
          var b={items:[], fails:[], tag:'F335', roster:zdanLoadPartners()};
          zdanCtx.batch=b; zdanCtx.on=true; zdanCtx.partner='日日顺心';
          doSave('蛇马羊虎/100');
          zdanCtx.on=false; zdanCtx.partner='';
          zdanCtx.batch=null;
          showZdanBatchDlg(b);
        }""")
        pg.wait_for_selector("#zbOv", timeout=8000)
        txt = pg.inner_text("#zbBody")
        chk("B1 出现口径待定提示", "△！" in txt and "没注明各肖还是各号" in txt and "修改" in txt, txt[:200])
        chk("B2 顶部计数口径待定 1", "△！待确认 1" in pg.inner_text("#zbHead"), pg.inner_text("#zbHead")[:200])
        before = pg.inner_text("#zbFoot")

        pg.click("#zbRow-0_0 .zb-warn-btn")
        pg.wait_for_selector("#zbRow-0_0 .zb-pick", timeout=5000)
        pick = pg.inner_text("#zbRow-0_0 .zb-pick")
        chk("B3 二选一给出两种总额", "1700" in pick and "400" in pick, pick[:200])

        # 点「按肖 100」那一行
        pg.click("#zbRow-0_0 .zb-pick .zb-opt:nth-child(2)")
        pg.wait_for_timeout(200)
        body2 = pg.inner_text("#zbBody")
        foot2 = pg.inner_text("#zbFoot")
        chk("B4 改成每肖后行内金额 400", "400" in body2 and "1700" not in body2, body2[:300])
        chk("B5 合计从 1700 变 400", "1700" in before and "400" in foot2, (before, foot2))
        head2 = pg.inner_text("#zbHead")
        chk("B5b 已选后不再计口径待定", "待确认" not in head2, head2[:200])
        chk("B5c 行内标出已选口径", "（已选）" in body2, body2[:300])

        pg.click("#zbFoot .zb-btn")
        pg.wait_for_timeout(400)
        saved = pg.evaluate("""()=>{
          var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
          var list=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
          var o=list[list.length-1];
          return o?{amt:Math.round(o.amount*100)/100, qty:o.qty, n:(o.lines||[]).length,
                    lines:(o.lines||[]).map(l=>({a:l.a,n:(l.codes||[]).length}))}:null;
        }""")
        chk("B6 落账后金额 400 / 4 注", saved and saved["amt"] == 400 and saved["n"] == 4, saved)
        chk("B7 落账后号码 17 个", saved and saved["qty"] == 17, saved)

        # B8 改回：再切按号，金额回 1700，仍算已选不再计待定
        pg.evaluate("""()=>{
          localStorage.clear();
          var b={items:[], fails:[], tag:'F335b', roster:zdanLoadPartners()};
          zdanCtx.batch=b; zdanCtx.on=true; zdanCtx.partner='日日顺心';
          doSave('蛇马羊虎100');
          zdanCtx.on=false; zdanCtx.partner=''; zdanCtx.batch=null;
          showZdanBatchDlg(b);
        }""")
        pg.wait_for_selector("#zbOv")
        pg.click("#zbRow-0_0 .zb-warn-btn")
        pg.wait_for_selector("#zbRow-0_0 .zb-pick")
        pg.click("#zbRow-0_0 .zb-pick .zb-opt:nth-child(2)")   # 先切按肖
        pg.wait_for_timeout(150)
        pg.click("#zbRow-0_0 .zb-warn-btn")                     # 再点改回
        pg.wait_for_selector("#zbRow-0_0 .zb-pick")
        pg.click("#zbRow-0_0 .zb-pick .zb-opt:nth-child(1)")    # 切回按号
        pg.wait_for_timeout(200)
        foot3 = pg.inner_text("#zbFoot")
        chk("B8 改回按号回 1700", "1700" in foot3 and "400" not in foot3.split("已准备")[-1], foot3[:200])
        chk("B8b 改回后仍不计待定", "口径待定" not in pg.inner_text("#zbHead"), pg.inner_text("#zbHead")[:200])

        # C 三态开关已移除
        has = pg.evaluate("()=>!!document.getElementById('zdanTzodBlock')")
        chk("C1 特肖多肖三态开关已移除", has is False, has)

        br.close()
    httpd.shutdown()
    total = 11 + 11
    print("\n%d/%d 通过" % (total - len(fails), total))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
