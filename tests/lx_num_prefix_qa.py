#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""连肖专项门禁：阿拉伯数字连数前缀 + 含马赔率档（专业版/客户版各跑一遍）
用法：python3 tests/lx_num_prefix_qa.py
逐项断言：3连肖虎蛇马 100 只能出 1 注 100 元（不能带出假号码 03 把金额摊成 50）；
含马赔率 二3.5 / 三8 / 四27，不含马 二4 / 三10 / 四30。
"""
import threading
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import sync_playwright

ROOT = "/home/user/Doubao/chats/36344898080638210/ai-stats"
CHROME = "/usr/local/bin/chromium"

PARSE_CASES = [
    ("3连肖虎蛇马 100", ["连肖虎蛇马"], 100),
    ("4连肖虎蛇马狗100", ["连肖虎蛇马狗"], 100),
    ("2连肖龙虎50", ["连肖龙虎"], 50),
    ("连肖虎蛇马100", ["连肖虎蛇马"], 100),
    ("虎蛇马三连肖100", ["连肖虎蛇马"], 100),
    ("平连龙虎100", ["连肖龙虎"], 100),
]
ODDS_CASES = [
    ("虎蛇马", 8), ("龙虎兔", 10), ("龙马", 3.5), ("龙虎", 4),
    ("虎蛇马狗", 27), ("龙虎兔羊", 30),
]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def main():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    fails, total = [], 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
            for page_name in ["app-pro.html", "app.html"]:
                page = browser.new_page(viewport={"width": 420, "height": 900})
                page.goto("http://127.0.0.1:%d/%s?nock=1" % (port, page_name), wait_until="load")
                page.evaluate(
                    """() => { try{localStorage.clear()}catch(e){}
                    try{localStorage.setItem('ai_preview_enabled','0')}catch(e){}
                    window.__previewConfirmed=true; window.__qaAlerts=[];
                    window.myAlert=m=>window.__qaAlerts.push(String(m));
                    window.myConfirm=(m,fn)=>{if(fn)fn();};
                    window.myChoice=(m,t,opts,cb)=>{if(cb&&opts&&opts.length)cb(0);};
                    window.__skipAmbig=true; window.__dupConfirmed=true; window.__ambigAbort=false;
                    window._texiaoChoice='perZod'; window._waveChoice=null;
                    window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:'perNum'}; }"""
                )
                ver = page.evaluate("() => (typeof APP_VER!=='undefined'?APP_VER:'?')")
                for text, codes, price in PARSE_CASES:
                    total += 1
                    got = page.evaluate(
                        """(t) => { try{ const r=parseLine(t); return {codes:r.codes, price:r.price}; }catch(e){ return {err:e.message}; } }""",
                        text,
                    )
                    if got.get("codes") != codes or abs(float(got.get("price") or 0) - price) > 0.01:
                        fails.append("%s 解析 %s → %s" % (ver, text, got))
                for zs, exp in ODDS_CASES:
                    total += 1
                    got = page.evaluate("(z) => lxOddsOf(z)", zs)
                    if abs(float(got) - exp) > 0.001:
                        fails.append("%s 赔率 连肖%s → %s（应 %s）" % (ver, zs, got, exp))
                # 命中派彩：连肖虎蛇马 100 命中应赔 100×8=800，四连 100×27=2700（不能是 50×9.5）
                for zs, amt, exp in [("虎蛇马", 100, 800), ("虎蛇马狗", 100, 2700)]:
                    total += 1
                    got = page.evaluate(
                        """(args) => {
                          const need={}; (args.zs).split('').forEach(z=>need[z]=null);
                          for(let n=1;n<=49;n++){ const v=NUM2ZODIAC[n]; const arr=Array.isArray(v)?v:[v];
                            arr.forEach(z=>{ if(z in need && need[z]===null) need[z]=n; }); }
                          const nums=Object.values(need).filter(x=>x!=null);
                          const draw={regularNums:nums.slice(0,6), specialNum:nums[6]||null};
                          return codeWinMult('连肖'+args.zs, draw);
                        }""",
                        {"zs": zs},
                    )
                    if abs(float(got or 0) * amt - exp) > 0.01:
                        fails.append("%s 派彩 连肖%s ×%s 倍=%s（应 %s 元）" % (ver, zs, got, float(got or 0) * amt, exp))
                # 整单落账：两行连肖各 100，合计必须 200，且 codeAmts 各 100（不能被假号码摊成 50）
                total += 1
                page.evaluate(
                    """() => { document.getElementById('input').value='3连肖虎蛇马 100\\n4连肖虎蛇马狗100'; }"""
                )
                save = page.evaluate(
                    """() => { try{ doSave(); }catch(e){ return {err:e.message}; }
                    const o=orders[orders.length-1]||{};
                    return {amount:o.amount, codeAmts:o.codeAmts, codes:o.codes}; }"""
                )
                if (
                    abs(float(save.get("amount") or 0) - 200) > 0.01
                    or abs(float((save.get("codeAmts") or {}).get("连肖虎蛇马", 0)) - 100) > 0.01
                ):
                    fails.append("%s 整单金额 %s" % (ver, save))
                page.close()
            browser.close()
    finally:
        httpd.shutdown()
    print("连肖专项门禁：%d 项，失败 %d" % (total, len(fails)))
    for f in fails:
        print("  ✘", f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()