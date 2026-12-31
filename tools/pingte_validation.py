#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""论坛平特料回测：按每期论坛平特帖票数排 1-12 榜，标注开出七肖落位。

口径（2027-01-01 起去掉 Top1/Top3/Top5 命中与随机基线，改为纯 1-12 榜单落位）：
- 数据来源 data/pingte-{期}.json（论坛 API 帖子分类为 pingte 的条目，rec 为各肖帖数排序）。
- 与 192 站站次平特台账是两套票，不相加、不混算。
- 开出 = 当期 6 平码生肖 ∪ 特肖（七肖集合，去重后 k 个肖）；榜 1-12 位上哪些肖属于七肖，直接高亮落位。
- 不做 TopN 命中判定、不设随机基线、不给跑赢/偏弱结论；七肖成员落在各名次位置的次数只作计数描述。
- 样本 <30 待定；<45 REVIEW；≥45 HARD_REVIEW。历史不回填。
- oldSpecial 段保留旧口径（特肖单肖 TopN）结果对照，不并入当前口径结论。
只读公开推荐数据；不接订单、资金、上家。
"""
import json, os, re, sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_engine import DATA, ZODIACS

STATE_PATH = os.path.join(DATA, 'pingte-validation.json')
OLD_SPECIAL_PATH = os.path.join(DATA, 'pingte-validation-oldspecial.json')
DRAW_MAIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         '..', '4901988-draws.json')
START = 325  # 与论坛共识榜口径一致：316–324 为探索样本，不入回测；历史不回填。

# 名次段：第1位 / 第2–3位 / 第4–6位 / 第7–9位 / 第10–12位（12 肖内部，仅分段计数用）
RANK_BANDS = [('第1位', 1, 1), ('第2–3位', 2, 3), ('第4–6位', 4, 6),
              ('第7–9位', 7, 9), ('第10–12位', 10, 12)]


def load(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def save(obj):
    os.makedirs(DATA, exist_ok=True)
    with open(STATE_PATH, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def _read_main_draws():
    try:
        with open(os.path.normpath(DRAW_MAIN), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def seven_of(period):
    """返回 (seven_set, sp_zod, sp_num, k)；主库优先，draws-recent 兜底。"""
    main = _read_main_draws()
    v = main.get(str(period)) or {}
    meta = {m['n']: m for m in v.get('meta', [])}
    plains = v.get('plains') or []
    sp = v.get('special')
    sp_zod = v.get('special_zodiac')
    if plains and meta:
        seven = {meta[n]['zodiac'] for n in plains if n in meta}
        if sp_zod:
            seven.add(sp_zod)
        if seven:
            return seven, sp_zod, sp, len(seven)
    # 兜底：draws-recent.json（numbers 带 zodiac）
    try:
        dr = load('draws-recent.json')
        for p in dr.get('periods', []):
            if int(p.get('issue', 0)) == int(period):
                seven = {n['zodiac'] for n in p.get('numbers', []) if not n.get('special')}
                sp_zod = p.get('specialZodiac')
                sp = p.get('special')
                if sp_zod:
                    seven.add(sp_zod)
                if seven:
                    return seven, sp_zod, sp, len(seven)
        return None, None, None, 0
    except Exception:
        return None, None, None, 0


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
    seven, sp_zod, sp_num, k = seven_of(period)
    if not seven:
        return None
    # 七肖成员在 1-12 榜内的名次（1 起始），按榜序
    positions = [i + 1 for i, z in enumerate(order) if z in seven]
    return {
        'period': int(period),
        'actual': sp_zod,            # 特肖，仅附注
        'specialNum': sp_num,
        'seven': sorted(seven, key=lambda z: ZODIACS.index(z) if z in ZODIACS else 99),
        'sevenK': k,
        'order': order,
        'positions': positions,
        'counts': {s: n for s, n in rec},
        'total': p.get('total', 0),
    }


def placement_stats(scores):
    """七肖落位纯计数：12 个位置各有多少期该位是七肖成员；分段计数。不设基线。"""
    n = len(scores)
    hist = [0] * 12
    for x in scores:
        for r in x['positions']:
            if 1 <= r <= 12:
                hist[r - 1] += 1
    bands = []
    for label, lo, hi in RANK_BANDS:
        hits = sum(c for c in hist[lo - 1:hi])
        bands.append({'label': label, 'hits': hits, 'n': n})
    return {'hist': hist, 'bands': bands, 'n': n}


def _old_special_section():
    """旧口径（特肖单肖 TopN）结果对照：从备份产物读取，只读不并入当前结论。"""
    try:
        old = json.load(open(OLD_SPECIAL_PATH, encoding='utf-8'))
        return {
            'note': '旧口径：只对特码单肖、按 Top1/3/5 判中并配单肖基线；已废弃，仅留对照。',
            'n': old.get('n'),
            'top1': old.get('top1'),
            'top3': old.get('top3'),
            'top5': old.get('top5'),
            'meanRank': old.get('meanRank'),
            'baselines': old.get('baselines'),
        }
    except Exception:
        return None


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

    doc = {
        'schema': 'pingte-validation/v3',
        'updatedAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'n': n,
        'lastPeriod': scores[-1]['period'] if scores else None,
        'status': 'COLLECTING' if n < 20 else ('REVIEW' if n < 45 else 'HARD_REVIEW'),
        'sampleNote': '样本不足 30 期只作参考；论坛帖平特票独立统计，不与站次平特台账相加。展示 1-12 票榜与开出七肖落位，不做 TopN 命中判定。',
        'caliber': 'seven-set-placement',
        'placement': placement_stats(scores),
        'perPeriod': scores,
        'oldSpecial': _old_special_section(),
    }
    save(doc)
    print(f'PINGTE_VALIDATION_OK n={n} last={doc["lastPeriod"]} 落位hist={placement_stats(scores)["hist"]}')
    return doc


if __name__ == '__main__':
    aggregate()
