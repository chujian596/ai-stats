#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F-333 单内分段标注门禁：一次粘贴仍是一笔，笔内按段标玩法/单价，单段单不显示段标签。
用法：PAGE=app-pro.html python3 tests/seg_label_qa.py
断言全部走真实落账 + 真实 DOM 读取，不靠直调渲染函数伪造 HTML。"""
import os, sys, threading
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME", "/usr/local/bin/chromium")
PAGE = os.environ.get("PAGE", os.environ.get("ZB_PAGE", "app-pro.html"))

STUB = """
window.showPreviewDlg=(d,ok)=>{try{ok&&ok()}catch(e){}};
window.myAlert=function(){};
window.myConfirm=function(m,ok){try{ok&&ok(true)}catch(e){}};
window.myChoice=function(a,b,c,d){try{(typeof c==='function'?c:d)&&(typeof c==='function'?c:d)(0)}catch(e){}};
window.showParseFailDialog=function(){};window.showFixDialog=function(){};window.showMultiDlg=function(){};
window.showAmbigAmountDlg=function(){window._waveChoice='perNum';window._texiaoChoice='perZod';};
"""

MIX_TE   = "特虎狗各5 特马龙兔各10"                 # 混单价特肖（40 + 130 = 170）
MIX_COMB = "二中二31.43各20 三中二15.36.19各10"      # 混玩法组合（20 + 10 = 30）
SINGLE   = "平龙各80"                              # 单段单

fails = []
def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra if not cond else "")
    if not cond: fails.append(name)

def save(pg, text, partner):
    return pg.evaluate("""(a)=>{
      zdanCtx.on=true; zdanCtx.partner=a.p; doSave(a.s); zdanCtx.on=false;
      var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
      var list=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
      var o=list.filter(function(x){return x.partner===a.p;});
      var last=o[o.length-1]||null;
      return {n:list.length, mine:o.length, order: last? {amt:Math.round(last.amount*100)/100, qty:last.qty,
        lines:(last.lines||[]).map(function(l){return {r:l.r,a:Math.round((l.a||0)*100)/100,play:l.play||'',unit:l.unit,isPer:!!l.isPer,codes:(l.codes||[]).length};})}:null};
    }""", {"s": text, "p": partner})

def render(pg):
    pg.evaluate("""()=>{ var el=document.getElementById('tab-zdan'); if(el) el.style.display='';
      document.querySelectorAll('.tab-panel').forEach(function(p){ if(p.id!=='tab-zdan') p.style.display='none'; });
      var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
      var list=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
      list.forEach(function(o){ zdanOpenGrp[o.customer||'未分组']=true; });
      zdanRender(); }""")
    pg.wait_for_timeout(250)

def dom(pg):
    return pg.evaluate("""()=>{
      var rows=[].slice.call(document.querySelectorAll('#zdanGrps .zd-grp-body .row'));
      return rows.map(function(r){
        return {segs:[].slice.call(r.querySelectorAll('.zd-seg')).map(function(s){return s.innerText.replace(/\\n/g,' ').trim()}),
                nums:[].slice.call(r.querySelectorAll('.zd-segd .nums')).map(function(s){return s.innerText.trim()}),
                dets:[].slice.call(r.querySelectorAll('.zd-segd .li')).map(function(s){return s.innerText.replace(/\\n/g,' ').trim()}),
                raw:(r.querySelector('.raw')||{}).innerText||'', text:r.innerText.replace(/\\n/g,' ')};
      });
    }""")

def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 430, "height": 900})
        pg.set_default_timeout(15000)
        pg.goto("http://127.0.0.1:%d/%s?nock=1" % (port, PAGE))
        pg.wait_for_timeout(1200)
        pg.evaluate(STUB)
        pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}")

        # C1 混段特肖：订单数只 +1（不按段拆笔）
        r1 = save(pg, MIX_TE, "张伟")
        chk("C1 混段特肖只落 1 笔（订单数不按段增加）", r1["mine"] == 1 and r1["n"] == 1, str(r1))
        o1 = r1["order"] or {}
        lines1 = o1.get("lines") or []
        chk("C2 该笔内有 2 段且合计=170", len(lines1) == 2 and abs(o1.get("amt", 0) - 170) < 0.01
            and abs(sum(l["a"] for l in lines1) - 170) < 0.01, str(o1))
        chk("C3 两段都带玩法与单价（特肖 / 5 与 10）",
            all(l["play"] == "特肖" for l in lines1) and [l["unit"] for l in lines1] == [5, 10], str(lines1))

        # C4 混玩法组合
        r2 = save(pg, MIX_COMB, "李娜")
        lines2 = (r2["order"] or {}).get("lines") or []
        chk("C4 混玩法组合仍 1 笔，段玩法=二中二/三中二，合计 30",
            r2["mine"] == 1 and len(lines2) == 2 and [l["play"] for l in lines2] == ["二中二", "三中二"]
            and abs((r2["order"] or {}).get("amt", 0) - 30) < 0.01, str(r2["order"]))

        # C5 单段单不显示段标签
        save(pg, SINGLE, "王强")

        render(pg)
        rows = dom(pg)
        zh = [r for r in rows if "张伟" in "".join(r["segs"]) or "特肖" in "".join(r["segs"])]
        chk("C5 多段行显示段一/段二标签（真实 DOM）",
            any(len(r["segs"]) == 2 and "段一" in r["segs"][0] and "段二" in r["segs"][1] for r in rows),
            str([r["segs"] for r in rows]))
        chk("C6 每段有独立明细行（号码 + 单价×数量）",
            any(len(r["dets"]) == 2 and len(r["nums"]) == 2 for r in rows), str([(r["dets"], r["nums"]) for r in rows]))
        chk("C7 单段单走原文单行，不出现段标签",
            any(r["raw"].startswith("平龙各80") and not r["segs"] for r in rows),
            str([(r["raw"], r["segs"]) for r in rows]))
        br.close()
    httpd.shutdown()
    print("\n%d/%d 通过" % (7 - len(fails), 7))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
