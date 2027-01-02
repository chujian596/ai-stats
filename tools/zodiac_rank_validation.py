#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
五维度生肖榜单期级聚合验证（口径乙）。
维度：九肖首位 / 全集九肖 / 六肖 / 七肖 / 杀三肖。
- 推荐端（首位/六/七/九）：每期把各站推荐聚合成 12 肖票数排名，出 Top1/Top3/Bottom3；
  命中 = 特肖进入对应推荐榜；Bottom3 规避 = 特肖不在最低三肖。
- 排除端（杀三）：counts 为被杀次数，Top3 = 被杀最多三肖；规避 = 特肖不在该榜。
榜单基线固定（12 肖等概）：Top1 1/12、Top3 3/12=25%、Bottom3 规避 9/12=75%，
与单站推几肖无关。样本不足 30 期只记录、不下结论。

双窗口：
- all    ：316 起全部台账期（legacy77 / core100 / added 分段标注站池口径）；
- frozen ：325 起，与人群冻结验证同窗对照。
只读现有台账，不改写任何中/错、票数与改料判定；不生成投注指令。
"""
import json, os, sys
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_engine import DATA, ZODIACS, wilson, rank_desc, top_set, zscores, norm_entropy

LEGACY_START = 316   # 台账最早期
FROZEN_START = 325   # 与 crowd-validation 冻结同窗
OUT = os.path.join(DATA, 'zodiac-rank-validation.json')

# slot: first=九肖第一位, set=整组 zodiacs
# direction: recommend=推荐端, exclude=排除端(杀三)
DIMENSIONS = {
    'first':  {'ledger': 'max-zodiac-ledger.json', 'slot': 'first', 'direction': 'recommend', 'label': '九肖首位', 'stationBaseline': 1/12},
    'nine':   {'ledger': 'max-zodiac-ledger.json', 'slot': 'set',   'direction': 'recommend', 'label': '全集九肖', 'stationBaseline': 9/12},
    'six':    {'ledger': 'six-zodiac-ledger.json',  'slot': 'set',   'direction': 'recommend', 'label': '六肖',     'stationBaseline': 6/12},
    'seven':  {'ledger': 'seven-zodiac-ledger.json', 'slot': 'set',   'direction': 'recommend', 'label': '七肖',     'stationBaseline': 7/12},
    'kill3':  {'ledger': 'kill3-ledger.json',       'slot': 'set',   'direction': 'exclude',  'label': '杀三肖',   'stationBaseline': 9/12},
}


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def actual_from_history(period):
    h = load_json(os.path.join(DATA, 'official-history.json'))
    if h is None:
        h = load_json(os.path.join(os.path.dirname(DATA), 'official-history.json'))
    if h and str(period) in h:
        return h[str(period)].get('specialZod')
    return None


def cohort_of(period):
    if period <= 324:
        return 'legacy77'
    if period <= 326:
        return 'core100'
    return 'added'


def collect_period(ledger, slot, period, actual):
    """返回 (counts, n_sites, station_hit, station_miss)。
    首位站次命中按 z[0]==actual 判定；其余维度按台账 hit 字段。"""
    per = ledger.get('periods', {}).get(str(period), {})
    counts = defaultdict(int)
    n_sites = 0
    station_hit = station_miss = 0
    for rec in per.get('stations', {}).values():
        z = rec.get('zodiacs') or []
        if slot == 'first':
            if len(z) == 9:
                n_sites += 1
                if z[0] in ZODIACS:
                    counts[z[0]] += 1
                if actual:
                    station_hit += bool(z[0] == actual)
                else:
                    station_miss += 1
        else:
            if z:
                n_sites += 1
                for x in z:
                    if x in ZODIACS:
                        counts[x] += 1
                if rec.get('hit') is not None:
                    station_hit += bool(rec.get('hit'))
                else:
                    station_miss += 1
    return counts, n_sites, station_hit, station_miss


def rank_counts(counts):
    return sorted(ZODIACS, key=lambda z: (-counts.get(z, 0), ZODIACS.index(z)))


def summarize(hits, n, baseline):
    lo, hi = wilson(hits, n)
    return {
        'hits': hits,
        'n': n,
        'rate': round(hits / n, 4) if n else None,
        'baseline': round(baseline, 4),
        'ci': [round(lo, 4), round(hi, 4)] if lo is not None else [None, None],
    }


def window_summary(cfg, rows, station):
    n = len(rows)
    status = 'COLLECTING·样本不足30期，只记录不下结论' if n < 30 else 'REVIEW'
    sl = {**station, 'rate': round(station['hit'] / station['sites'], 4) if station['sites'] else None}
    out = {'nPeriods': n, 'status': status, 'stationLevel': sl}
    if cfg['direction'] == 'recommend':
        out['top1'] = summarize(sum(1 for r in rows if r['top1Hit']), n, 1/12)
        out['top3'] = summarize(sum(1 for r in rows if r['top3Hit']), n, 0.25)
        out['bottom3Avoid'] = summarize(sum(1 for r in rows if r['bottom3Avoid']), n, 0.75)
    else:
        out['top3Avoid'] = summarize(sum(1 for r in rows if r['top3Avoid']), n, 0.75)
        out['top1Avoid'] = summarize(sum(1 for r in rows if r['top1Avoid']), n, 11/12)
        out['bottom3Hit'] = summarize(sum(1 for r in rows if r['bottom3Hit']), n, 0.25)
    return out


def main():
    ledgers = {k: load_json(os.path.join(DATA, v['ledger'])) for k, v in DIMENSIONS.items()}
    period_set = set()
    for led in ledgers.values():
        if led:
            period_set |= {int(p) for p in led.get('periods', {}) if int(p) >= LEGACY_START}
    periods = sorted(period_set)

    detail = {k: [] for k in DIMENSIONS}
    # 站次累计分窗口
    station = {k: {'all': {'sites': 0, 'hit': 0, 'miss': 0},
                   'frozen': {'sites': 0, 'hit': 0, 'miss': 0}} for k in DIMENSIONS}

    for period in periods:
        actual = None
        for led in ledgers.values():
            if led and led.get('periods', {}).get(str(period), {}).get('actual'):
                actual = led['periods'][str(period)]['actual']
                break
        if not actual:
            actual = actual_from_history(period)
        if not actual:
            continue
        in_frozen = period >= FROZEN_START

        for k, cfg in DIMENSIONS.items():
            led = ledgers[k]
            if not led:
                continue
            counts, n_sites, sh, sm = collect_period(led, cfg['slot'], period, actual)
            for w in ('all', 'frozen'):
                if w == 'frozen' and not in_frozen:
                    continue
                station[k][w]['sites'] += n_sites
                station[k][w]['hit'] += sh
                station[k][w]['miss'] += sm
            if n_sites == 0:
                continue
            ordered = rank_counts(counts)
            top1 = ordered[0]
            top3 = ordered[:3]
            bottom3 = ordered[-3:]
            row = {
                'period': period,
                'cohort': cohort_of(period),
                'actual': actual,
                'nSites': n_sites,
                'ordered': ordered,
                'top1': top1,
                'top3': top3,
                'bottom3': bottom3,
                'counts': {z: counts.get(z, 0) for z in ZODIACS},
            }
            if cfg['direction'] == 'recommend':
                row['top1Hit'] = actual == top1
                row['top3Hit'] = actual in top3
                row['bottom3Avoid'] = actual not in bottom3
            else:
                row['top3Avoid'] = actual not in top3
                row['top1Avoid'] = actual != top1
                row['bottom3Hit'] = actual in bottom3
            detail[k].append(row)

    summary = {}
    for k, cfg in DIMENSIONS.items():
        rows = detail[k]
        rows_frozen = [r for r in rows if r['period'] >= FROZEN_START]
        summary[k] = {
            'label': cfg['label'],
            'direction': cfg['direction'],
            'stationBaseline': round(cfg['stationBaseline'], 4),
            'all': window_summary(cfg, rows, station[k]['all']),
            'frozen': window_summary(cfg, rows_frozen, station[k]['frozen']),
        }

    doc = {
        'schema': 'zodiac-rank-validation/v1',
        'generatedAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'legacyStart': LEGACY_START,
        'frozenStart': FROZEN_START,
        'note': '榜单基线固定（12肖等概）：Top1 8.33%、Top3 25%、Bottom3规避 75%；与单站推几肖无关。站次基线另注。各维度独立统计，不混口径；样本不足不下结论。all=316起全量（分段站池口径），frozen=325起与人群冻结同窗。',
        'dimensions': summary,
        'periodDetail': detail,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    print(f'RANK_VALIDATION_OK periods={periods[0]}-{periods[-1]} all={len(periods)} frozen={len([p for p in periods if p >= FROZEN_START])}')
    for k, s in summary.items():
        print(f"\n[{s['label']}] ({s['direction']})")
        for wlabel, wkey in [('全量 all', 'all'), ('冻结 frozen', 'frozen')]:
            w = s[wkey]
            print(f"  -- {wlabel} 期数 {w['nPeriods']}")
            if s['direction'] == 'recommend':
                for fld, name in [('top1', 'Top1命中'), ('top3', 'Top3命中'), ('bottom3Avoid', 'Bottom3规避')]:
                    x = w[fld]
                    rv = f"{x['rate']*100:.1f}%" if x['rate'] is not None else "待定"
                    print(f"     {name}: {x['hits']}/{x['n']} = {rv} 基线 {x['baseline']*100:.1f}% CI {x['ci']}")
            else:
                for fld, name in [('top3Avoid', '躲开被杀最多三肖'), ('top1Avoid', '躲开被杀最多一肖'), ('bottom3Hit', '开在被杀最少三肖')]:
                    x = w[fld]
                    rv = f"{x['rate']*100:.1f}%" if x['rate'] is not None else "待定"
                    print(f"     {name}: {x['hits']}/{x['n']} = {rv} 基线 {x['baseline']*100:.1f}% CI {x['ci']}")
            sl = w['stationLevel']
            print(f"     站次口径: {sl['hit']}/{sl['sites']} = {sl['rate']*100 if sl['rate'] is not None else 0:.1f}% 站次基线 {s['stationBaseline']*100:.1f}%")


if __name__ == '__main__':
    main()
