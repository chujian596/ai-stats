#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""云端历史失败批次回放对账（只读，不改 parser、不落线上）。

把 diag-work/raw 里的整批原文喂给当前页面的 doSave，弹窗自动应答，
读取落账单数/金额/号码/异常提示，判定：
  covered  当前版已能落账（金额>0 且有号码）—— 历史版本已覆盖候选
  failed   当前版仍被拦/零识别 —— 真缺口或残缺候选
输出 diag-work/replay_result.json 与 回放对账.md。
"""
import json, os, re, sys, time, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIAG = ROOT.parent / "diag-work"
RAW = DIAG / "raw"
CHROME = os.environ.get("CHROME_BIN", "/usr/local/bin/chromium")
PAGE = os.environ.get("APP_PAGE", "app-pro.html")


class Q(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


def load_batches():
    out = []
    for f in sorted(RAW.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for b in d.get("batches", []):
            raw = re.sub(r"\[客户\]\s*", "", str(b.get("rawInput") or ""))
            raw = re.sub(r"\[手机\]", "", raw).strip()
            if not raw:
                continue
            out.append({
                "batchId": b.get("batchId"),
                "date": b.get("day"),
                "ver": b.get("appVersion"),
                "shop": b.get("shop"),
                "raw": raw,
                "failures": [{"line": str(x.get("raw") or ""), "msg": str(x.get("msg") or "")}
                             for x in (b.get("failures") or [])],
            })
    return out


REPLAY_JS = r"""
async (batches) => {
  window.prompt=()=>null; window.confirm=()=>true;
  window.myAlert=m=>{window.__qaAlerts=(window.__qaAlerts||[]).concat(String(m));};
  window.myConfirm=(m,fn)=>{if(fn)fn();};
  window.myChoice=(m,t,opts,cb)=>{if(cb&&opts&&opts.length)cb(0);};
  window.__skipAmbig=true; window.__dupConfirmed=true; window.__ambigAbort=false;
  window._texiaoChoice='perZod'; window._waveChoice=null; window._waveCanonical=null;
  window.PARSE_DEFAULTS={waveAmount:'perNum',teZod:'perZod',pingZod:'perZod',bareNumAmount:'perNum'};
  function reset(){
    try{localStorage.clear();}catch(e){}
    try{localStorage.setItem('ai_preview_enabled','0');}catch(e){}
    shop='A'; orders=[]; hkOrders=[]; window.__qaAlerts=[]; window.__ambigAbort=false;
    var c=document.getElementById('customerName'); if(c)c.value='测试';
  }
  function flat(list){var o=[];(list||[]).forEach(x=>(x.codes||[]).forEach(c=>o.push(c)));return o;}
  // 自动应答：多肖/多项弹窗每项选「每号/每肖」(per)，再点确定；最多连应 6 层
  function autoDlg(){
    for(let k=0;k<6;k++){
      var ov=document.querySelector('.ai-ov'); if(!ov) break;
      var pers=ov.querySelectorAll('button[data-i][data-v="per"]');
      if(pers.length) pers.forEach(b=>b.click());
      var ok=ov.querySelector('#miOk');
      if(ok&&!ok.disabled){ ok.click(); } else break;
    }
  }
  const res=[];
  for(const b of batches){
    reset();
    var ta=document.getElementById('input'); if(ta)ta.value=b.raw;
    var err='';
    try{ doSave(); autoDlg(); }catch(e){ err=e.message||String(e); }
    var macAmt=orders.reduce((s,o)=>s+Number(o.amount||0),0);
    var hkAmt=hkOrders.reduce((s,o)=>s+Number(o.amount||0),0);
    res.push({
      batchId:b.batchId, date:b.date, ver:b.ver, shop:b.shop, raw:b.raw,
      failures:b.failures,
      mac:orders.length, hk:hkOrders.length, macAmt:macAmt, hkAmt:hkAmt,
      macCodes:flat(orders), hkCodes:flat(hkOrders),
      alerts:(window.__qaAlerts||[]).slice(), err:err
    });
  }
  return res;
}
"""


def main():
    batches = load_batches()
    print("待回放批次：", len(batches))
    from playwright.sync_api import sync_playwright

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Q, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    base = "http://127.0.0.1:%d/%s?nock=1&t=%d" % (port, PAGE, int(time.time()))

    covered = failed = 0
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=CHROME, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 420, "height": 900})
        page.set_default_timeout(120000)
        page.goto(base, wait_until="load", timeout=30000)
        results = page.evaluate(REPLAY_JS, batches)
        browser.close()
    httpd.shutdown()

    for r in results:
        amt = r["macAmt"] + r["hkAmt"]
        codes = r["macCodes"] + r["hkCodes"]
        blocked = any(re.search(r"无法识别|没找到|本批未保存|不完整|整批没有|没有识别到产品", a) for a in r["alerts"])
        if amt > 0 and codes:
            r["verdict"] = "covered"
            covered += 1
        else:
            r["verdict"] = "failed"
            failed += 1

    (DIAG / "replay_result.json").write_text(
        json.dumps({"page": PAGE, "total": len(results), "covered": covered, "failed": failed,
                    "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已落账(covered)：%d  仍失败(failed)：%d" % (covered, failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
