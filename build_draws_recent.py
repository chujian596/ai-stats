#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本地完整开奖源 ../4901988-draws.json 生成最近 30 期公开开奖记录 data/draws-recent.json。

每期列出 6 个平码 + 1 个特码，每号带号码 / 生肖 / 波色（取自开奖源 meta），
特码单独标出。按期号倒序（最新在前），供 draws.html 直接展示。
样本与开奖源一致；缺 meta 的早期号生肖 / 波色留空，不臆造。
"""
import json, os, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
DRAW = PARENT / '4901988-draws.json'
OUT = ROOT / 'data' / 'draws-recent.json'
RECENT_N = 30


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def _comp(draws, k):
    """期号排序键：优先 full_issue 复合号（年×1000+期），跨年新期不再被纯号挤掉；缺失回退纯号。"""
    fi = draws.get(k, {}).get('full_issue')
    return int(fi) if str(fi).isdigit() else int(k)


def main():
    draws = load(DRAW)
    issues_keys = [k for k in draws.keys() if str(k).isdigit()]
    issues_keys.sort(key=lambda k: _comp(draws, k))
    recent = issues_keys[-RECENT_N:]

    periods = []
    latest_at = ''
    for iss in reversed(recent):
        v = draws[iss]
        meta = {m['n']: m for m in v.get('meta', [])}
        plains = v.get('plains') or []
        sp = v.get('special')
        fetched = v.get('fetched_at') or ''
        latest_at = max(latest_at, fetched)
        # 开奖日期：优先官方开奖日 draw_date；早期无该字段时回退入账时间日期部分；都缺则留空，不臆造。
        draw_date = v.get('draw_date') or (fetched[:10] if len(fetched) >= 10 else '')

        def cell(n, is_special):
            m = meta.get(n, {})
            return {
                'n': n,
                'zodiac': m.get('zodiac') or v.get('special_zodiac') if is_special else m.get('zodiac'),
                'wave': m.get('wave'),
                'special': is_special,
            }

        numbers = [cell(n, False) for n in plains]
        if sp is not None:
            numbers.append(cell(sp, True))
        sp_meta = meta.get(sp, {})
        periods.append({
            'issue': int(iss),
            'special': sp,
            'specialZodiac': sp_meta.get('zodiac') or v.get('special_zodiac'),
            'specialWave': sp_meta.get('wave'),
            'plains': plains,
            'date': draw_date,
            'numbers': numbers,
        })

    out = {
        'updated_at': latest_at or datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'rule': '号码按开奖顺序：前 6 个平码 + 末位特码；波色 / 生肖取自开奖源 meta，特码已标出。',
        'count': len(periods),
        'periods': periods,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print(f'draws-recent.json: {len(periods)} 期 ({recent[0]}~{recent[-1]}) updated={out["updated_at"]}')


if __name__ == '__main__':
    main()
