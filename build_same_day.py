#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 data/draws-same-day.json —— 按开奖日（MM-DD）分组的"往年今日"历史开奖记录。

口径（与家族库 / 公开 CSV 复盘一致）：
- 明细以公开开奖 CSV 为主源（date / 六平码 / 特码 / 特肖 / 特波齐全）；家族库仅逐期核对特码，
  全量核对一致（家族缺 2020 年部分期，CSV 补）；若个别期家族库特码与 CSV 不一致，以家族库为准并在记录标 fam:true。
- 特码大小：≥25 为大，<25 为小；单双按特码奇偶；尾数取特码末位。
- 只做历史同日罗列与描述性统计，不做预测；缺 meta 的字段留空，不臆造。
"""
import json, csv, datetime
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
OUT = ROOT / 'data' / 'draws-same-day.json'

WAVE = {'red': '红', 'green': '绿', 'blue': '蓝'}
CSV_CANDIDATES = [
    Path('/home/user/Doubao/chats/38453469250470402/macau.csv'),
    PARENT.parent / '38453469250470402' / 'macau.csv',
]
FAM_CANDIDATES = [PARENT / 'history_data.json', ROOT / 'history_data.json']


def first_existing(cands):
    for c in cands:
        if c.exists():
            return c
    return None


def load_family():
    p = first_existing(FAM_CANDIDATES)
    if not p:
        return {}
    data = json.loads(p.read_text(encoding='utf-8'))
    return {(r['year'], r['period']): r.get('te') for r in data}


def main():
    csv_p = first_existing(CSV_CANDIDATES)
    if not csv_p:
        print('draws-same-day.json: macau.csv 未找到，跳过本轮（保留旧 JSON）')
        return
    fam = load_family()

    days = {}
    mism = []
    with open(csv_p, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            date = (r.get('date') or '').strip()
            if not date or len(date) < 10:
                continue
            try:
                year = int(r['issue'][:4]); period = int(r['issue'][4:])
            except (ValueError, KeyError):
                continue
            plains = [int(r['n%d' % i]) for i in range(1, 7)]
            special = int(r['special'])
            fam_te = fam.get((year, period))
            fam_flag = False
            if fam_te is not None and fam_te != special:
                special = fam_te
                fam_flag = True
                mism.append((year, period, fam_te, special))

            sp_wave = WAVE.get(r.get('w_special'), '')
            rec = {
                'year': year,
                'issue': str(period).zfill(3),
                'date': date,
                'plains': plains,
                'special': special,
                'specialZodiac': r.get('z_special') or '',
                'specialWave': sp_wave,
                'size': '大' if special >= 25 else '小',
                'parity': '单' if special % 2 else '双',
                'tail': str(special)[-1],
            }
            if fam_flag:
                rec['fam'] = True
            key = date[5:]  # MM-DD
            days.setdefault(key, []).append(rec)

    # 汇总每个同日
    out_days = {}
    for key, recs in days.items():
        recs.sort(key=lambda x: x['date'])
        specials = [x['special'] for x in recs]
        summary = {
            'count': len(recs),
            'waves': dict(Counter(x['specialWave'] for x in recs if x['specialWave'])),
            'size': dict(Counter(x['size'] for x in recs)),
            'parity': dict(Counter(x['parity'] for x in recs)),
            'tails': dict(Counter(x['tail'] for x in recs)),
            'zodiac': dict(Counter(x['specialZodiac'] for x in recs if x['specialZodiac'])),
            'sum': sum(specials),
            'avg': round(sum(specials) / len(specials), 1) if specials else 0,
            'specialList': specials,
        }
        out_days[key] = {'records': recs, 'summary': summary}

    out = {
        'generated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'rule': '号码=前 6 个平码 + 末位特码；波色 / 生肖取自开奖源；特码 ≥25 为大、<25 为小；历史同日统计，不构成预测。',
        'source': '明细取自公开开奖 CSV；家族库逐期核对特码一致；不一致以家族库为准并标 fam。',
        'days': out_days,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'draws-same-day.json: {len(out_days)} 个同日 · {sum(len(v["records"]) for v in out_days.values())} 期'
          f' · 家族特码不一致 {len(mism)} 期')
    if mism:
        print('不一致明细:', mism[:10])


if __name__ == '__main__':
    main()
