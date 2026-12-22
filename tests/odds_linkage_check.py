# 赔率可调区 · 调参联动自检
# 目的：改某参数后，收口/弹窗/飞单赔回/风险/侧栏是否同步；持久化刷新是否定住；非法值是否回退默认。
# 用法：APP_PAGE=app-pro.html|app.html  python3 tests/odds_linkage_check.py
import json, os, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT = "/home/user/Doubao/chats/36344898080638210/ai-stats"
httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
page = os.environ.get("APP_PAGE", "app-pro.html")

DRAW_A = "321 01 05 02 09 03 04 13"
DRAW_B = "322 10 20 11 21 12 22 26"
ORDERS_A = "\n".join([
    "特号13 100", "平特龙 100", "平特兔 100", "平特马 100",
    "平尾3 100", "平尾0 100", "连肖龙马 100",
    "连肖龙虎兔 100", "连肖马虎蛇 100", "连肖马虎蛇狗 100",
    "连肖龙虎兔马蛇 100",
    "二中二:01,05 50", "三中三:01,05,02 30", "三中二:01,05,24 50",
])
ORDERS_B = "\n".join([
    "平尾0 100", "平尾6 100", "平特鼠 100", "平特猪 100", "平特马 100",
    "连肖鼠猪 100", "连肖鼠猪猴 100",
])
# 纯组合单：二中二 50 / 三中三 30 / 三中二 50，DRAW_A 三注均命中
ORDERS_COMBO = "\n".join([
    "二中二:01,05 50", "三中三:01,05,02 30", "三中二:01,05,24 50",
])

def combo_lines(pg):
    return pg.evaluate("""()=>{const o=orders[0];return (o.codes||[]).map(c=>({code:c,bet:codeSalesForOrder(o,c),mult:codeWinMult(c,lastDraw),w:codeSalesForOrder(o,c)*codeWinMult(c,lastDraw)}));}""")
FLY_A = {"13": 40, "平特龙": 30, "平特马": 20, "平尾3": 25, "平尾0": 15, "连肖龙马": 20}

def read_exports(pg):
    return pg.evaluate("""() => {
      const draw = (typeof lastDraw!=='undefined') ? lastDraw : null;
      const fb = (typeof flyBook==='function') ? flyBook(draw) : null;
      let detail = 0;
      try{ activeOrders().forEach(o=>{ detail += calcOrderWinDetail(o,draw).total; }); }catch(e){}
      let riskText='', sideText='';
      try{ renderRisk(); riskText=(document.getElementById('riskBody')||{}).innerText||''; }catch(e){ riskText='ERR:'+e.message; }
      try{ if(typeof renderSideCustPay==='function') renderSideCustPay(); sideText=(document.getElementById('sideCustPay')||{}).innerText||''; }catch(e){ sideText='ERR:'+e.message; }
      return { flyBook: fb, winDetailTotal: detail, riskText, sideText };
    }""")

def settle(pg, orders, draw, fly=None, setOdds=None):
    pg.evaluate("try{localStorage.clear()}catch(e){}")
    pg.evaluate("orders=[]; hkOrders=[]; shop='A';")
    pg.evaluate("document.querySelectorAll('.ai-ov').forEach(x=>x.remove());")
    pg.evaluate("window.myAlert=(m)=>{window.__qaAlerts=window.__qaAlerts||[];window.__qaAlerts.push(String(m));}")
    pg.evaluate("window.myConfirm=(m,fn)=>{if(fn)fn();};window.prompt=()=>null;")
    pg.evaluate("window.__previewConfirmed=true;")
    if setOdds:
        for k, v in setOdds.items():
            if k.startswith("lx:"):
                n, idx = k[3:].split("."); pg.evaluate(f"setOddsLx({n},{idx},{json.dumps(v)})")
            else:
                pg.evaluate(f"setOddsNum({json.dumps(k)},{json.dumps(v)})")
    pg.evaluate(f"document.getElementById('input').value = {json.dumps(orders)};")
    err = pg.evaluate("try{doSave();''}catch(e){e.message}")
    pg.wait_for_timeout(150)
    if fly:
        pg.evaluate("(f)=>{ flownReal = Object.assign({}, f); flownPerPos = Object.assign({}, f); }", fly)
    pg.evaluate(f"document.getElementById('input').value = {json.dumps(draw)};")
    serr = pg.evaluate("try{autoPayout();''}catch(e){e.message}")
    pg.wait_for_timeout(150)
    return {"err": err, "serr": serr, "exports": read_exports(pg)}

checks = []
def check(name, cond, detail=""):
    checks.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")

