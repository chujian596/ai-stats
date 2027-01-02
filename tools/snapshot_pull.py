#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开奖前数据快照：三体系全站抓取
wanpz-h2 / wanpz-h9 / bdmijg
"""
import requests, re, base64, zlib, json, os, sys, time, glob
from datetime import datetime, date
from concurrent.futures import ThreadPoolExecutor

requests.packages.urllib3.disable_warnings()
BASE = "/home/user/Doubao/chats/36344898080638210"
sys.path.insert(0, os.path.join(BASE, "ai-stats"))
import period_key as PK
HEAD = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"}
ZODIAC = "鼠牛虎兔龙蛇马羊猴鸡狗猪"
# 掉站回补规矩：上一版有票、本轮漏抓的站，先重试，再兜底沿用当天上一版；跨期不补
RETRY_ROUNDS = 3
RETRY_GAP = 8


def _load_site_directory():
    p = os.path.join(BASE, "ai-stats", "data", "site-directory.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"bySiteId": {}, "bySiteKey": {}}


SITE_DIRECTORY = _load_site_directory()


def _load_removed():
    """已下架站复合键（system:siteKey）集合；拿不到返回空集合（不过滤）。"""
    p = os.path.join(BASE, "ai-stats", "data", "removed-sites.json")
    try:
        with open(p, encoding="utf-8") as f:
            rs = json.load(f)
        if isinstance(rs, dict) and isinstance(rs.get("sites"), list):
            return set(rs["sites"])
    except Exception:
        pass
    return set()


REMOVED_SITES = _load_removed()


def attach_site_name(rec):
    """给每个抓取记录固化 siteId / 站名，后续任何一期都能追回同站。"""
    key = str(rec.get("siteKey") or "")
    system = rec.get("system") or ""
    site = (SITE_DIRECTORY.get("bySiteId") or {}).get(f"{system}:{key}") \
        or (SITE_DIRECTORY.get("bySiteKey") or {}).get(key)
    if site:
        rec["siteId"] = site["siteId"]
        rec["siteName"] = site["name"]
        rec["displayName"] = site["displayName"]
        rec["nameSource"] = site["nameSource"]
    else:
        rec.setdefault("siteName", "未登记站")
        rec.setdefault("siteId", f"{system}:{key}")
    return rec


def _settled_period():
    """已开奖入账最大期：优先 official-history.json（真实开奖史），兜底 latest-period/max-zodiac-ledger。

    F-305 修复：latest-period.json 的 period 是「资料期」，盘前会等于当期，
    用它做 settled 会把当期站全部误判为「上期料」隔离（ok/fail 双记）。故改用真实开奖史。
    """
    for p in (os.path.join(BASE, "ai-stats", "official-history.json"),
              os.path.join(BASE, "official-history.json")):
        try:
            d = json.load(open(p, encoding="utf-8"))
            iss = [int(k) for k in d.keys() if str(k).isdigit()]
            if iss:
                return max(iss)
        except Exception:
            continue
    try:
        p = os.path.join(BASE, "ai-stats", "data", "latest-period.json")
        d = json.load(open(p, encoding="utf-8"))
        v = int(d.get("period") or 0)
        if v:
            return v
    except Exception:
        pass
    try:
        p = os.path.join(BASE, "ai-stats", "data", "max-zodiac-ledger.json")
        d = json.load(open(p, encoding="utf-8"))
        iss = [int(k) for k in d.get("periods", {}).keys() if str(k).isdigit()]
        return max(iss) if iss else 0
    except Exception:
        return 0


def _target_period():
    """当期资料期：读 latest-period.json 系统指针，返回 (短号, 复合号)。读不到返回 (0, 0)。"""
    try:
        d = json.load(open(os.path.join(BASE, "ai-stats", "data", "latest-period.json"), encoding="utf-8"))
        p = int(d.get("period") or 0)
    except Exception:
        p = 0
    if not p:
        return 0, 0
    y = date.today().year
    return p, y * 1000 + p


def _comp_of(issue, target_pure=None, cur_year=None):
    """站方纯期号 → 年度感知复合号。

    纯号默认归已结算/当前资料年 cur_year；cur_year 缺省回落历史年 DEFAULT_YEAR。
    历史归档大期号不会出现在当期快照；不靠当前日历年硬推断旧末年。
    """
    if issue is None:
        return 0
    y = cur_year or PK.DEFAULT_YEAR
    return y * 1000 + int(issue)


def hourly_hash():
    n = datetime.now()
    s = f"{n.year}{n.month:02d}{n.day:02d}_{n.hour}"
    h = 0
    for c in s:
        h = ((h << 5) - h + ord(c)) | 0
    return abs(h).__format__('x')


def get(url, timeout=25):
    # 代理不稳时自动回退直连（2026-11-15/16 均出现 vortex 代理 502 导致整批失败）
    try:
        return requests.get(url, timeout=timeout, verify=False, headers=HEAD)
    except Exception:
        # 代理体质的任何失败（502 RemoteDisconnected / ReadTimeout / ProxyError）一律回退直连
        s = requests.Session(); s.trust_env = False
        return s.get(url, timeout=timeout, verify=False, headers=HEAD)

# 失败两分类（口径见用户约定）：
#   not_updated  = 连接成功，但站点本期还没放出料（empty / 无栏目 / 页面无数据）——不重连，下次再抓
#   fetch_error  = 连接/抓取失败（断线、超时、HTTP 非 200、解析坏数据）——反复重连到成功为止
NOT_UPDATED_KINDS = {"empty", "no_cols", "empty_html", "empty_page"}


def classify_fail(err):
    if not err:
        return None
    if err in NOT_UPDATED_KINDS:
        return "not_updated"
    e = str(err).lower()
    if any(k in e for k in ("empty", "无料", "未更新", "还没更新", "not_updated", "not updated")):
        return "not_updated"
    return "fetch_error"


def fetch_js(url):
    r = get(url)
    if r.status_code != 200:
        return None, f"http{r.status_code}"
    m = re.search(r"atob\('([^']+)'\)", r.text)
    if not m:
        # 页面 200 但本期还没挂出加密料 → 站点未更新，区别于连接失败
        return None, "empty_page"
    try:
        return json.loads(base64.b64decode(m.group(1)).decode('utf-8')), None
    except Exception:
        return None, "bad_json"


def fetch_wanpz_js(host, rel, hh):
    """先 HTTPS，失败回退 HTTP(80)。2027-01-01 跨年期 wanpz 443 边缘回源 503，后端 80 仍正常。
    返回 (js, err, scheme)；全失败时 scheme=None。"""
    last = None
    for scheme in ("https", "http"):
        url = f"{scheme}://{host}.wanpz.com/script/{rel}?v={hh}"
        js, err = fetch_js(url)
        if js is not None:
            return js, err, scheme
        last = err
    return None, last, None


def extract_wanpz(system, site_key, js):
    """从 temps_result js 提取当期各栏目推荐"""
    items = js.get('data') if isinstance(js, dict) else None
    if not items:
        return None
    # 只保留新澳彩(Macau)
    valid = []
    target = 0
    def _ii(v):
        try:
            return int(str(v).strip().lstrip('0') or '0')
        except (ValueError, AttributeError):
            return None
    # 当期锚点：cacheKey 里的 7 位复合号（年×1000+期）。跨年重置后 001 纯号小于上期 365，
    # 不能再用 shortIssue 数值 max 定当期；复合号末三位即当期纯号。
    # 复合号在 rule 行位于第 6 段（index5）、api 行位于第 4 段（index3）；ruleId 段位不同，勿混入。
    def _comp_from_ck(ck):
        parts = (ck or '').split(':')
        for idx in (5, 3):
            if idx < len(parts):
                p = parts[idx]
                if len(p) == 7 and p.isdigit():
                    return int(p)
        return None
    def _comp_from_issue(v):
        if v is None:
            return None
        s = str(v).strip()
        if s.isdigit() and len(s) >= 6:  # 7 位复合号，如 2027002
            return int(s)
        return None

    row_comps = []
    ck_comps = [c for c in (_comp_from_ck(it.get('cacheKey')) for it in items) if c]
    for it in items:
        dd = it.get('data')
        if not isinstance(dd, dict) or not dd.get('data'):
            continue
        rtype = dd.get('ruleType') or ''
        ck = it.get('cacheKey') or ''
        if rtype and rtype != 'Macau':
            continue
        if not rtype and 'Macau' not in ck:
            continue
        title = (dd.get('title') or '').strip()
        if not title or '获取' in title:
            continue
        rows = dd['data']
        valid.append((it.get('widgetId'), dd.get('ruleId'), title, rows))
        for r in rows:
            ci = _comp_from_issue(r.get('issue'))
            if ci:
                row_comps.append(ci)

    comps = ck_comps + row_comps
    target_comp = max(comps) if comps else 0
    target = target_comp % 1000 if target_comp else 0

    if target == 0:
        mx = 0
        for _, _, _, rows in valid:
            for r in rows:
                si = _ii(r.get('shortIssue'))
                if si:
                    mx = max(mx, si)
        target = mx
    if not valid or target == 0:
        return None

    cols = {}
    for wid, rid, title, rows in valid:
        cur = None
        for r in rows:
            g = r.get('g') or {}
            issues = g.get('issues') or []
            rsi = _ii(r.get('shortIssue'))
            iss_n = [_ii(x) for x in issues]
            ri = _comp_from_issue(r.get('issue'))
            if ri == target_comp or rsi == target or target in iss_n:
                cur = r
                break
        if not cur:
            continue
        g = cur.get('g') or {}
        vals = []
        for k in sorted(g.keys()):
            if k == 'issues':
                continue
            v = g[k]
            if isinstance(v, list):
                vals.extend([str(x) for x in v])
            elif v:
                vals.append(str(v))
        if not vals:
            continue
        joined = ''.join(vals)
        if '更新' in joined:
            continue
        cols[title] = {
            "value": "".join(vals),
            "parts": vals,
            "ruleId": rid,
            "widgetId": wid,
        }
    if not cols:
        return None
    return {"system": system, "siteKey": site_key, "issue": target, "columns": cols}


def pull_h2(site_key):
    hh = hourly_hash()
    js, ferr, _ = fetch_wanpz_js("h2", f"{site_key}/temps_result_1.js", hh)
    if not js:
        return {"system": "wanpz-h2", "siteKey": site_key, "error": ferr or "no_data"}
    res = extract_wanpz("wanpz-h2", site_key, js)
    if not res:
        return {"system": "wanpz-h2", "siteKey": site_key, "error": "empty"}
    # 0491 等站的绝杀专区等额外列已在 temps 内，无需 dynamic
    return res


def pull_h9(site_key):
    hh = hourly_hash()
    js, ferr, _ = fetch_wanpz_js("h9", f"{site_key}/temps_result_1.js", hh)
    if not js:
        return {"system": "wanpz-h9", "siteKey": site_key, "error": ferr or "no_data"}
    res = extract_wanpz("wanpz-h9", site_key, js)
    if not res:
        return {"system": "wanpz-h9", "siteKey": site_key, "error": "empty"}
    # 12460 绝杀三肖在 dynamic_1036811
    if site_key == '12460':
        dj, _, _ = fetch_wanpz_js("h9", "12460/dynamic_1036811_1.js", hh)
        if dj:
            txt = dj.get('html') if isinstance(dj, dict) else ''
            txt = re.sub(r'<[^>]+>', '', str(txt)).replace('\n', '')
            found = re.findall(r"(\d{3})期[：:]?\s*绝杀三肖【([^】]+)】", txt)
            for iss, val in found:
                if int(iss) == res["issue"]:
                    res["columns"]["绝杀三肖"] = {"value": val.strip(), "parts": list(val.strip()),
                                                "ruleId": "dynamic_1036811", "widgetId": None}
                    break
    return res


def pull_wanpz(system, site_key):
    """任意 wanpz 子域：h1/h2/h3/h5/h6/h8/h9/h10。"""
    if system == 'wanpz-h9':
        return pull_h9(site_key)
    if system == 'wanpz-h2':
        return pull_h2(site_key)
    host = system.replace('wanpz-', '')
    hh = hourly_hash()
    js, ferr, _ = fetch_wanpz_js(host, f"{site_key}/temps_result_1.js", hh)
    if not js:
        return {"system": system, "siteKey": site_key, "error": ferr or "no_data"}
    res = extract_wanpz(system, site_key, js)
    if not res:
        return {"system": system, "siteKey": site_key, "error": "empty"}
    return res


def pull_bdmijg(jsid, target_issue=None):
    key = jsid if jsid.startswith('js-') else f"js-{jsid}"
    url = f"https://api.bdmijg.com/{key}-index?v=11122"
    try:
        r = get(url, timeout=30)
    except Exception:
        return {"system": "bdmijg", "siteKey": key, "error": "net"}
    if r.status_code != 200:
        return {"system": "bdmijg", "siteKey": key, "error": f"http{r.status_code}"}
    m = re.search(r"var\s+__jGr\s*=\s*'(.*?)';", r.text, re.S)
    if not m:
        return {"system": "bdmijg", "siteKey": key, "error": "no_jGr"}
    try:
        obj = json.loads(m.group(1))
    except Exception:
        return {"system": "bdmijg", "siteKey": key, "error": "bad_json"}
    chunks = []
    for val in obj.values():
        if isinstance(val, list):
            for v in val:
                if not isinstance(v, str):
                    continue
                try:
                    chunks.append(zlib.decompress(base64.b64decode(v), -15).decode('utf-8', 'ignore'))
                except Exception:
                    pass
        elif isinstance(val, str) and len(val) > 20:
            try:
                chunks.append(zlib.decompress(base64.b64decode(val), -15).decode('utf-8', 'ignore'))
            except Exception:
                pass
    html = ''.join(chunks)
    if not html:
        return {"system": "bdmijg", "siteKey": key, "error": "empty_html"}
    pairs = re.findall(r"(\d{3})期[：:]([^\s【】<>「」]{2,14})【([^】]{0,60})】", html)
    counts = {}
    for iss, name, val in pairs:
        if '更新' in name or '更新' in val:
            continue
        counts[iss] = counts.get(iss, 0) + 1
    target = int(target_issue) if target_issue else max((int(k) for k in counts), default=0)
    cols = {}
    for iss, name, val in pairs:
        if int(iss) != target:
            continue
        name = name.strip()
        if '更新' in name or '更新' in val or '發' in val:
            continue
        if name in cols:
            continue
        cols[name] = {"value": val.strip(), "parts": [val.strip()], "ruleId": None, "widgetId": None}
    if not cols:
        return {"system": "bdmijg", "siteKey": key, "issue": target, "error": "no_cols"}
    return {"system": "bdmijg", "siteKey": key, "issue": target, "columns": cols}


def repull(system, site_key, issue):
    """对掉站按体系重抓一次，返回站点结果（成功带 columns，失败带 error）"""
    if system.startswith('wanpz-'):
        return pull_wanpz(system, site_key)
    if system == 'bdmijg':
        return pull_bdmijg(site_key, issue)
    return {"system": system, "siteKey": site_key, "error": "unknown_system"}


def main():
    sites = json.load(open(os.path.join(BASE, 'all-sites-kill3.json')))
    wan = [(v['system'], str(v['siteKey'])) for v in sites.values() if str(v.get('system','')).startswith('wanpz-')]
    bd = [v['siteKey'] for v in sites.values() if v['system'] == 'bdmijg']

    # 剔除已下架空壳站（removed-sites）：不再抓取、不再计入未更新告警；榜单/建账口径一致
    if REMOVED_SITES:
        wan = [(s, k) for s, k in wan if f"{s}:{k}" not in REMOVED_SITES]
        bd = [k for k in bd if f"bdmijg:{k}" not in REMOVED_SITES]
    from collections import Counter
    print('wanpz=' + str(len(wan)) + ' ' + str(dict(Counter(x[0] for x in wan))) + f' bdmijg={len(bd)}')

    results = []
    with ThreadPoolExecutor(max_workers=20) as ex:
        futs = {ex.submit(pull_wanpz, s, k): (s, k) for s, k in wan}
        for f, meta in futs.items():
            try:
                results.append(f.result())
            except Exception as e:
                results.append({"system": meta[0], "siteKey": meta[1], "error": str(e)})

    from collections import Counter
    # 已结算锚点优先取 draw-latest.macao（带 year+draw，跨年可靠）；
    # 读不到再回落开奖史纯号 max（旧年场景，保持原兜底）。
    _ly, _lp, settled_comp = PK.read_settled_from_latest(
        os.path.join(BASE, "ai-stats", "draw-latest.json"))
    if not settled_comp:
        settled = _settled_period()
        settled_comp = PK.to_composite(settled, year=PK.DEFAULT_YEAR) if settled else 0
        settled_year = PK.DEFAULT_YEAR
    else:
        settled_year = _ly
    target_pure, target_comp = _target_period()

    def _iss(r):
        try:
            return int(r.get('issue'))
        except Exception:
            return None

    ok_iss = [i for r in results if 'columns' in r for i in (_iss(r),) if i is not None]
    # 目标期定向：优先系统资料期指针（跨年新期不靠 wanpz 成功站反推、也不被字符串 max 带偏）；
    # 无指针时回落：存在已翻到下期(>settled)的料取下期众数，否则全站众数。
    if target_pure:
        main_issue = target_pure
    else:
        future_iss = [i for i in ok_iss if _comp_of(i, target_pure, settled_year) > settled_comp]
        if future_iss:
            main_issue = Counter(future_iss).most_common(1)[0][0]
        elif ok_iss:
            main_issue = Counter(ok_iss).most_common(1)[0][0]
        else:
            main_issue = 0

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs2 = {ex.submit(pull_bdmijg, k, main_issue): ('bd', k) for k in bd}
        for f, meta in futs2.items():
            try:
                results.append(f.result())
            except Exception as e:
                results.append({"system": meta[0], "siteKey": meta[1], "error": str(e)})

    # 名单内但本轮既未成功也未报错的站，补记为 not_submitted，避免静默丢站
    listed = {f"{s}-{k}": (s, k) for s, k in wan}
    listed.update({f"bdmijg-{k}": ("bdmijg", k) for k in bd})
    have = {f"{r['system']}-{r['siteKey']}" for r in results}
    for lk, (sysname, sk) in listed.items():
        if lk not in have:
            results.append({"system": sysname, "siteKey": sk, "error": "not_submitted"})

    # ===== 失败两分类 + 连接失败重连 =====
    # fetch_error（断线/超时/HTTP 坏/解析坏）：退避反复重连，直到连上拿到料或转为未更新；
    # not_updated（连上了但站点本期还没放料）：不重连，记为未更新，等下次抓板。
    FETCH_RETRY_MAX = 6

    def _rk(r):
        return f"{r['system']}-{r['siteKey']}"

    by_key = {_rk(r): r for r in results}
    fetch_fail = [k for k, r in by_key.items() if classify_fail(r.get("error")) == "fetch_error"]
    fetch_retry_rounds = 0
    for rnd in range(FETCH_RETRY_MAX):
        if not fetch_fail:
            break
        fetch_retry_rounds += 1
        still = []
        for k in fetch_fail:
            r = by_key[k]
            sysname, sk = r["system"], str(r["siteKey"])
            try:
                res = repull(sysname, sk, main_issue)
            except Exception as e:
                res = {"system": sysname, "siteKey": sk, "error": str(e)}
            if "columns" in res:
                by_key[k] = res  # 重连成功，拿到料
            elif classify_fail(res.get("error")) == "not_updated":
                by_key[k] = res  # 连上了但没料 → 转为未更新，不再重试
            else:
                still.append(k)
                by_key[k] = res
        fetch_fail = still
        if fetch_fail:
            time.sleep(min(5 * (rnd + 1), 20))
    results = list(by_key.values())

    # 期号隔离：有料但回报期号仍属上期(复合号<=settled)的站，不进下期快照，转为未更新；
    # 上期料不冒充下期，也不参与下期快照的合并/carry/栏目并集。原始 issue 留痕 legacyIssue。
    # 年度感知：跨年新期 001（2027）不能用纯号 <=365 误判为旧期。
    legacy = []
    for r in results:
        if 'columns' not in r:
            continue
        i = _iss(r)
        if i is None:
            continue
        if settled_comp and _comp_of(i, target_pure, settled_year) <= settled_comp:
            r['legacyIssue'] = i
            r['issue'] = main_issue
            r.pop('columns', None)
            r['error'] = 'not_updated'
            legacy.append(f"{r['system']}-{r['siteKey']}")
    if legacy:
        print(f'  上期料隔离 {len(legacy)} 站（复合号<={settled_comp}，未进下期快照）')

    now = datetime.now()
    issue = main_issue or max((r.get('issue', 0) for r in results if 'columns' in r), default=0)

    # 基准：同一期、成功站数最多的一份快照（不含 -raw 留档）。
    # 不按时间最近取——最近一轮可能本身残缺；对齐同期最完整版，保证本轮不低于最佳水平；只补同期，不跨期。
    snap_dir = os.path.join(BASE, 'snapshots')
    today = now.strftime('%Y-%m-%d')
    existing = [g for g in glob.glob(os.path.join(snap_dir, f"snapshot-{issue}-*.json"))
                if '-raw' not in os.path.basename(g)]
    prev_path, prev_snap = None, None
    prev_ok, prev_same_day = {}, False
    best_n = -1
    best_ts = ''
    for g in sorted(existing):
        try:
            cand = json.load(open(g, encoding='utf-8'))
        except Exception:
            continue
        if int(cand.get('issue', 0) or 0) != issue:
            continue
        # 只按同一期判断；同一期可能跨午夜，不能因为自然日变了就不兜底。
        # 期号变化后旧期自然被排除，不会跨期补。
        ok_n = sum(1 for v in (cand.get('sites') or {}).values() if 'columns' in v)
        # 覆盖数相同时取 generated_at 最新的那份；不能用文件名 HHMM 排序（00:05 会排到 23:31 前面）。
        ts = str(cand.get('generated_at') or '')
        if ok_n > best_n or (ok_n == best_n and ts > best_ts):
            best_n, prev_path, prev_snap, best_ts = ok_n, g, cand, ts
    if prev_snap:
        prev_ok = {k: v for k, v in (prev_snap.get('sites') or {}).items() if 'columns' in v}
        prev_same_day = True

    cur_ok = {f"{r['system']}-{r['siteKey']}": r for r in results if 'columns' in r}
    dropped = [k for k in prev_ok if k not in cur_ok] if prev_same_day else []

    # 规矩一：掉站先重试，直到覆盖不低于上一版，或达到重试上限
    retry_rounds = 0
    carried = []
    if dropped:
        for _ in range(RETRY_ROUNDS):
            if not dropped:
                break
            retry_rounds += 1
            still = []
            for k in dropped:
                ps = prev_ok[k]
                try:
                    res = repull(ps.get('system'), str(ps.get('siteKey')), issue)
                except Exception as e:
                    res = {"system": ps.get('system'), "siteKey": str(ps.get('siteKey')), "error": str(e)}
                if 'columns' in res:
                    results.append(res)
                    cur_ok[k] = res
                else:
                    still.append(k)
            dropped = still
            if dropped:
                time.sleep(RETRY_GAP)
        # 规矩二：重试仍缺的站，沿用当天上一版的票兜底（标注 carry，跨期不补）
        for k in dropped:
            ps = dict(prev_ok[k])
            ps['carry'] = True
            ps['carryFrom'] = os.path.basename(prev_path)
            results.append(ps)
            cur_ok[k] = ps
            carried.append(k)

    # 规矩三：站还在、但本轮栏目比上一版少，按栏目并集补齐；后到的有效值可覆盖，
    # 空栏不能覆盖早先的有效值。这样“站没掉、栏目掉了”也不会把票数打回去。
    merged_columns = []
    if prev_same_day:
        for k, ps in prev_ok.items():
            cur = cur_ok.get(k)
            if not cur or 'columns' not in cur:
                continue
            old_cols = ps.get('columns') or {}
            cur_cols = cur.get('columns') or {}
            filled = []
            for cname, cd in old_cols.items():
                old_has = bool(cd.get('value')) or bool(cd.get('parts'))
                cur_has = bool((cur_cols.get(cname) or {}).get('value')) or bool((cur_cols.get(cname) or {}).get('parts'))
                if old_has and not cur_has:
                    cur_cols[cname] = cd
                    filled.append(cname)
            if filled:
                cur['columns'] = cur_cols
                cur['mergedColumns'] = sorted(set(cur.get('mergedColumns') or []) | set(filled))
                merged_columns.append(k)

    ok = [r for r in results if 'columns' in r]
    for r in ok:
        attach_site_name(r)
    bad = [r for r in results if 'error' in r]
    for b in bad:
        b["failKind"] = classify_fail(b.get("error")) or "fetch_error"
    bad_fetch = [b for b in bad if b["failKind"] == "fetch_error"]
    bad_update = [b for b in bad if b["failKind"] == "not_updated"]
    print(f'成功 {len(ok)} 站, 连接失败 {len(bad_fetch)} 站, 站点未更新 {len(bad_update)} 站, '
          f'掉站重试 {retry_rounds} 轮, 失败重连 {fetch_retry_rounds} 轮, 沿用兜底 {len(carried)} 站')
    for b in bad_fetch:
        print('  FETCH-FAIL', b['system'], b['siteKey'], b['error'])
    for b in bad_update:
        print('  NOT-UPDATED', b['system'], b['siteKey'], b['error'])
    for k in carried:
        print('  CARRY', k, '<-', os.path.basename(prev_path))

    def _fail_tag(b):
        return f"{b['system']}-{b['siteKey']}:{b['failKind']}:{b['error']}"

    def _fail_rec(b):
        return {"system": b["system"], "siteKey": str(b["siteKey"]),
                "failKind": b["failKind"], "error": b["error"]}

    snap = {
        "generated_at": now.strftime('%Y-%m-%d %H:%M:%S'),
        "issue": issue,
        "hourly_hash": hourly_hash(),
        "prev_snapshot": os.path.basename(prev_path) if prev_path else None,
        "retry_rounds": retry_rounds,
        "fetch_retry_rounds": fetch_retry_rounds,
        "carried": carried,
        "carried_count": len(carried),
        "merged_columns": merged_columns,
        "merged_columns_count": len(merged_columns),
        "sites": {f"{r['system']}-{r['siteKey']}": r for r in ok},
        "failed": [_fail_tag(b) for b in bad],
        "failedStations": [_fail_rec(b) for b in bad],
        "failed_fetch": [_fail_tag(b) for b in bad_fetch],
        "failed_not_updated": [_fail_tag(b) for b in bad_update],
    }
    os.makedirs(os.path.join(BASE, 'snapshots'), exist_ok=True)
    if (not issue) and not ok:
        # 站方本期尚未放料、未探到待开期号：不写空快照，避免冲掉既有在册名册；沿用最近有效快照。
        print('NO_NEW_PERIOD 站方尚未放料，未写空快照，沿用最近有效快照')
        return None
    path = os.path.join(BASE, 'snapshots', f"snapshot-{issue}-{now.strftime('%H%M')}.json")
    json.dump(snap, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('SNAPSHOT', path)
    return path


if __name__ == '__main__':
    main()
