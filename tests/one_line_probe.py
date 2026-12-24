#!/usr/bin/env python3
"""单条/单块隔离探针：环境变量 LINE=多行文本, PROBE_PAGE=页面。对比落账与未识别。"""
import json, os, sys, time, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME_BIN", "/usr/local/bin/chromium")
LINE = os.environ.get("LINE", "").replace("\\n", "\n")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    base = "http://127.0.0.1:%d/%s?nock=1&t=%d" % (port, os.environ.get('PROBE_PAGE', 'app-pro.html'), int(time.time()))
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 420, "height": 900})
        pg.goto(base, wait_until="load", timeout=30000)
        pg.evaluate("try{localStorage.clear()}catch(e){}")
        pg.evaluate("""()=>{
          window.showPreviewDlg=(d,on)=>{ try{on&&on()}catch(e){} };
          window.myAlert=()=>{};
          window.myConfirm=(m,cb)=>{ try{cb&&cb(true)}catch(e){} };
          window.myChoice=(t,m,opts,cb)=>{ try{cb&&cb(0)}catch(e){} };
          window.showParseFailDialog=()=>{};
          window.showFixDialog=()=>{};
          window.showMultiDlg=()=>{};
          window.showAmbigAmountDlg=()=>{ window._waveChoice='perNum'; window._texiaoChoice='perZod'; };
        }""")
        res = pg.evaluate("""async (line)=>{
        try {
          zdanCtx.on=true; zdanCtx.partner='x';
          doSave(line);
          zdanCtx.on=false; zdanCtx.partner='';
          const orders=zdanLoadOrders();
          const un=zdanLoadUnrecog();
          return {orders:orders.map(o=>({amt:Math.round((Number(o.amount)||0)*100)/100, raw:(o.raw||'').slice(0,60), hk:(o.hk||''), codes:(o.codes||[]).join(' ')})),
                  un:un.map(x=>({raw:(x.raw||'').slice(0,60), msg:x.msg}))};
        } catch(e){ return {err:String(e), stack:(e&&e.stack)||''}; }
        }""", LINE)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    httpd.shutdown()


if __name__ == "__main__":
    main()
