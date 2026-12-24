#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F-332 总单批量门禁：一次解析一次落账 / 左右对照 / 逐笔可改 / 未识别跳转。
用法：PAGE=app-pro.html python3 tests/zbatch_qa.py
每条用例都走真实 DOM 点击，不直调页面函数断言。"""
import os, sys, threading, json
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME", "/usr/local/bin/chromium")
PAGE = os.environ.get("PAGE", os.environ.get("ZB_PAGE", "app-pro.html"))

STUB = """
window.showPreviewDlg=(d,ok)=>{try{ok&&ok()}catch(e){}};
window.myAlert=function(m){window.__alerts=(window.__alerts||[]).concat([String(m)])};
window.myConfirm=function(m,ok){try{ok&&ok(true)}catch(e){}};
window.myChoice=function(a,b,c,d){try{(typeof c==='function'?c:d)&&(typeof c==='function'?c:d)(0)}catch(e){}};
window.showParseFailDialog=function(){};window.showFixDialog=function(){};window.showMultiDlg=function(){};
window.showAmbigAmountDlg=function(){};
"""

MULTI = "张伟\n2026年12月24日 20:15\n平龙各80\n李娜\n2026年12月24日 20:20\n15.36.19.12各15\n"
BAD   = "张伟\n2026年12月24日 20:15\n特马龙兔\n平龙各80\n"
ONE   = "张伟\n2026年12月24日 20:15\n15.36.19.12各15\n特马龙兔\n"

fails = []
def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra if not cond else "")
    if not cond: fails.append(name)

def open_batch(pg, text, sel=None):
    return pg.evaluate("""(a)=>{
      localStorage.clear(); window.__alerts=[];
      if(a.sel!==null) zdanSelPartner=a.sel;
      document.getElementById('zdanTA').value=a.s;
      zdSaveOrder();
      return !!document.getElementById('zbOv');
    }""".replace("localStorage", "localStorage"), {"s": text, "sel": sel})

def store(pg):
    return pg.evaluate("""()=>{
      var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
      var o=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
      var ku=Object.keys(localStorage).filter(x=>x.indexOf('zdan_unrecog')>=0)[0];
      var u=ku?JSON.parse(localStorage.getItem(ku)||'[]'):[];
      return {orders:o.map(x=>({p:x.partner,amt:Math.round(x.amount*100)/100,qty:x.qty,lines:(x.lines||[]).map(l=>({r:l.r,a:l.a}))})),
              un:u.map(x=>({p:x.partner,raw:x.raw})), ta:document.getElementById('zdanTA').value,
              ov:!!document.getElementById('zbOv')};
    }""")

def body(pg): return pg.inner_text("#zbBody")
def head(pg): return pg.inner_text("#zbHead")
def foot(pg): return pg.inner_text("#zbFoot")

def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 420, "height": 900})
        pg.on("pageerror", lambda e: chk("无JS异常", False, str(e)[:160]))
        pg.goto(f"http://127.0.0.1:{port}/{PAGE}?nock=1", wait_until="load")
        pg.wait_for_timeout(600)
        pg.evaluate(STUB)

        # B1 一次解析一次确认：两伙伴只弹一次表，确认后两单
        chk("B1 批量表打开", open_batch(pg, MULTI))
        chk("B1 只弹一次（无遗留弹层）", pg.evaluate("()=>document.querySelectorAll('#zbOv').length") == 1)
        chk("B1 表头两人", "2 人" in head(pg), head(pg).replace("\n"," "))
        pg.locator(".zb-btn").first.click(); pg.wait_for_timeout(300)
        r = store(pg)
        chk("B1 确认后两单落库", len(r["orders"]) == 2 and not r["ov"], json.dumps(r["orders"], ensure_ascii=False)[:200])
        chk("B1 金额对", abs(sum(o["amt"] for o in r["orders"]) - 140) < 0.01, str(sum(o["amt"] for o in r["orders"])))
        chk("B1 输入框已清空", r["ta"].strip() == "")

        # B2 取消：一条都不写，输入框原文保留
        open_batch(pg, MULTI)
        pg.locator(".zb-btn.ghost").click(); pg.wait_for_timeout(200)
        r = store(pg)
        chk("B2 取消不落单", len(r["orders"]) == 0 and len(r["un"]) == 0)
        chk("B2 取消保留原文", "张伟" in r["ta"])

        # B3 缺金额：进未识别区，不猜价
        open_batch(pg, BAD)
        chk("B3 缺价行标红", "✗" in body(pg) and "特马龙兔" in body(pg))
        pg.locator(".zb-btn").first.click(); pg.wait_for_timeout(300)
        r = store(pg)
        chk("B3 未识别入区", len(r["un"]) == 1 and r["un"][0]["raw"] == "特马龙兔", json.dumps(r["un"], ensure_ascii=False))
        chk("B3 订单不含缺价行", len(r["orders"]) == 1 and abs(r["orders"][0]["amt"] - 80) < 0.01)

        # B4 识别成功行也能改：特号→二中二，金额重算
        open_batch(pg, ONE)
        pg.locator(".zb-edit-btn").first.click(); pg.wait_for_timeout(150)
        pg.select_option("#zbPlay", "二中二")
        pg.fill("#zbTarget", "15,36")
        pg.fill("#zbPrice", "20")
        pg.wait_for_timeout(120)
        chk("B4 面板实时重算", "20" in pg.inner_text("#zbPv"), pg.inner_text("#zbPv"))
        pg.click("#zbApply"); pg.wait_for_timeout(200)
        chk("B4 已改标记", "已改" in body(pg))
        pg.locator(".zb-btn").first.click(); pg.wait_for_timeout(300)
        r = store(pg)
        o = [x for x in r["orders"] if x["lines"] and "二中二" in x["lines"][0]["r"]]
        chk("B4 改后落库为二中二20", bool(o) and abs(o[0]["amt"] - 20) < 0.01, json.dumps(r["orders"], ensure_ascii=False)[:300])

        # B5 补金额：缺价行补完转为正常笔，不进未识别
        open_batch(pg, BAD)
        pg.locator(".zb-row.zb-bad .zb-mini").first.click(); pg.wait_for_timeout(150)
        chk("B5 面板带出原文", pg.input_value("#zbRaw") == "特马龙兔")
        pg.select_option("#zbPlay", "连肖"); pg.fill("#zbTarget", "马龙兔"); pg.fill("#zbPrice", "10")
        pg.wait_for_timeout(120)
        pg.click("#zbApply"); pg.wait_for_timeout(200)
        chk("B5 补完不再标红", "✗" not in body(pg))
        pg.locator(".zb-btn").first.click(); pg.wait_for_timeout(300)
        r = store(pg)
        chk("B5 补金额后不进未识别", len(r["un"]) == 0, json.dumps(r["un"], ensure_ascii=False))
        chk("B5 补金额后两笔落库", len(r["orders"]) == 2)

        # B6 删除这笔：删掉后合计减少
        open_batch(pg, "张伟\n2026年12月24日 20:15\n平龙各80\n15.36.19.12各15\n")
        before = foot(pg)
        pg.locator(".zb-edit-btn").first.click(); pg.wait_for_timeout(150)
        pg.locator(".zb-a2").click(); pg.wait_for_timeout(200)
        after = foot(pg)
        chk("B6 删除后合计变化", "140" in before and "60" in after, before.replace("\n"," ") + " -> " + after.replace("\n"," "))
        pg.locator(".zb-btn").first.click(); pg.wait_for_timeout(300)
        r = store(pg)
        chk("B6 落库只剩一笔", len(r["orders"]) == 1 and len(r["orders"][0]["lines"]) == 1)

        # B7 未识别索引跳转
        open_batch(pg, BAD)
        chk("B7 有未识别索引", pg.locator(".zb-chip.zb-jump").count() == 1)
        pg.locator(".zb-chip.zb-jump").click(); pg.wait_for_timeout(250)
        chk("B7 跳到缺价行并高亮", pg.evaluate("()=>{var e=document.getElementById('zbRowF-0');return !!e && e.className.indexOf('zb-flash')>=0}"))
        pg.locator(".zb-btn.ghost").click(); pg.wait_for_timeout(150)

        # B8 单人导出：表头昵称/时间戳不进订单
        open_batch(pg, ONE)
        chk("B8 认昵称归人", "张伟" in body(pg), body(pg).replace("\n"," ")[:120])
        chk("B8 时间戳不当订单", "2026" not in body(pg))
        pg.locator(".zb-btn.ghost").click(); pg.wait_for_timeout(150)

        br.close()
    httpd.shutdown()
    print()
    print("FAILS:", fails if fails else "无")
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
