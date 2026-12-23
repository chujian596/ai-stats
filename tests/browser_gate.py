#!/usr/bin/env python3
"""浏览器端到端门禁：qa_sim + 全词库 + 混搭结算 + 23项选择对账。
用法：python3 tests/browser_gate.py
依赖：本机 chromium（/usr/local/bin/chromium）与 playwright。
"""
import json
import os
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME_BIN", "/usr/local/bin/chromium")
PAGE_NAME = os.environ.get("APP_PAGE", "app-pro.html")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def start_server():
    httpd = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=ROOT)
    )
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, httpd.server_address[1]


def main():
    from playwright.sync_api import sync_playwright

    httpd, port = start_server()
    base = "http://127.0.0.1:%d/%s?nock=1&t=%d" % (port, PAGE_NAME, int(time.time()))
    checks = {}
    errors = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True, executable_path=CHROME, args=["--no-sandbox"]
            )
            page = browser.new_page(viewport={"width": 420, "height": 900})
            page.set_default_timeout(120000)

            def fresh():
                page.goto(base + "&r=" + str(time.time()), wait_until="load", timeout=30000)
                page.evaluate("try{localStorage.clear()}catch(e){}")

            fresh()
            qa = page.evaluate(
                """async () => {
                const t=await (await fetch('/tests/qa_sim.js?t='+Date.now())).text();
                const R=await eval(t);
                return {version:R.version,pass:R.pass,total:(R.cases||[]).length,fail:R.fail};
            }"""
            )
            checks["qa_sim"] = qa
            if qa["pass"] != qa["total"] or qa["fail"] != 0:
                errors.append("qa_sim: %s/%s fail=%s" % (qa["pass"], qa["total"], qa["fail"]))

            fresh()
            lex = page.evaluate(
                """async () => {
                const t=await (await fetch('/tests/lexicon_full_flow.js?t='+Date.now())).text();
                const R=await eval(t);
                return {version:R.version,pass:R.summary.pass,total:R.summary.total,fail:R.summary.fail};
            }"""
            )
            checks["lexicon"] = lex
            if lex["pass"] != lex["total"] or lex["fail"] != 0:
                errors.append("lexicon: %s/%s fail=%s" % (lex["pass"], lex["total"], lex["fail"]))

            fresh()
            mix = page.evaluate(
                """async () => {
                const t=await (await fetch('/tests/settle_mixed.js?t='+Date.now())).text();
                const raw=await eval(t);
                const R=(typeof raw==='string')?JSON.parse(raw):raw;
                return {version:R.version,pass:R.summary.pass,total:R.summary.total,fail:R.summary.fail};
            }"""
            )
            checks["settle_mixed"] = mix
            if mix["pass"] != mix["total"] or mix["fail"] != 0:
                errors.append("settle_mixed: %s/%s fail=%s" % (mix["pass"], mix["total"], mix["fail"]))

            fresh()
            page.evaluate(
                """() => {
                window.__choiceQA=null;
                fetch('/tests/choice_settle_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__choiceQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__choiceQA !== null", timeout=120000)
            choice = page.evaluate(
                """() => window.__choiceQA ? {
                tested:window.__choiceQA.tested,pass:window.__choiceQA.pass,
                fail:window.__choiceQA.fail,fails:window.__choiceQA.fails,
                err:window.__choiceQA.err||''
            } : null"""
            )
            checks["choice_settle"] = choice
            if not choice or choice.get("err") or choice["pass"] != choice["tested"] or choice["fail"] != 0:
                errors.append("choice_settle: %s" % json.dumps(choice, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__zdanQA=null;
                fetch('/tests/zdan_ui_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{ eval(t).then(R=>{window.__zdanQA=R;}); }catch(e){window.__zdanQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__zdanQA !== null", timeout=120000)
            zd = page.evaluate(
                """() => window.__zdanQA ? {
                pass:window.__zdanQA.pass,fail:window.__zdanQA.fail,
                cases:window.__zdanQA.cases,err:window.__zdanQA.err||''
            } : null"""
            )
            checks["zdan_ui"] = zd
            if not zd or zd.get("err") or zd["fail"] != 0:
                errors.append("zdan_ui: %s" % json.dumps(zd, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__orderAmtQA=null;
                fetch('/tests/order_amount_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__orderAmtQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__orderAmtQA !== null", timeout=120000)
            oa = page.evaluate(
                """() => window.__orderAmtQA ? {
                tested:window.__orderAmtQA.tested,pass:window.__orderAmtQA.pass,
                fail:window.__orderAmtQA.fail,fails:window.__orderAmtQA.fails,
                err:window.__orderAmtQA.err||''
            } : null"""
            )
            checks["order_amount"] = oa
            if not oa or oa.get("err") or oa["pass"] != oa["tested"] or oa["fail"] != 0:
                errors.append("order_amount: %s" % json.dumps(oa, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__archiveQA=null;
                fetch('/tests/archive_audit_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__archiveQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__archiveQA !== null", timeout=60000)
            ar = page.evaluate("() => window.__archiveQA")
            checks["archive_audit"] = {
                "total": len(ar.get("cases", [])),
                "pass": len([c for c in ar.get("cases", []) if c.get("status") == "PASS"]),
                "fail": len(ar.get("fails", [])),
                "err": ar.get("err", ""),
            }
            if ar.get("err") or ar.get("fails"):
                errors.append("archive_audit: %s" % json.dumps(ar, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__attribQA=null;
                fetch('/tests/attribution_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__attribQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__attribQA !== null", timeout=120000)
            at = page.evaluate(
                """() => window.__attribQA ? {
                tested:window.__attribQA.tested,pass:window.__attribQA.pass,
                fail:window.__attribQA.fail,fails:window.__attribQA.fails,
                known:window.__attribQA.knownGaps,err:window.__attribQA.err||''
            } : null"""
            )
            checks["attribution"] = at
            if not at or at.get("err") or at["pass"] != at["tested"] or at["fail"] != 0:
                errors.append("attribution: %s" % json.dumps(at, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__auditRecheckQA=null;
                fetch('/tests/audit_recheck.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__auditRecheckQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__auditRecheckQA !== null", timeout=120000)
            ar2 = page.evaluate(
                """() => window.__auditRecheckQA ? {
                tested:window.__auditRecheckQA.tested,pass:window.__auditRecheckQA.pass,
                fail:window.__auditRecheckQA.fail,fails:window.__auditRecheckQA.fails,
                err:window.__auditRecheckQA.err||''
            } : null"""
            )
            checks["audit_recheck"] = ar2
            if not ar2 or ar2.get("err") or ar2["pass"] != ar2["tested"] or ar2["fail"] != 0:
                errors.append("audit_recheck: %s" % json.dumps(ar2, ensure_ascii=False))

            fresh()
            page.evaluate(
                """() => {
                window.__preventQA=null;
                fetch('/tests/prevent_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__preventQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__preventQA !== null", timeout=120000)
            pv = page.evaluate(
                """() => window.__preventQA ? {
                tested:window.__preventQA.tested,pass:window.__preventQA.pass,
                fail:window.__preventQA.fail,fails:window.__preventQA.fails,
                err:window.__preventQA.err||''
            } : null"""
            )
            checks["prevent"] = pv
            if not pv or pv.get("err") or pv["pass"] != pv["tested"] or pv["fail"] != 0:
                errors.append("prevent: %s" % json.dumps(pv, ensure_ascii=False))

            # 裸号/裸肖口径：纯号无单位拦截、单肖三选、头尾聚合不误拦
            page.evaluate(
                """() => {
                window.__bareNumsQA=null;
                fetch('/tests/bare_nums_qa.js?t='+Date.now()).then(r=>r.text()).then(t=>{
                    try{eval(t)}catch(e){window.__bareNumsQA={err:String(e)}}
                });
                return true;
            }"""
            )
            page.wait_for_function("window.__bareNumsQA !== null", timeout=120000)
            bn = page.evaluate(
                """() => window.__bareNumsQA ? {
                tested:window.__bareNumsQA.tested,pass:window.__bareNumsQA.pass,
                fail:window.__bareNumsQA.fail,fails:window.__bareNumsQA.fails,
                err:window.__bareNumsQA.err||''
            } : null"""
            )
            checks["bare_nums"] = bn
            if not bn or bn.get("err") or bn["pass"] != bn["tested"] or bn["fail"] != 0:
                errors.append("bare_nums: %s" % json.dumps(bn, ensure_ascii=False))

            # 开奖按钮不能卡死：本期已结算 / 服务器给旧期，都必须把按钮解锁
            fresh()
            drawbtn = page.evaluate(
                '''async () => {
                const btn=document.getElementById('drawFetchBtn');
                const wait=ms=>new Promise(r=>setTimeout(r,ms));
                const mk=draw=>({macao:{draw:String(draw),numbers:['08','02','09','15','41','47','33']},hongkong:null});
                window.__mockDraw=323;
                window.fetch=async function(u){
                    if(String(u).indexOf('/api/draw')>=0){
                        return {ok:true,json:async()=>mk(window.__mockDraw)};
                    }
                    return {ok:false,json:async()=>({})};
                };
                localStorage.setItem(sk('lastDrawPeriod'),'323');
                autoFetchDraw();
                for(let i=0;i<40 && _drawFetchBusy;i++) await wait(25);
                const same={busy:_drawFetchBusy,disabled:btn.disabled,text:btn.textContent};
                window.__mockDraw=322;
                autoFetchDraw();
                for(let i=0;i<40 && _drawFetchBusy;i++) await wait(25);
                const older={busy:_drawFetchBusy,disabled:btn.disabled,text:btn.textContent};
                return {same:same,older:older};
            }'''
            )
            checks["draw_button"] = {
                "tested": 2,
                "pass": len([1 for k in ("same", "older") if not drawbtn[k]["busy"] and not drawbtn[k]["disabled"] and drawbtn[k]["text"] == "自动获取开奖"]),
                "fail": len([1 for k in ("same", "older") if drawbtn[k]["busy"] or drawbtn[k]["disabled"] or drawbtn[k]["text"] != "自动获取开奖"]),
                "detail": drawbtn,
            }
            if checks["draw_button"]["fail"]:
                errors.append("draw_button: %s" % json.dumps(drawbtn, ensure_ascii=False))

            browser.close()
    finally:
        httpd.shutdown()

    print(json.dumps(checks, ensure_ascii=False, indent=2))
    if errors:
        print("\n浏览器门禁失败：")
        for e in errors:
            print(" - " + e)
        return 1
    a = checks["archive_audit"]
    total = (
        checks["qa_sim"]["total"] + checks["lexicon"]["total"] +
        checks["settle_mixed"]["total"] + checks["choice_settle"]["tested"] +
        checks["order_amount"]["tested"] +
        a["total"] + checks["attribution"]["tested"] +
        checks["audit_recheck"]["tested"] +
        checks["prevent"]["tested"] +
        checks["bare_nums"]["tested"] +
        checks["draw_button"]["tested"]
    )
    print("\n浏览器门禁通过：QA %d/%d、词库 %d/%d、混搭 %d/%d、选择对账 %d/%d、录入金额 %d/%d、归属/号码表 %d/%d、存量复核器 %d/%d、预防校验 %d/%d、裸号口径 %d/%d、归档/日志/诊断 %d/%d、开奖按钮 %d/%d，共 %d/%d" % (
        checks["qa_sim"]["pass"], checks["qa_sim"]["total"],
        checks["lexicon"]["pass"], checks["lexicon"]["total"],
        checks["settle_mixed"]["pass"], checks["settle_mixed"]["total"],
        checks["choice_settle"]["pass"], checks["choice_settle"]["tested"],
        checks["order_amount"]["pass"], checks["order_amount"]["tested"],
        checks["attribution"]["pass"], checks["attribution"]["tested"],
        checks["audit_recheck"]["pass"], checks["audit_recheck"]["tested"],
        checks["prevent"]["pass"], checks["prevent"]["tested"],
        checks["bare_nums"]["pass"], checks["bare_nums"]["tested"],
        a["pass"], a["total"],
        checks["draw_button"]["pass"], checks["draw_button"]["tested"],
        total, total
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
