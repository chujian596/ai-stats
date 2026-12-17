# 赔率可调区 · 基线采集（浏览器执行，playwright 注入）
# 目的：改动前在定稿默认倍数下，采集各账单出口金额留底；改造后同一套复跑，默认值下金额必须分毫不差。
# 出口：弹窗合计赔付 / 收口 winDetailTotal / flyBook / selfFlyBook / emExtraBook / 风险面板 / 侧栏客户赔付。
# 用法：APP_PAGE=app-pro.html|app.html  python3 tests/odds_baseline_collect.py
import json, os, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT = "/home/user/Doubao/chats/36344898080638210/ai-stats"
httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
page = os.environ.get("APP_PAGE", "app-pro.html")

# DRAW_A：平 01马 05虎 02蛇 09狗 03龙 04兔，特 13马；命中尾 1,2,3,4,5,9
DRAW_A = "321 01 05 02 09 03 04 13"
# DRAW_B：平 10鼠 20猪 11猴 21狗 12羊 22鸡，特 26蛇；含尾0号(10/20)，命中尾 0,1,2,6
DRAW_B = "322 10 20 11 21 12 22 26"

# 可复算锚点订单（金额固定，人工可验算倍数）
ORDERS_A = "\n".join([
    "特号13 100",
    "平特龙 100",
    "平特兔 100",
    "平特马 100",
    "平尾3 100",
    "平尾0 100",
    "连肖龙马 100",
    "连肖龙虎兔 100",
    "连肖马虎蛇 100",
    "连肖马虎蛇狗 100",
    "连肖龙虎兔马蛇 100",
    "二中二:01,05 50",
    "三中三:01,05,02 30",
    "三中二:01,05,24 50",
])
# DRAW_B 专用：平尾0尾命中、平特鼠/猪、连肖鼠猪等
ORDERS_B = "\n".join([
    "平尾0 100",
    "平尾6 100",
    "平特鼠 100",
    "平特猪 100",
    "平特马 100",
    "连肖鼠猪 100",
    "连肖鼠猪猴 100",
])

# 飞单注入（已飞登记）：覆盖 flyBook 各 back 出口倍数
FLY_INJECT = {
    "13": 40,            # 特号已飞
    "平特龙": 30,        # 平特普通肖已飞
    "平特马": 20,        # 平特马已飞
    "平尾3": 25,         # 平尾 1-9 已飞
    "平尾0": 15,         # 平尾 0 尾已飞（A 未命中）
    "连肖龙马": 20,      # 连肖已飞
}

def read_exports(pg):
    return pg.evaluate("""() => {
      const draw = (typeof lastDraw!=='undefined') ? lastDraw : null;
      const fb = (typeof flyBook==='function') ? flyBook(draw) : null;
      const em = (typeof emExtraBook==='function') ? emExtraBook(draw) : null;
      const sf = (typeof selfFlyBook==='function') ? selfFlyBook(draw) : null;
      let detail = 0;
      try{ activeOrders().forEach(o=>{ detail += calcOrderWinDetail(o,draw).total; }); }catch(e){}
      let riskText='', sideText='';
      try{ renderRisk(); riskText=(document.getElementById('riskBody')||{}).innerText||''; }catch(e){ riskText='ERR:'+e.message; }
      try{ if(typeof renderSideCustPay==='function') renderSideCustPay(); sideText=(document.getElementById('sideCustPay')||{}).innerText||''; }catch(e){ sideText='ERR:'+e.message; }
      return { flyBook: fb, emExtraBook: em, selfFlyBook: sf, winDetailTotal: detail, riskText, sideText };
    }""")

def settle(pg, orders, draw):
    pg.evaluate("try{localStorage.clear()}catch(e){}")
    pg.evaluate("orders=[]; hkOrders=[]; shop='A'; payMult=47; payMultSingle=2;")
    pg.evaluate("document.querySelectorAll('.ai-ov').forEach(x=>x.remove());")
    pg.evaluate("window.myAlert=(m)=>{window.__qaAlerts=window.__qaAlerts||[];window.__qaAlerts.push(String(m));}")
    pg.evaluate("window.myConfirm=(m,fn)=>{if(fn)fn();};window.prompt=()=>null;")
    pg.evaluate("window.__previewConfirmed=true;")
    pg.evaluate(f"document.getElementById('input').value = {json.dumps(orders)};")
    err = pg.evaluate("try{doSave();''}catch(e){e.message}")
    pg.wait_for_timeout(200)
    recog = pg.evaluate("() => orders.map(o=>({codes:o.codes, amount:o.amount}))")
    # 注入飞单记录
    pg.evaluate("(f)=>{ flownReal = Object.assign({}, f); flownPerPos = Object.assign({}, f); }", FLY_INJECT)
    pg.evaluate(f"document.getElementById('input').value = {json.dumps(draw)};")
    serr = pg.evaluate("try{autoPayout();''}catch(e){e.message}")
    pg.wait_for_timeout(200)
    lastDraw = pg.evaluate("() => (typeof lastDraw!=='undefined'&&lastDraw)?{specialNum:lastDraw.specialNum, regularNums:lastDraw.regularNums}:null")
    ov = pg.evaluate("() => {const e=document.querySelector('.ai-ov');return e?e.innerText:null;}")
    exports = read_exports(pg)
    return {"recog": recog, "lastDraw": lastDraw, "saveErr": err, "settleErr": serr, "popup": ov, "exports": exports}

baseline = {"page": page, "draws": {}, "flyInject": FLY_INJECT}

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 420, "height": 900})
    pg.goto(f"http://127.0.0.1:{port}/{page}?nock=1", wait_until="load")

    baseline["draws"]["A"] = settle(pg, ORDERS_A, DRAW_A)
    baseline["draws"]["B"] = settle(pg, ORDERS_B, DRAW_B)

    b.close()

ver = "client" if page == "app.html" else "pro"
out = os.path.join(ROOT, "tests", f"odds_baseline-{ver}.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(baseline, f, ensure_ascii=False, indent=2)

# 摘要打印
for tag, d in baseline["draws"].items():
    e = d["exports"]
    print(f"=== DRAW_{tag} ===")
    print(f"  lastDraw={json.dumps(d['lastDraw'], ensure_ascii=False)}")
    print(f"  识别注数: {len(d['recog'])}  saveErr={d['saveErr']}  settleErr={d['settleErr']}")
    print(f"  winDetailTotal={e['winDetailTotal']}")
    print(f"  flyBook={json.dumps(e['flyBook'], ensure_ascii=False)}")
    print(f"  selfFly={json.dumps(e['selfFlyBook'], ensure_ascii=False)}")
    print(f"  emExtra={json.dumps(e['emExtraBook'], ensure_ascii=False)}")
print("基线已落:", out)
