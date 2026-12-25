#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""论坛平特料回测：按每期论坛平特帖票数排序，回检特码肖命中。

口径：
- 数据来源 data/pingte-{期}.json（论坛 API 帖子分类为 pingte 的条目，rec 为各肖帖数排序）。
- 与 192 站站次平特台账是两套票，不相加、不混算。
- 命中判定：实开特码肖落在平特票序 Top1 / Top3 / Top5；未开奖期不计入。
- 随机基线：Top1 1/12=8.33%，Top3 3/12=25%，Top5 5/12=41.7%。
- 样本 <30 待定；<45 REVIEW；≥45 HARD_REVIEW。历史不回填。
只读公开推荐数据；不接订单、资金、上家。
"""
import json, os, re, sys, glob
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_engine import DATA, ZODIACS, wilson

STATE_PATH = os.path.join(DATA, 'pingte-validation.json')
START = 325  # 与论坛共识榜口径一致：316–324 为探索样本，不入回测；历史不回填。

# 名次段：Top1 / Top2–3 / Top4–6 / Top7–9 / Top10–12（12 肖内部）
RANK_BANDS = [('Top1', 1, 1), ('Top2–3', 2, 3), ('Top4–6', 4, 6),
              ('Top7–9', 7, 9), ('Top10–12', 10, 12)]


def band_stats(scores):
    n = len(scores)
    ranks = [x['rank'] for x in scores if x.get('rank')]
    hist = [0] * 12
    for r in ranks:
        if 1 <= r <= 12:
            hist[r - 1] += 1
    bands = []
    for label, lo, hi in RANK_BANDS:
        hits = sum(1 for r in ranks if lo <= r <= hi)
        base = (hi - lo + 1) / 12
        bands.append({'label': label, 'hits': hits, 'n': n,
                      'rate': round(hits / n, 4) if n else None,
                      'baseline': round(base, 4)})
    return {'bands': bands, 'hist': hist, 'n': n}


def load(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def save(obj):
    os.makedirs(DATA, exist_ok=True)
    with open(STATE_PATH, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def actual_of(period):
    dr = load('draws-recent.json')
    for p in dr.get('periods', []):
        if int(p.get('issue', 0)) == int(period):
            return p.get('specialZodiac'), p.get('special')
    for f in ('max-zodiac-ledger.json', 'kill3-ledger.json'):
        d = load(f).get('periods', {}).get(str(period), {})
        if d.get('actual'):
            return d.get('actual'), d.get('specialNum')
    return None, None


def pingte_period_files():
    out = []
    for fn in os.listdir(DATA):
        m = re.fullmatch(r'pingte-(\d+)\.json', fn)
        if m:
            out.append(int(m.group(1)))
    return sorted(out)


def score_period(period):
    p = load(f'pingte-{period}.json')
    rec = sorted([(x['s'], int(x.get('n', 0))) for x in (p.get('rec') or [])],
                 key=lambda x: (-x[1], ZODIACS.index(x[0]) if x[0] in ZODIACS else 99))
    order = [s for s, _ in rec]
    actual, special = actual_of(period)
    if not actual:
        return None
    rank = order.index(actual) + 1 if actual in order else None
    return {
        'period': int(period),
        'actual': actual,
        'specialNum': special,
        'rank': rank,
        'top1Hit': rank == 1,
        'top3Hit': rank is not None and rank <= 3,
        'top5Hit': rank is not None and rank <= 5,
        'order': order,
        'counts': {s: n for s, n in rec},
        'total': p.get('total', 0),
    }


def aggregate():
    scores = []
    for per in pingte_period_files():
        if per < START:
            continue
        s = score_period(per)
        if s:
            scores.append(s)
    scores.sort(key=lambda x: x['period'])
    n = len(scores)
    h1 = sum(1 for x in scores if x['top1Hit'])
    h3 = sum(1 for x in scores if x['top3Hit'])
    h5 = sum(1 for x in scores if x['top5Hit'])
    ranks = [x['rank'] for x in scores if x['rank']]
    doc = {
        'schema': 'pingte-validation/v1',
        'updatedAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'n': n,
        'lastPeriod': scores[-1]['period'] if scores else None,
        'status': 'COLLECTING' if n < 20 else ('REVIEW' if n < 45 else 'HARD_REVIEW'),
        'sampleNote': '样本不足 30 期只作参考；论坛帖平特票独立统计，不与站次平特台账相加。',
        'baselines': {'top1': round(1 / 12, 4), 'top3': 3 / 12, 'top5': 5 / 12},
        'top1': {'hits': h1, 'rate': round(h1 / n, 4) if n else None, 'baseline': round(1 / 12, 4),
                 'ci': [round(x, 4) for x in wilson(h1, n)] if n else [None, None]},
        'top3': {'hits': h3, 'rate': round(h3 / n, 4) if n else None, 'baseline': 3 / 12,
                 'ci': [round(x, 4) for x in wilson(h3, n)] if n else [None, None]},
        'top5': {'hits': h5, 'rate': round(h5 / n, 4) if n else None, 'baseline': 5 / 12,
                 'ci': [round(x, 4) for x in wilson(h5, n)] if n else [None, None]},
        'meanRank': round(sum(ranks) / len(ranks), 3) if ranks else None,
        'rankBands': band_stats(scores),
        'perPeriod': scores,
    }
    save(doc)
    print(f'PINGTE_VALIDATION_OK n={n} top1={h1}/{n} top3={h3}/{n} top5={h5}/{n} meanRank={doc["meanRank"]}')
    return doc


if __name__ == '__main__':
    aggregate()
