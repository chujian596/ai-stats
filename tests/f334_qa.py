#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F-334 真实群消息三类误判门禁：混段各价断行 / 顿号串价行不污染号码 / 号串中间空格 / 续行承价。
用法：PAGE=app-pro.html python3 tests/f334_qa.py
断言全部走真实落账（zdanCtx.on + doSave + localStorage），不直调解析函数造数。"""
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

fails = []
def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra if not cond else "")
    if not cond: fails.append(name)

def save(pg, text, partner):
    return pg.evaluate("""(a)=>{
      zdanCtx.on=true; zdanCtx.partner=a.p; doSave(a.s); zdanCtx.on=false; zdanCtx.partner='';
      var k=Object.keys(localStorage).filter(x=>x.indexOf('zdan_orders')>=0)[0];
      var list=k?JSON.parse(localStorage.getItem(k)||'[]'):[];
      var o=list.filter(function(x){return x.partner===a.p;});
      var last=o[o.length-1]||null;
      var u=Object.keys(localStorage).filter(x=>x.indexOf('zdan_unrecog')>=0)[0];
      var ul=u?JSON.parse(localStorage.getItem(u)||'[]'):[];
      return {amt: last? Math.round(last.amount*100)/100 : null,
              qty: last? last.qty : null,
              lines: last? (last.lines||[]).map(function(l){return {r:l.r, a:Math.round((l.a||0)*100)/100, codes:(l.codes||[]).map(String)};}) : [],
              un: ul.length};
    }""", {"s": text, "p": partner})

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

        # C1 混段各价：蛇各号10，鸡各号5，27各20 → 40+20+20=80，三段各按自己的价
        r = save(pg, "蛇各号10，鸡各号5，27各20", "F1")
        chk("C1 混段各价分成三段，各自单价", r["amt"] == 80 and len(r["lines"]) == 3, str(r))
        chk("C1b 鸡各号5 只 4 号 20 元（不按 20 元摊 9 号）",
            any(l["a"] == 20 and len(l["codes"]) == 4 for l in r["lines"]), str(r["lines"]))

        # C2 真实单第7条：蛇各号10，鸡各号5，27各20，15.26.14.24各10，03.10.02.34各5 → 140（旧版 280）
        r = save(pg, "蛇各号10，鸡各号5，27各20，15.26.14.24各10，03.10.02.34各5", "F2")
        chk("C2 真实单多算140已修（140 元 5 笔）", r["amt"] == 140 and len(r["lines"]) == 5, str(r))

        # C3 顿号串价在下一行：01、04、05、07 / 各20，18各10 → 4×20+18×10=90，号码不被 20 污染
        r = save(pg, "01、04、05、07\n各20，18各10", "F3")
        codes4 = next((l["codes"] for l in r["lines"] if len(l["codes"]) == 4), [])
        chk("C3 顿号串+下行价：90 元 2 笔", r["amt"] == 90 and len(r["lines"]) == 2, str(r))
        chk("C3b 号码表只 01/04/05/07，混不进假的 20",
            sorted(codes4) == ["01", "04", "05", "07"], str(codes4))

        # C4 号串中间空格：…44.4 5各10 → 44、45 两号，10 号 100 元（旧版 44/04/05 十一号 110 元）
        r = save(pg, "01.02.05.09.13.23.38.39.44.4 5各10", "F4")
        cs = r["lines"][0]["codes"] if r["lines"] else []
        chk("C4 号串空格合并：100 元 10 号", r["amt"] == 100 and len(cs) == 10, str(r))
        chk("C4b 含 45、不含 04", "45" in cs and "04" not in cs, str(cs))

        # C5 续行承价：两行号串，价在第二行 /10 → 合计 24 号 240 元，不再进未识别
        r = save(pg, "01 02 03 07 11 13 14 15 19 20 21 24\n26 27 28 31 32 33 34 38 39 42 43 45/10", "F5")
        chk("C5 续行承价：240 元 24 号 0 未识别",
            r["amt"] == 240 and r["qty"] == 24 and r["un"] == 0, str(r))

        # C6 粘连长数字（…48 4920）不猜价，留未识别让人工补
        r = save(pg, "10 12 13 14 15 16 17 18 19 30 31 32 33 34 35 36 40 41 42 43 44 45 46 47 48 4920", "F6")
        chk("C6 粘连长数字不承前、不落账", r["amt"] is None and r["un"] == 1, str(r))

        # C7 用户 21:04 分段口径：49/20 是价不是号；一笔两段(100+520)、二笔两段(240+1050)
        r = save(pg, ("蛇马羊虎/30\n马虎狗蛇猪鼠鸡/50\n"
                      "01.02.05.09.13.23.38.39.44.4 5/10\n"
                      "10 12 13 14 15 16 17 18 19 30 31 32 33 34 35 36 40 41 42 43 44 45 46 47 48 49/20\n"
                      "01 02 03 07 11 13 14 15 19 20 21 24 26 27 28 31 32 33 34 38 39 42 43 45/10\n"
                      "01 02 03 04 07 09 11 13 14 15 19 20 21 24 25 26 27 28 30 31 32 33 34 38 39 40 42 43 45 49/35"), "F7")
        amts = sorted([l["a"] for l in r["lines"]])
        # F-347 起斜杠价没写「各肖」= 按号：4肖17号 + 7肖29号 + 号串4段
        chk("C7 49/20 认作价 + 生肖/价按每号：3870 元 6 段（17号+29号+4段）", len(r["lines"]) == 6 and r["amt"] == 3870, str(r)[:200])
        chk("C7b 四段号串金额 100/520/240/1050 都在", all(x in amts for x in (100, 520, 240, 1050)), str(amts))
        chk("C7c 一笔二段 26 号、二笔一段 24 号", any(l["a"] == 520 and len(l["codes"]) == 26 for l in r["lines"])
            and any(l["a"] == 240 and len(l["codes"]) == 24 for l in r["lines"]), str(r["lines"])[:200])

        # F-347：生肖串 + 「/价」没写「各肖」= 按号价（客户自己拍板：不注明就在列表点「修改」选）不注明一律按各号：
        #   蛇马羊虎/30 → 17 号 × 30 = 510（不是 4 肖各 30 = 120）
        r = save(pg, "蛇马羊虎/30", "F8")
        chk("C8 生肖/价按每号：510 元 1 笔 17 号", r["amt"] == 510 and len(r["lines"]) == 1 and r["qty"] == 17, str(r))
        r = save(pg, "马虎狗蛇猪鼠鸡/50", "F8b")
        chk("C8b 七肖/50 按每号 = 1450 元 29 号", r["amt"] == 1450 and len(r["lines"]) == 1 and r["qty"] == 29, str(r))
        # C8c 写明了「各数/各号」仍按每号算，不被每肖覆盖
        r = save(pg, "特虎各数30", "F8c")
        chk("C8c 特虎各数30 仍按每号 120 元", r["amt"] == 120 and len(r["lines"]) == 1, str(r))
        # C8d 显式「各肖」写法同样按每肖
        r = save(pg, "蛇马羊虎各肖30", "F8d")
        chk("C8d 显式各肖 120 元 4 笔", r["amt"] == 120 and len(r["lines"]) == 4, str(r))

        br.close()
    httpd.shutdown()
    print("\n%d/%d 通过" % (13 + 3 - len(fails), 16))
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