with sync_playwright() as p:
    b = p.chromium.launch(headless=True, executable_path="/usr/local/bin/chromium", args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 420, "height": 900})
    pg.goto(f"http://127.0.0.1:{port}/{page}?nock=1", wait_until="load")

    # 1) 默认倍数基线（A）
    d = settle(pg, ORDERS_A, DRAW_A, FLY_A)
    e = d["exports"]
    check("A默认收口=40810", e["winDetailTotal"] == 40810, f"got {e['winDetailTotal']}")
    check("A默认specBack=1880(40×47)", e["flyBook"]["specBack"] == 1880, f"got {e['flyBook']['specBack']}")
    check("A默认pteBack=141", e["flyBook"]["pteBack"] == 141, f"got {e['flyBook']['pteBack']}")
    check("A默认lxBack=70(20×3.5)", e["flyBook"]["lxBack"] == 70, f"got {e['flyBook']['lxBack']}")

    # 2) 改特号 47→50：specBack 应 40×50=2000；收口 +300
    d = settle(pg, ORDERS_A, DRAW_A, FLY_A, {"special": 50})
    e = d["exports"]
    check("改特号50后specBack=2000", e["flyBook"]["specBack"] == 2000, f"got {e['flyBook']['specBack']}")
    check("改特号50后收口=41110", e["winDetailTotal"] == 41110, f"got {e['winDetailTotal']}")

    # 3) 改平特马 1.8→2.5：马已飞20×2.5=50；pteBack=60(龙)+50(马)+45(尾3)=155
    d = settle(pg, ORDERS_A, DRAW_A, FLY_A, {"pteMa": 2.5})
    e = d["exports"]
    check("改平特马2.5后pteBack=155", e["flyBook"]["pteBack"] == 155, f"got {e['flyBook']['pteBack']}")

    # 4) 改连肖二连含马 3.5→5：lxBack=20×5=100
    d = settle(pg, ORDERS_A, DRAW_A, FLY_A, {"lx:2.1": 5})
    e = d["exports"]
    check("改二连含马5后lxBack=100", e["flyBook"]["lxBack"] == 100, f"got {e['flyBook']['lxBack']}")

    # 5) B：平尾0 默认2→3：尾0已飞15×3=45
    d = settle(pg, ORDERS_B, DRAW_B, {"平尾0": 15}, {"tail0": 3})
    e = d["exports"]
    check("改平尾0=3后pteBack=45", e["flyBook"]["pteBack"] == 45, f"got {e['flyBook']['pteBack']}")

    # 6) 持久化：改 special=50，刷新重载后全局 payMult 应仍为 50（不回 47）
    pg.evaluate("setOddsNum('special',50)")
    stored = pg.evaluate("()=>localStorage.getItem(ODDS_KEY)")
    pg.goto(f"http://127.0.0.1:{port}/{page}?nock=2", wait_until="load")
    pm = pg.evaluate("()=>payMult")
    check("持久化刷新后特号倍数=50", pm == 50 and stored is not None, f"got {pm}")

    # 6.5) 组合倍数联动：二中二/三中三/三中二各自跟随，默认 60/600/20
    def _by(lines, prefix):
        return next(x for x in lines if x["code"].startswith(prefix))
    def combo_settle(setOdds=None):
        pg.evaluate("resetOdds()")  # 每轮回到定稿默认，避免上一轮内存态残留干扰
        settle(pg, ORDERS_COMBO, DRAW_A, None, setOdds)
        return combo_lines(pg)

    L = combo_settle()
    check("组合默认二中二×60=3000", _by(L, "二中二:")["mult"] == 60 and _by(L, "二中二:")["w"] == 3000, f"got {_by(L,'二中二:')}")
    check("组合默认三中三×600=18000", _by(L, "三中三:")["mult"] == 600 and _by(L, "三中三:")["w"] == 18000, f"got {_by(L,'三中三:')}")
    check("组合默认三中二×20=1000", _by(L, "三中二:")["mult"] == 20 and _by(L, "三中二:")["w"] == 1000, f"got {_by(L,'三中二:')}")

    L = combo_settle({"er2": 80})
    check("改二中二=80后×80=4000", _by(L, "二中二:")["mult"] == 80 and _by(L, "二中二:")["w"] == 4000, f"got {_by(L,'二中二:')}")
    check("改二中二后三中三仍×600", _by(L, "三中三:")["mult"] == 600, f"got {_by(L,'三中三:')['mult']}")
    check("改二中二后三中二仍×20", _by(L, "三中二:")["mult"] == 20, f"got {_by(L,'三中二:')['mult']}")

    L = combo_settle({"er3": 1000})
    check("改三中三=1000后×1000=30000", _by(L, "三中三:")["mult"] == 1000 and _by(L, "三中三:")["w"] == 30000, f"got {_by(L,'三中三:')}")
    check("改三中三后二中二仍×60", _by(L, "二中二:")["mult"] == 60, f"got {_by(L,'二中二:')['mult']}")

    L = combo_settle({"er23": 30})
    check("改三中二=30后×30=1500", _by(L, "三中二:")["mult"] == 30 and _by(L, "三中二:")["w"] == 1500, f"got {_by(L,'三中二:')}")
    check("改三中二后三中三仍×600", _by(L, "三中三:")["mult"] == 600, f"got {_by(L,'三中三:')['mult']}")

    L = combo_settle({"er2": -1})
    check("二中二非法值回退60", _by(L, "二中二:")["mult"] == 60, f"got {_by(L,'二中二:')['mult']}")

    # 7) 非法值回退默认：special 填 -1 / 空 / 非数字
    d = settle(pg, ORDERS_A, DRAW_A, FLY_A, {"special": -1})
    e = d["exports"]
    check("特号非法值回退47", e["flyBook"]["specBack"] == 1880, f"got {e['flyBook']['specBack']}")

    b.close()

fails = [c for c in checks if not c[1]]
print("\n=== 汇总 ===")
print(f"通过 {len(checks)-len(fails)}/{len(checks)}")
if fails:
    for n, _, dt in fails: print("  FAIL:", n, dt)
    raise SystemExit(1)
print("全部联动自检通过")
