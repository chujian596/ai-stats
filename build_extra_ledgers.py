#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四维度逐站逐期台账：平特一肖 / 波色 / 尾数 / 头数。

数据源：
  - 本地快照 ../snapshots/（early 18* / late 20*，晚份优先入账，早晚不一致标 changed）
  - 历史库 data/sites-current.json 的 history['平特1肖']（仅平特一肖可回溯早期）
  - 开奖 ../4901988-draws.json（七肖集合 / 特码波色 / 尾 / 头）

判定口径：
  平特一肖：推肖 ∈ 当期 6 平码生肖 ∪ 特肖（七肖集合）
  波色：    特码波色 ∈ 推色集合（红/蓝/绿）
  尾数：    特码个位 ∈ 推尾集合（0-9）
  头数：    特码头位 ∈ 推头集合（0-9，0 代表个位数号）

产出：data/pingte-ledger.json / wave-ledger.json / tail-ledger.json / head-ledger.json
样本不足只记录不定论；质检只做一致性核对，不改成绩。
"""
import json, glob, os, re, datetime, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from json_safe import load_json_safe, atomic_write_json

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
DRAW = PARENT / '4901988-draws.json'
DRAW_LATEST = ROOT / 'draw-latest.json'
SNAP = PARENT / 'snapshots'
ZOD = '鼠牛虎兔龙蛇马羊猴鸡狗猪'
WAVE = '红蓝绿'


def _load_removed():
    """下架空壳站名单（与抓取层/质检快照侧/九肖台账同一口径）：入账即剔除。"""
    try:
        return set(json.loads((ROOT / 'data' / 'removed-sites.json').read_text(encoding='utf-8')).get('sites', []))
    except Exception:
        return set()


REMOVED_SITES = _load_removed()


def _is_removed(canon, sk):
    if canon in REMOVED_SITES:
        return True
    return any(r.split(':', 1)[1] == sk for r in REMOVED_SITES if ':' in r)


def _parse_dt(s):
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.datetime.strptime(str(s), fmt)
        except ValueError:
            continue
    return None


def deadline_for(issue):
    """本期开奖时点（drawn_at）。开奖后生成的快照只归档，不进当期封存料/入账/改料比对。"""
    try:
        d = json.loads(DRAW_LATEST.read_text(encoding="utf-8"))
        m = d.get("macao") or {}
        if str(m.get("draw")) == str(issue):
            return _parse_dt(m.get("drawn_at"))
    except Exception:
        pass
    return None


def load(p):
    return load_json_safe(p, default={})


# ---- 开奖源 ----
draws = {}
for k, v in load(DRAW).items():
    if not isinstance(v, dict):
        continue
    sp = v.get('special')
    if not sp:
        continue
    sp = int(sp)
    meta = {m['n']: m for m in v.get('meta', [])}
    plains = v.get('plains', [])
    plains_zod = [meta[n]['zodiac'] for n in plains if n in meta]
    sp_zod = meta[sp]['zodiac'] if sp in meta else v.get('special_zodiac')
    seven_list = []
    for z in plains_zod + [sp_zod]:
        if z and z not in seven_list:
            seven_list.append(z)
    draws[int(k)] = {
        'sp': sp, 'sp_zod': sp_zod,
        'seven': set(plains_zod) | {sp_zod},
        'seven_list': seven_list,
        'wave': meta[sp]['wave'] if sp in meta else None,
        'tail': sp % 10, 'head': sp // 10,
        'big': '大' if sp >= 25 else '小',
        'parity': '单' if sp % 2 else '双',
    }

# ---- 栏目提取：返回 (栏目名, picks, 原文) 或 None ----
def pick_pingte(cols):
    order = ['平特1肖', '平特一肖', '1肖加对应1码平特']
    for t in order:
        if re.search(r'\d期', t):
            continue
        cd = cols.get(t)
        if cd and cd.get('value'):
            z = [c for c in cd['value'] if c in ZOD]
            if len(z) == 1:
                return (t, z, cd['value'])
    return None


def pick_wave(cols):
    cd = cols.get('2波中特')
    if cd and cd.get('value'):
        w = [c for c in cd['value'] if c in WAVE]
        if w:
            return ('2波中特', w, cd['value'])
    return None


def pick_tail(cols):
    cands = [(t, cd) for t, cd in cols.items()
             if '尾中特' in t and '平特' not in t and '头' not in t
             and '单双' not in t and '各4尾' not in t and '字数字' not in t
             and not re.search(r'\d期', t)]
    cands.sort(key=lambda x: 0 if re.fullmatch(r'\d尾中特', x[0]) else 1)
    for t, cd in cands:
        v = cd.get('value') or ''
        ds = sorted(set(c for c in v if c.isdigit()))
        if ds:
            return (t, ds, v)
    return None


def pick_head(cols):
    cands = [(t, cd) for t, cd in cols.items()
             if '头中特' in t and '尾' not in t and not re.search(r'\d期', t)]
    for t, cd in cands:
        v = cd.get('value') or ''
        ds = sorted(set(c for c in v if c.isdigit()))
        if ds:
            return (t, ds, v)
    return None


def pick_size(cols):
    # 只取纯「大小中特」，不混 2期/合数/半单双/大小肖/复合栏
    cd = cols.get('大小中特')
    if cd and cd.get('value'):
        v = [c for c in cd['value'] if c in '大小']
        if len(v) == 1:
            return ('大小中特', v, cd['value'])
    return None


def pick_parity(cols):
    # 只取纯「单双中特」，不混 2期/合数/半单双/单双肖/复合栏
    cd = cols.get('单双中特')
    if cd and cd.get('value'):
        v = [c for c in cd['value'] if c in '单双']
        if len(v) == 1:
            return ('单双中特', v, cd['value'])
    return None


PICKERS = {'pingte': pick_pingte, 'wave': pick_wave, 'tail': pick_tail, 'head': pick_head,
           'size': pick_size, 'parity': pick_parity}
DIM_TITLE = {'pingte': '平特一肖', 'wave': '波色', 'tail': '尾数', 'head': '头数',
             'size': '大小', 'parity': '单双'}


def site_of(rec, key):
    sk = str(rec.get('siteKey') or key.split('-')[-1])
    sys = rec.get('system') or key.split('-')[0]
    canon = f"{sys}:{sk}" if sys else sk
    return sk, sys, canon


def snap_pick(snap, dim):
    out = {}
    picker = PICKERS[dim]
    for key, rec in (snap.get('sites') or {}).items():
        pk = picker(rec.get('columns') or {})
        if not pk:
            continue
        sk, sys, canon = site_of(rec, key)
        out[canon] = {'system': sys, 'siteKey': sk, 'siteId': canon,
                      'column': pk[0], 'picks': pk[1], 'raw': pk[2]}
    return out


def find_snapshots(issue):
    """同期快照按 generated_at 真实时间排序；剔除残缺/跨午夜旧版；开奖后快照不参与入账。
    口径与基准 max_zodiac_ledger.find_snapshots 一致。"""
    fs = [f for f in glob.glob(os.path.join(SNAP, f'snapshot-{issue}-*.json'))
          if '-raw' not in os.path.basename(f) and 'raw77' not in os.path.basename(f)]
    dl = deadline_for(issue)
    loaded = []
    for f in fs:
        try:
            d = load(Path(f))
            ga = d.get('generated_at') or ''
            dt = _parse_dt(ga)
            if dl and dt and dt > dl:
                continue
            loaded.append((ga, os.path.basename(f), f, len(d.get('sites', {}))))
        except Exception:
            continue
    if not loaded:
        return (None, None)
    loaded.sort(key=lambda t: (t[0], t[1]))
    # 覆盖度门槛以当期站数最大值为基准（与 max_zodiac_ledger 一致）：不足最大值六成的
    # 早期残缺留底份剔除；旧中位数×0.8 口径会被多数残份拉低门槛，残份混入早晚版选取。
    max_n = max(x[3] for x in loaded)
    keep = max(1, int(max_n * 0.6))
    good = [x for x in loaded if x[3] >= keep] or loaded
    early = good[0][2]
    late = good[-1][2] if len(good) > 1 else None
    return (early, late)


def hit_of(dim, picks, dr):
    if dim == 'pingte':
        return picks[0] in dr['seven']
    if dim == 'wave':
        return dr['wave'] in picks
    if dim == 'tail':
        return str(dr['tail']) in picks
    if dim == 'head':
        return str(dr['head']) in picks
    if dim == 'size':
        return picks[0] == dr['big']
    if dim == 'parity':
        return picks[0] == dr['parity']
    return False


# ---- 历史库（仅平特1肖）----
sc = load(ROOT / 'data' / 'sites-current.json')
hist = {}  # hist[iss][sk] = {'picks':[z], 'raw':val}
for s in sc['sites']:
    h = (s.get('history') or {}).get('平特1肖') or {}
    for iss, val in h.items():
        z = [c for c in val if c in ZOD]
        if len(z) == 1:
            hist.setdefault(int(iss), {})[s['id']] = {'picks': z, 'raw': val, 'system': 'wanpz'}

# ---- 快照按期归集 ----
snap_issues = sorted({int(os.path.basename(f).split('-')[1])
                      for f in glob.glob(os.path.join(SNAP, 'snapshot-*.json'))
                      if os.path.basename(f).split('-')[1].isdigit()})

ledgers = {dim: {'updated_at': None, 'rule': '', 'periods': {}} for dim in PICKERS}

for iss, dr in draws.items():
    early_path, late_path = find_snapshots(iss)
    # 各维度分别取快照
    snap_data = {}
    if early_path:
        es = load(Path(early_path))
        ls = load(Path(late_path)) if late_path else None
        for dim in PICKERS:
            snap_data[dim] = (snap_pick(es, dim), snap_pick(ls, dim) if ls else {})

    for dim in PICKERS:
        stations = {}
        # 历史库仅平特
        if dim == 'pingte' and iss in hist:
            for sk, hrec in hist[iss].items():
                if _is_removed(None, sk):
                    continue
                stations[sk] = {'system': hrec['system'], 'siteKey': sk, 'siteId': sk,
                                'column': '平特1肖(历史库)',
                                'picks': hrec['picks'], 'raw': hrec['raw'],
                                'hit': hit_of(dim, hrec['picks'], dr),
                                'changed': False, 'latePicks': None}
        # 历史库段键为纯站号，快照段键为复合键；纯站号索引只用于把历史库
        # 遗留的纯站号旧键替换为快照复合键（#381）。同站号跨体系的真双站
        # （如 wanpz-h8:4906 / wanpz-h9:4906）必须各自独立成键，禁止按纯站号
        # 互相覆盖，否则残留先入键、后入记录字段造成键/system/siteId 撕裂（#404）。
        hist_pure = {k.split(':', 1)[-1]: k for k in stations if ':' not in k}
        seen_complex = {k for k in stations if ':' in k}
        # 快照覆盖/补充
        if early_path:
            ep, lp = snap_data[dim]
            for ck in set(ep) | set(lp):
                e = ep.get(ck); l = lp.get(ck)
                rec = l or e
                if _is_removed(ck, rec.get('siteKey', '')):
                    continue
                sk = rec.get('siteKey') or ck.split(':')[-1]
                changed = bool(e and l and e['picks'] != l['picks'])
                entry = {
                    'system': rec['system'], 'siteKey': sk, 'siteId': ck,
                    'column': rec['column'],
                    'picks': rec['picks'], 'raw': rec['raw'],
                    'hit': hit_of(dim, rec['picks'], dr),
                    'changed': changed,
                    'latePicks': l['picks'] if changed else None,
                }
                if ck in seen_complex:
                    # 同复合键覆盖（晚版/重跑），键与记录始终同源
                    stations[ck] = entry
                elif sk in hist_pure:
                    # 仅替换历史库遗留的纯站号旧键
                    oldk = hist_pure[sk]
                    del stations[oldk]
                    stations[ck] = entry
                    hist_pure.pop(sk, None)
                else:
                    stations[ck] = entry
                seen_complex.add(ck)
        if stations:
            ledgers[dim]['periods'][str(iss)] = {
                'specialNum': dr['sp'], 'actual': dr['sp_zod'],
                'actualWave': dr['wave'], 'actualTail': dr['tail'], 'actualHead': dr['head'],
                'actualSize': dr['big'], 'actualParity': dr['parity'],
                'actualSet': dr['seven_list'] if dim == 'pingte' else None,
                'hasSnapshot': early_path is not None,
                'source': 'snapshot' if early_path else 'history',
                'stations': stations,
            }

rules = {
    'pingte': '平特一肖：推肖落在当期 6 平码生肖 ∪ 特肖（七肖）内记「中」；只取单肖栏，多肖/成语诗句/杀平栏不计。',
    'wave': '波色：特码波色落在站推双色内记「中」；取「2波中特」栏。',
    'tail': '尾数：特码个位落在站推尾数集合内记「中」；取纯数字尾栏，单双/复合尾栏不计。',
    'head': '头数：特码头位落在站推头数集合内记「中」；取纯数字头栏。',
    'size': '大小：特码 25-49 记「大」、1-24 记「小」；只取纯「大小中特」栏，不混 2期/合数/大小肖/复合栏。',
    'parity': '单双：特码奇数为「单」、偶数为「双」；只取纯「单双中特」栏，不混 2期/合数/半单双/单双肖/复合栏。',
}
out_files = {'pingte': 'pingte-ledger.json', 'wave': 'wave-ledger.json',
             'tail': 'tail-ledger.json', 'head': 'head-ledger.json',
             'size': 'size-ledger.json', 'parity': 'parity-ledger.json'}

latest_at = ''
for f in glob.glob(os.path.join(SNAP, 'snapshot-*.json')):
    try:
        latest_at = max(latest_at, load(Path(f)).get('generated_at') or '')
    except Exception:
        pass

for dim, fn in out_files.items():
    ledgers[dim]['updated_at'] = latest_at
    ledgers[dim]['rule'] = rules[dim]
    atomic_write_json(str(ROOT / 'data' / fn), ledgers[dim],
                      indent=2, separators=(',', ':'))
    ps = ledgers[dim]['periods']
    line = []
    for i in sorted(ps, key=int)[-4:]:
        st = ps[i].get('stations')
        if isinstance(st, dict):
            hit = sum(1 for r in st.values() if r.get('hit'))
            line.append(f"{i}:站{len(st)}/中{hit}")
        elif isinstance(st, int):
            # 旧结构波色期段：stations 存站次计数（整数），无逐站记录，不逐站算命中。
            line.append(f"{i}:站{st}")
        else:
            line.append(f"{i}:站0")
    print(f"{DIM_TITLE[dim]} {len(ps)} 期  " + '  '.join(line))
