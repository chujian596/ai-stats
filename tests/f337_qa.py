#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F-337 总单按期归档门禁：无期号拦截 / 归档清空 / 合计正确 / 历史回看 / 作废 / 删档 / 同期合并。
用法：PAGE=app-pro.html python3 tests/f337_qa.py
"""
import os, sys, threading, re, subprocess
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME", "/usr/local/bin/chromium")
PAGE = os.environ.get("PAGE", "app-pro.html")

fails = []
def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, ("" if cond else str(extra)[:400]))
    if not cond: fails.append(name)

STUB = """
window.showPreviewDlg=(d,ok)=>{try{ok&&ok()}catch(e){}};
window.myAlert=function(m){ window.__alert=m; };
window.myConfirm=function(m,ok){ window.__confirm=m; try{ok&&ok(true)}catch(e){} };
window.myChoice=function(a,b,c,d){try{(typeof c==='function'?c:d)&&(typeof c==='function'?c:d)(0)}catch(e){}};
window.showParseFailDialog=function(){};window.showFixDialog=function(){};window.showMultiDlg=function(){};
window.showAmbigAmountDlg=function(){window._waveChoice='perNum';window._texiaoChoice='perZod';};
"""

SAVE = """(a)=>{
  zdanCtx.on=true; zdanCtx.partner=a.p; zdanCtx.batch=null; doSave(a.s); zdanCtx.on=false; zdanCtx.partner='';
  var o=zdanLoadOrders(); return {n:o.length, amt:o.length?o[o.length-1].amount:null};
}"""

SEED_DRAW = """()=>{
  var d={period:358, specialNum:17, regularNums:['02','14','26','38','07','19','01'], zcode:'蛇'};
  window.lastDraw=d; try{ localStorage.setItem(sk('lastDraw'), JSON.stringify(d)); localStorage.setItem(sk('lastDrawPeriod'),'358'); }catch(e){}
  return true;
}"""

def syntax_check(html_path):
    s = open(html_path, encoding='utf-8').read()
    blocks = re.findall(r'<script[^>]*>(.*?)</script>', s, re.S)
    bad = []
    for i, b in enumerate(blocks):
        if len(b) < 80: continue
        os.makedirs('/tmp/zb', exist_ok=True)
        open('/tmp/zb/_c.js', 'w', encoding='utf-8').write(b)
        r = subprocess.run(['node', '--check', '/tmp/zb/_c.js'], capture_output=True, text=True)
        if r.returncode != 0: bad.append((i, r.stderr[:300]))
    return bad

def main():
    from playwright.sync_api import sync_playwright
    # 0. 语法
    bad = syntax_check(os.path.join(ROOT, PAGE))
    chk("0 JS 语法检查", not bad, bad[:2])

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

        # 1. 无开奖期号：拦截
        pg.evaluate("()=>{localStorage.clear()}")
        pg.evaluate(SAVE, {"s": "蛇马羊虎100", "p": "日日顺心"})
        r = pg.evaluate("""()=>{
          window.__alert=''; zdanArchiveAsk();
          return {alert:window.__alert, arch:zdanLoadArchive().length, orders:zdanLoadOrders().length};
        }""")
        chk("1 没期号不许归档", "自动获取开奖" in r["alert"] and r["arch"] == 0 and r["orders"] >= 1, r)

        # 2. 有期号：归档成功、合计正确、活动清空、计数 1
        pg.evaluate(SEED_DRAW)
        pg.evaluate(SAVE, {"s": "马虎狗蛇猪鼠鸡50", "p": "日日顺心"})
        r = pg.evaluate("""()=>{
          localStorage.removeItem(sk('zdan_archive_v1'));
          var before=zdanLoadOrders();
          var exp=zdanArchTotals(before, zdanDraw());
          window.__alert=''; zdanArchiveAsk();
          var a=zdanLoadArchive();
          return {alert:window.__alert.slice(0,40), n:a.length, period:a[0]&&a[0].period, totals:a[0]&&a[0].totals,
                  exp:exp, left:zdanLoadOrders().length, cnt:(document.getElementById('zdanArchN')||{}).textContent};
        }""")
        chk("2 归档成功留一档第358期", r["n"] == 1 and r["period"] == 358, r)
        chk("2b 归档合计与活动单一致", r["totals"]["n"] == r["exp"]["n"] and abs(r["totals"]["bet"] - r["exp"]["bet"]) < 0.01, r)
        chk("2c 归档后活动总单清空", r["left"] == 0, r)
        chk("2d 按钮计数变 1", str(r["cnt"]) == "1", r)

        # 3. 历史归档弹层 + 展开每人/单笔
        pg.evaluate("()=>{zdanOpenArchive()}")
        pg.wait_for_selector("#zdArchOv .zd-arch-panel")
        head = pg.inner_text("#zdArchOv")
        chk("3 历史归档显示期号", "第 358 期" in head, head[:200])
        pg.click("#zdArchOv .zd-arch-head")
        pg.wait_for_timeout(200)
        body = pg.inner_text("#zdArchOv")
        chk("3b 展开显示伙伴与单笔", "日日顺心" in body and "作废" in body, body[:300])

        # 4. 作废一笔 → 档内单数减少、重算
        before_n = pg.evaluate("()=>zdanLoadArchive()[0].totals.n")
        pg.click("#zdArchOv .zd-arch-void")
        pg.wait_for_timeout(250)
        after = pg.evaluate("()=>({n:zdanLoadArchive()[0].totals.n, voided:(zdanLoadArchive()[0].voided||[]).length})")
        chk("4 作废后单数减一并留痕", after["n"] == before_n - 1 and after["voided"] == 1, (before_n, after))

        # 5. 同期再归档 → 合并同一档（不是新增一档）
        pg.evaluate("()=>{var ov=document.getElementById('zdArchOv'); if(ov) ov.remove();}")
        pg.evaluate(SAVE, {"s": "3头各5", "p": "阿强"})
        r = pg.evaluate("""()=>{
          zdanArchiveAsk();
          var a=zdanLoadArchive();
          return {n:a.length, period:a[0].period, orders:a[0].totals.n, cnt:(document.getElementById('zdanArchN')||{}).textContent};
        }""")
        chk("5 同期合并进同一档", r["n"] == 1 and r["period"] == 358, r)
        chk("5b 合并后单数增加", r["orders"] == after["n"] + 1 and r["cnt"] == "1", (r, after))

        # 6. 删档
        r = pg.evaluate("""()=>{
          zdanOpenArchive();
          var btns=document.querySelectorAll('#zdArchOv .zd-arch-del');
          if(!btns.length) return {err:'no del btn'};
          return {btn:btns.length};
        }""")
        chk("6 有删档按钮", r.get("btn") == 1, r)
        pg.click("#zdArchOv .zd-arch-del")
        pg.wait_for_timeout(250)
        r = pg.evaluate("()=>({n:zdanLoadArchive().length, txt:(document.getElementById('zdArchOv')||{}).innerText||''})")
        chk("6b 删档后为空", r["n"] == 0 and "还没有归档" in r["txt"], r)

        # 7. 清空本期：按钮在、空库有提示、连未识别一起清、归档档数不变、伙伴名册保留
        pg.evaluate("()=>{localStorage.clear(); zdanSavePartners(['日日顺心','阿强']);}")
        pg.evaluate(SEED_DRAW)
        r = pg.evaluate("()=>{ window.__alert=''; zdanClearAll(); return {alert:window.__alert, btn:!!document.querySelector('.zd-clr-btn')}; }")
        chk("7 有清空按钮且空库有提示", r["btn"] and "本来就是空的" in r["alert"], r)

        pg.evaluate(SAVE, {"s": "蛇马羊虎100", "p": "日日顺心"})
        pg.evaluate(SAVE, {"s": "3头各5", "p": "阿强"})
        r0 = pg.evaluate("""()=>{
          zdanSaveUnrecog([{id:'un-t1', partner:'阿强', raw:'49 20 撞号', msg:'相邻号粘连', createdAt:'x'}]);
          zdanRender();
          return {un:zdanLoadUnrecog().length};
        }""")
        chk("7a 先挂一条未识别", r0["un"] == 1, r0)
        r = pg.evaluate("""()=>{
          window.__m=''; window.myConfirm=function(m,ok){ window.__m=m; try{ok&&ok(true)}catch(e){} };
          var a0=zdanLoadArchive().length;
          zdanClearAll();
          return {msg:window.__m, orders:zdanLoadOrders().length, un:zdanLoadUnrecog().length,
                  arch:zdanLoadArchive().length, a0:a0, partners:zdanLoadPartners().length};
        }""")
        chk("7b 确认文案列人数单数本金", "2 人" in r["msg"] and "本金" in r["msg"] and "未识别" in r["msg"], r)
        chk("7c 清空后订单与未识别都归零", r["orders"] == 0 and r["un"] == 0, r)
        chk("7d 清空不动归档档且伙伴名册保留", r["arch"] == r["a0"] and r["partners"] == 2, r)

        br.close()
    httpd.shutdown()
    total = len(fails) + 16
    print("\n%d/%d 通过" % (total - len(fails), total))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
