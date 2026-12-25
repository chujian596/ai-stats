#!/usr/bin/env python3
"""打包前总单矩阵金额/玩法勾稽探针。
逐笔喂总单，对照手算期望：注数(qty)、本金(amount)、行数、行额、未识别归位。
用法：python3 tests/zdan_matrix_qa.py （依赖 chromium / playwright）。
说明：组合注(二中二)存组合码 1 组，qty=1；perZod 每行 codes 展开为该肖全部号码，qty=号码数。
"""
import threading, os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = os.environ.get("CHROME_BIN", "/usr/local/bin/chromium")


class Q(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


# name, tzod, text, expect_qty, expect_amt, expect_lines, expect_line_amts, expect_un
CASES = [
    ("E1 特肖多肖perNum 鼠马龙猴鸡猪各10", "perNum", "特鼠马龙猴鸡猪各10", 25, 250, 1, [250], 0),
    ("E2 特肖多肖perNum 虎猴猪各5", "perNum", "特虎猴猪各5", 12, 60, 1, [60], 0),
    ("E3 两段金额 牛鼠各5 猴鸡各10", "perNum", "特牛鼠各5 猴鸡各10", 16, 120, 2, [40, 80], 0),
    ("E4 倒装 虎狗数各5", "perNum", "虎狗数各5", 8, 40, 1, [40], 0),
    ("E5 倒装 龙数5", "perNum", "龙数5", 4, 20, 1, [20], 0),
    ("E6 裸号串 15.36.19.12各15", "perNum", "15.36.19.12各15", 4, 60, 1, [60], 0),
    ("E7 组合二中二 31.43二中二40", "perNum", "31.43二中二40", 1, 40, 1, [40], 0),
    ("E8 组合二中二 19.46二中二30", "perNum", "19.46二中二30", 1, 30, 1, [30], 0),
    ("E9 平特兔100", "perNum", "平特兔100", 1, 100, 1, [100], 0),
    ("E10 perZod 虎猴猪各5(展开号码)", "perZod", "特虎猴猪各5", 12, 15, 3, [5, 5, 5], 0),
    ("E11 unrecog 虎猴猪各5", "unrecog", "特虎猴猪各5", 0, 0, 0, [], 1),
    ("E12 多色 蓝绿波单数各5(各号各X)", "perNum", "蓝绿波 单数 各5", 17, 85, 2, [40, 45], 0),
]

JS = r"""async (cfg)=>{try{
  try{localStorage.clear();}catch(e){}
  window.myAlert=()=>{};window.myConfirm=(m,cb)=>{try{cb&&cb(true)}catch(e){}};
  window.myChoice=(x,m,o,cb)=>{try{cb&&cb(0)}catch(e){}};
  window.showPreviewDlg=(d,on)=>{try{on&&on()}catch(e){}};
  window.showParseFailDialog=()=>{};window.showFixDialog=()=>{};window.showMultiDlg=()=>{};window.showAmbigAmountDlg=()=>{};
  window.__skipAmbig=true;window.__dupConfirmed=true;
  zdanSaveTzod(cfg.tzod);
  document.getElementById('zdanTA').value=cfg.text; zdSaveOrder();
  // F-349/F-350 起：△！待确认的行不选完，zbCommit 会拦着不落账；探针先把每行选默认第一项
  (function(){ var guard=0;
    while(guard++<80){
      var warns=document.querySelectorAll('.zb-warn');
      if(!warns.length) break;
      var row=warns[0].closest('[id^="zbRow-"]');
      var opt=row?row.querySelector('.zb-opt'):null;
      if(!opt) break;
      opt.click();
    }
  })();
  // F-332 起总单批量改为「一次解析一次落账」：解析完先弹对照表，点确认才落库
  (function(){ var ov=document.getElementById('zbOv'); if(ov){ var btn=ov.querySelector('.zb-btn'); if(btn) btn.click(); } })();
  var o=zdanLoadOrders()[0];
  var un=zdanLoadUnrecog().length;
  return {qty:o?o.qty:0, amt:o?Math.round(o.amount*100)/100:0,
    lines:o?o.lines.length:0, amts:o?o.lines.map(l=>Math.round(l.a*100)/100):[], un:un};
}catch(e){return{err:String(e)}} }"""


def main():
    from playwright.sync_api import sync_playwright
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Q, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    fails = []
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 420, "height": 900})
        pg.goto(f"http://127.0.0.1:{port}/{os.environ.get('MATRIX_PAGE','app-pro.html')}?nock=1", wait_until="load")
        pg.wait_for_timeout(300)
        for name, tzod, text, eq, ea, el, eam, eu in CASES:
            r = pg.evaluate(JS, {"tzod": tzod, "text": text})
            if r.get("err"):
                print("ERR", name, r["err"]); fails.append(name); continue
            ok = (r["qty"] == eq and abs(r["amt"] - ea) < 0.01 and r["lines"] == el
                  and r["amts"] == eam and r["un"] == eu)
            if not ok: fails.append(name)
            print(("PASS" if ok else "FAIL"), name,
                  f"期望 q{eq}/a{ea}/l{el}/am{eam}/un{eu} 实际 q{r['qty']}/a{r['amt']}/l{r['lines']}/am{r['amts']}/un{r['un']}")
        br.close()
    httpd.shutdown()
    print("\nFAILS:", fails if fails else "无")
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
