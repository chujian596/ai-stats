#!/usr/bin/env python3
"""主线C 语料基线探针：喂固化真实样例进总单，统计落账块数/本金/未识别清单。
用法：python3 tests/probe_chat_baseline.py [样本文件名]
依赖：本机 chromium + playwright。
"""
import json, os, sys, time, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME_BIN", "/usr/local/bin/chromium")
SAMPLE = sys.argv[1] if len(sys.argv) > 1 else "chat-riri-double-big.txt"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=ROOT))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    port = httpd.server_address[1]
    base = "http://127.0.0.1:%d/%s?nock=1&t=%d" % (port, os.environ.get('PROBE_PAGE','app-pro.html'), int(time.time()))
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 420, "height": 900})
        pg.goto(base, wait_until="load", timeout=30000)
        pg.evaluate("try{localStorage.clear()}catch(e){}")
        # 打桩全部异步确认闸门（经验：漏打会落 0 误判链路损坏）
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
        res = pg.evaluate("""async (sn)=>{
        try {
          const txt=await (await fetch('/tests/samples/'+sn+'?t='+Date.now())).text();
          const blocks=splitChatBlocks(txt);
          const per=[];
          blocks.forEach(b=>{
            const o0=zdanLoadOrders().length, u0=zdanLoadUnrecog().length;
            zdanCtx.on=true; zdanCtx.partner=(b.name||'未分组');
            doSave(b.body.join('\\n'));
            zdanCtx.on=false; zdanCtx.partner='';
            const o1=zdanLoadOrders().length, u1=zdanLoadUnrecog().length;
            per.push({name:b.name, body:b.body.join(' | ').slice(0,120),
                      orders:o1-o0, un:u1-u0, blocked:(o1-o0===0&&u1-u0===0)});
          });
          const orders=zdanLoadOrders();
          const un=zdanLoadUnrecog();
          return {
            blocks:blocks.length,
            orders:orders.length,
            bet:Math.round(orders.reduce((s,o)=>s+(Number(o.amount)||0),0)*100)/100,
            unrecog:un.length,
            od:orders.map(o=>({amt:Math.round((Number(o.amount)||0)*100)/100, raw:(o.raw||'').slice(0,50), hk:(o.hk||''), codes:(o.codes||[]).join(' ')})),
            per:per,
            blocked:per.filter(x=>x.blocked).map(x=>({name:x.name,body:x.body})),
            un:un.map(x=>({partner:x.partner,raw:x.raw,msg:x.msg}))
          };
        } catch(e){ return {err:String(e), stack:(e&&e.stack)||''}; }
        }""", SAMPLE)
        print(json.dumps(res, ensure_ascii=False, indent=2))
    httpd.shutdown()


if __name__ == "__main__":
    main()
