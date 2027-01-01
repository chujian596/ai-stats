#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
联盟站「文字墙」读取解码对账脚本（4901996 / h3.wanpz.com 静态 JS）

与图库图纸频道是两类载体：
  - 图库频道：content 空，只给 XOR 加扰图片，需识图（见 gallery_reader.py）。
  - 本脚本：栏目正文是静态 JS，atob(b64) -> JSON -> html 二次 JSON，明文 HTML 一行一期，
    自带约 20 期历史与准/错标注；静态 JS 裸 curl 直连，不随页面首屏滑块。

每条栏目都登记来源路径（页面 URL / JS URL / 访问方式 / 解码方式 / 抓取时间 / 原始字节），
便于复查是否改料、是否靠谱、命中率与错误率。对账只对标澳门特号特肖。

子命令：
  fetch     : 拉全部 ruleId 的 JS -> 解码解析 -> 对照官方特肖 -> 写 textwall-snapshot.json
  reconcile : 只用已落盘的解析结果重算统计（不重新下载）
"""
import json, os, re, subprocess, sys, time, datetime, base64, hashlib
import period_key as PK

ROOT = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(ROOT, "textwall-rules.json")
SNAPSHOT = os.path.join(ROOT, "textwall-snapshot.json")
OFFICIAL_JSON = os.path.join(ROOT, "official-history.json")

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
OFFICIAL_BASE = "https://ismkog.xn--n8jaf0byahm4a2c4cybyssjl201en76e.xn--q9jyb4c:21044"

# 站点来源登记（同一套引擎可能套娃多个镜像站；新增站点在此追加）
SOURCE = {
    "siteName": "澳门大联盟 4901996",
    "pageHost": "https://yyaann490137.4901996gg.app:8450",
    "siteNo": "490137",
    "jsBase": "https://h3.wanpz.com/script/490137",
    "pagePattern": "{pageHost}/book-detail?ruleId={ruleId}&lotteryType=1",
    "jsPattern": "{jsBase}/dynamic_{ruleId}_1.js",
    "access": "静态 JS，curl -sk 直连、免 token、免登录；页面首屏有滑块拼图，但数据 JS 不随滑块",
    "decode": "JS 体 var G_xxx=JSON.parse(__ras(atob('<b64>')))；base64 解码得 JSON，html 字段为二次 JSON 串需再 json.loads；__ras 本族实测恒等",
    "captcha": "浏览器首访页面需人工过滑块；数据 JS 可裸 curl 复查",
    "lottery": "macao",
}

ZOD = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]
NUM2Z = {}
for z, ns in [("马", [1, 13, 25, 37, 49]), ("蛇", [2, 14, 26, 38]), ("龙", [3, 15, 27, 39]),
              ("兔", [4, 16, 28, 40]), ("虎", [5, 17, 29, 41]), ("牛", [6, 18, 30, 42]),
              ("鼠", [7, 19, 31, 43]), ("猪", [8, 20, 32, 44]), ("狗", [9, 21, 33, 45]),
              ("鸡", [10, 22, 34, 46]), ("猴", [11, 23, 35, 47]), ("羊", [12, 24, 36, 48])]:
    for n in ns:
        NUM2Z[n] = z

KILL_RE = re.compile(r"杀|亡|禁|绝|稳杀")
REC_RE = re.compile(r"肖|码|中特|平特")

# 分类 -> 生肖 映射（六合彩行业通用分类，用于把「白肖/女肖/家禽/天肖」等换算成具体生肖）
CAT2ZOD = {
    "白肖": ["鼠", "牛", "虎", "鸡", "狗", "猪"],
    "黑肖": ["兔", "龙", "蛇", "马", "羊", "猴"],
    "男肖": ["鼠", "牛", "虎", "龙", "马", "猴", "狗"],
    "女肖": ["兔", "蛇", "羊", "鸡", "猪"],
    "家禽": ["牛", "马", "羊", "鸡", "狗", "猪"],
    "野兽": ["鼠", "虎", "兔", "龙", "蛇", "猴"],
    "天肖": ["兔", "马", "猴", "猪", "牛", "龙"],
    "地肖": ["鼠", "虎", "蛇", "羊", "鸡", "狗"],
    "前肖": ["鼠", "牛", "虎", "兔", "龙", "蛇"],
    "后肖": ["马", "羊", "猴", "鸡", "狗", "猪"],
    "左肖": ["鼠", "牛", "虎", "兔", "龙", "蛇"],
    "右肖": ["马", "羊", "猴", "鸡", "狗", "猪"],
}

# 非生肖维度标题（本就不是肖维度，无法换算成生肖）
NONZOD_RE = re.compile(r"尾|波|头数|头】|一段|段】|单双|大小|五行|三合|东南|西北|成语|琴棋|三国|四季|风雨|雷电|朝夕|日夜|胆大|胆小|合数|两季|吉美|凶丑|文房|买啥|一行|二字|三字|六四二|吃肉|吃草|肉菜草")

TAG_RE = re.compile(r"<[^>]+>")
# 文本里就写着生肖的栏目（成语/两字/三字/六四二/明文肖）
TEXT_ZOD_RE = re.compile(r"成语|两字|三字|六四二|明文|生肖|平特")


def curl(url, timeout=15):
    p = subprocess.run(["curl", "-sk", "--compressed", "-m", str(timeout), "-A", UA, url],
                       capture_output=True, timeout=timeout + 5)
    return p.stdout.decode("utf-8", errors="ignore")


def load_official():
    """官方历史：{期号int: {specialNum, specialZod, all}}。优先本地缓存，缺失再拉。"""
    if os.path.exists(OFFICIAL_JSON):
        try:
            return json.load(open(OFFICIAL_JSON, encoding="utf-8"))
        except Exception:
            pass
    arr = json.loads(curl(OFFICIAL_BASE + "/api/v1/lotteries/macao/histories?year=2026"))
    off = {}
    for x in arr or []:
        nums = x.get("winner_numbers") or []
        if not nums:
            continue
        sp = nums[-1]
        off[str(x["draw"])] = {"specialNum": sp, "specialZod": NUM2Z.get(sp), "all": nums}
    json.dump(off, open(OFFICIAL_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return off


def decode_js(raw):
    """从 JS 体取 b64 -> JSON；返回 dict（含 html 或 data 结构化行）。失败返回 None。"""
    m = re.search(r"atob\('([A-Za-z0-9+/=]+)'", raw)
    if not m:
        return None
    try:
        j = json.loads(base64.b64decode(m.group(1)).decode("utf-8"))
    except Exception:
        return None
    if isinstance(j, dict) and "html" in j:
        h = j["html"]
        if isinstance(h, str) and h.startswith('"'):
            h = json.loads(h)
        j["html"] = h
    return j


def clean_title(h):
    m = re.search(r'ny-title">(.*?)</div>', h, re.S)
    t = TAG_RE.sub("", m.group(1)) if m else ""
    return re.sub(r"\s+", " ", t).strip()


def parse_rows(h, title=""):
    """解析 HTML 行 -> [{period, zods, openedText, openedZod, selfMark, src}]。"""
    title_guess = title or ""
    rows = []
    for li in re.findall(r"<li[^>]*>(.*?)</li>", h, re.S):
        mp = re.search(r"(\d+)期", li)
        if not mp:
            continue
        period = int(mp.group(1))
        mo = re.search(r"开[:：]\s*(?:<[^>]+>)*\s*([^<<]+)", li)
        opened_text = mo.group(1).strip() if mo else ""
        if not opened_text:
            mo2 = re.search(r"[開开][:：]\s*(?:<[^>]+>)*\s*([？?]?\d*)", li)
            opened_text = mo2.group(1) if mo2 else ""
        opened_zod = next((z for z in ZOD if z in opened_text), None)
        if "？" in opened_text or "?" in opened_text:
            opened_zod = None
        # 只取「开:」之前的部分作为预测区
        pick_part = re.split(r"[開开][:：]", li)[0]

        zods = []
        src = "zod"
        # 1) span 里直接写的生肖字
        for s in re.findall(r"<span[^>]*>([^<]+)</span>", pick_part):
            if s.strip() in ZOD:
                zods.append(s.strip())
        # 2) 号码 -> 生肖（六码复式/⑨码/精准16码/一波②码 这类只给号码）
        if not zods:
            num_part = TAG_RE.sub(" ", pick_part)
            nums = re.findall(r"(?<!\d)([0-4]\d)(?!\d)", num_part)
            if not nums:
                # 有些栏目「开:」在号码前面（如精准16码），号码写在开奖结果后面
                full = TAG_RE.sub(" ", li)
                nums = re.findall(r"(?<!\d)([0-4]\d)(?!\d)", full)
                # 剔除开奖结果里那个数（开:后面的号码）
                opened_nums = re.findall(r"[開开][:：][^0-9]{0,30}([0-4]\d)", full)
                for n in opened_nums:
                    if n in nums:
                        nums.remove(n)
            conv = [NUM2Z[int(n)] for n in nums if 1 <= int(n) <= 49]
            if conv:
                zods = conv
                src = "num2zod"
        # 3) 分类词 -> 生肖（白肖/女肖/家禽/天肖/前后左右）
        if not zods:
            txt = TAG_RE.sub("", pick_part)
            for cat, zs in CAT2ZOD.items():
                if cat in txt:
                    zods = list(zs)
                    src = "cat2zod"
                    break
        # 4) 成语/两字/三字/明文含生肖字（如「虎嘴拔牙」含虎）
        if not zods and TEXT_ZOD_RE.search(title_guess):
            txt = TAG_RE.sub("", pick_part)
            hitzs = [ch for ch in txt if ch in ZOD]
            zods = list(dict.fromkeys(hitzs))[:8]
            if zods:
                src = "text2zod"
        # 去重保序
        zods = list(dict.fromkeys(zods))
        self_mark = "准" if "准" in li else ("错" if "错" in li else "")
        rows.append({"period": period, "zods": zods, "openedText": opened_text,
                     "openedZod": opened_zod, "selfMark": self_mark, "src": src})
    return rows


def classify(title):
    t = title or ""
    if NONZOD_RE.search(t):
        return "other"
    if KILL_RE.search(t):
        return "kill"
    if REC_RE.search(t):
        return "rec"
    return "other"


def judge(kind, zods, off_zod):
    if not off_zod or not zods:
        return None
    if kind == "kill":
        return "miss" if off_zod in zods else "hit"
    return "hit" if off_zod in zods else "miss"


def missing_periods(rows, kind, official):
    """近期窗口内官方已开奖、但源站漏发的期（视为未交付/隐藏错期，计 miss）。

    窗口取最晚期号往前回溯「已发期数」那么多期（下限 10），避免早年串入期号
    或上墙只保留近几十期造成的截断把旧期误算成缺更。
    """
    if kind not in ("kill", "rec"):
        return []
    settled = [r["period"] for r in rows if r.get("officialZod")]
    if not settled:
        return []
    hi = max(settled)
    depth = len(settled)
    lo = hi - depth + 1
    off_periods = {int(k) for k, v in official.items() if v and v.get("specialZod")}
    published = set(settled)
    return sorted(p for p in off_periods if lo <= p <= hi and p not in published)


def reconcile_columns(columns, official):
    """对已解析行重新对账，并把窗口内缺更期计入 miss。"""
    for c in columns:
        hit = miss = unresolved = 0
        mismatch = []
        for r in c["rows"]:
            off = PK.hist_rec(official, r["period"], datetime.date.today().year)
            off_zod = off["specialZod"] if off else None
            r["officialZod"] = off_zod
            v = judge(c["kind"], r["zods"], off_zod)
            r["verdict"] = v
            if v == "hit":
                hit += 1
            elif v == "miss":
                miss += 1
                if r.get("selfMark") == "准" and v == "miss":
                    mismatch.append({"period": r["period"], "selfMark": r["selfMark"], "verdict": v})
            else:
                unresolved += 1
        missing = missing_periods(c["rows"], c["kind"], official)
        miss += len(missing)
        total = hit + miss
        acc = hit / total if total else None
        miss_rate = miss / total if total else None
        expected = len([r for r in c["rows"] if r.get("officialZod")]) + len(missing)
        coverage = (expected - len(missing)) / expected if expected > 0 else None
        cls = "watch"
        if total >= 10:
            cls = "good" if (acc is not None and acc >= 0.7) else "bad"
        c.update({"hit": hit, "miss": miss, "unresolved": unresolved, "total": total,
                  "acc": round(acc, 3) if acc is not None else None,
                  "missRate": round(miss_rate, 3) if miss_rate is not None else None,
                  "cls": cls,
                  "missingPeriods": missing, "missingCount": len(missing),
                  "expected": expected, "coverage": round(coverage, 3) if coverage is not None else None})
        c["mismatch"] = [{"period": r["period"], "selfMark": r["selfMark"], "verdict": r["verdict"]}
                         for r in c["rows"] if r.get("selfMark") and r["verdict"]
                         and ((r["selfMark"] == "准" and r["verdict"] == "miss")
                              or (r["selfMark"] == "错" and r["verdict"] == "hit"))]
    return columns


def fetch_all():
    rules = json.load(open(RULES, encoding="utf-8"))
    official = load_official()
    prev = {}
    if os.path.exists(SNAPSHOT):
        try:
            old = json.load(open(SNAPSHOT, encoding="utf-8"))
            prev = {c["ruleId"]: {r["period"]: r["zods"] for r in c["rows"]} for c in old.get("columns", [])}
        except Exception:
            prev = {}

    columns = []
    for rule_id, link_title in rules.items():
        js_url = SOURCE["jsPattern"].format(jsBase=SOURCE["jsBase"], ruleId=rule_id)
        page_url = SOURCE["pagePattern"].format(pageHost=SOURCE["pageHost"], ruleId=rule_id)
        raw = curl(js_url)
        j = decode_js(raw)
        col = {"ruleId": rule_id, "title": link_title, "sourceUrl": page_url, "jsUrl": js_url,
               "access": SOURCE["access"], "decode": SOURCE["decode"], "siteNo": SOURCE["siteNo"],
               "fetchedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               "rawBytes": len(raw), "rawSha": hashlib.sha1(raw.encode("utf-8", "ignore")).hexdigest()[:10],
               "rows": []}
        if not j or "html" not in j:
            col["kind"] = "other"
            col["note"] = "JS 无 html 正文"
            col.update({"hit": 0, "miss": 0, "unresolved": 0, "total": 0, "acc": None,
                        "missRate": None, "cls": "watch", "changed": False, "changedPeriods": [],
                        "mismatch": []})
            columns.append(col)
            continue

        h = j["html"]
        title = clean_title(h) or link_title
        col["title"] = title
        col["kind"] = classify(title)
        rows = parse_rows(h, title)

        changed_periods = []
        old_rows = prev.get(rule_id, {})
        for r in rows:
            # 改料复查：历史期生肖与上次快照不一致
            if r["period"] in old_rows and old_rows[r["period"]] != r["zods"]:
                changed_periods.append({"period": r["period"], "before": old_rows[r["period"]], "after": r["zods"]})
            col["rows"].append(r)

        col["changed"] = bool(changed_periods)
        col["changedPeriods"] = changed_periods
        reconcile_columns([col], official)

        if NONZOD_RE.search(title) or not any(r["zods"] for r in rows):
            col["nonZodiac"] = True
        columns.append(col)
        time.sleep(0.15)

    snap = {"fetchedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "officialCount": len(official), "source": SOURCE, "columns": columns}
    json.dump(snap, open(SNAPSHOT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    report(snap)


def report(snap):
    cols = snap["columns"]
    kill = [c for c in cols if c["kind"] == "kill"]
    rec = [c for c in cols if c["kind"] == "rec"]
    g = sum(1 for c in cols if c["cls"] == "good")
    b = sum(1 for c in cols if c["cls"] == "bad")
    w = sum(1 for c in cols if c["cls"] == "watch")
    print(f"栏目 {len(cols)}（杀肖 {len(kill)} / 推荐 {len(rec)} / 其他 {len(cols)-len(kill)-len(rec)}）；"
          f"官方历史 {snap['officialCount']} 期；准 {g} · 差 {b} · 观察 {w}")
    for c in cols:
        if c["kind"] == "other":
            continue
        pct = f"{round(c['acc']*100)}%" if c["acc"] is not None else "—"
        cov = f" 覆盖{round(c['coverage']*100)}%" if c.get("coverage") is not None else ""
        ms = f" 缺更{c['missingCount']}" if c.get("missingCount") else ""
        flag = " 改料!" if c.get("changed") else ""
        mm = f" 自标不符{len(c['mismatch'])}" if c.get("mismatch") else ""
        print(f"  [{c['cls']}] {c['title']} 中{c['hit']} 错{c['miss']}{ms} 待{c['unresolved']} {pct}{cov}{flag}{mm}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "fetch"
    if arg == "fetch":
        fetch_all()
    else:
        snap = json.load(open(SNAPSHOT, encoding="utf-8"))
        official = load_official()
        reconcile_columns(snap["columns"], official)
        snap["officialCount"] = len(official)
        json.dump(snap, open(SNAPSHOT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        report(snap)
