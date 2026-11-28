#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从九肖台账复算「特肖在推荐名单各位置」的命中分布，累积落盘。

口径：
- 分母＝每期有九肖栏目的站次；命中＝特肖落在该站九肖内。
- 位置＝特肖在站点九肖名单里的原序位置（第1位 … 第9位）；firstHit＝落在第1位（首肖）。
- 随机基准 1/9 ≈ 11.1%。

产出: data/zodiac-position-stats.json（供后续攒样本看首肖/各位置开出趋势）
站池两档：100 基线(core) / 194 全量，各档独立聚合首肖票榜与特肖名次；0 票未上榜。
"""
import json, os, datetime
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(ROOT, "data", "max-zodiac-ledger.json")
DIR_PATH = os.path.join(ROOT, "data", "site-directory.json")
OUT = os.path.join(ROOT, "data", "zodiac-position-stats.json")
Z = "鼠牛虎兔龙蛇马羊猴鸡狗猪"
TKS = ["100", "194"]

DIR_BY_ID = {}


def load_directory():
    if not os.path.exists(DIR_PATH):
        return
    for s in json.load(open(DIR_PATH, encoding="utf-8")).get("sites", []):
        DIR_BY_ID[s["siteId"]] = s


def allowed(rec, tk):
    if tk == "194":
        return True
    d = DIR_BY_ID.get(rec.get("siteId"))
    if d is None:
        return True
    return d.get("tier") == "core"


def empty_pos():
    return [0] * 9


def seg_of(pos):
    if pos <= 3:
        return "p1_3"
    if pos <= 6:
        return "p4_6"
    if pos <= 9:
        return "p7_9"
    return "p10_12"


def main():
    load_directory()
    with open(LEDGER, encoding="utf-8") as f:
        ledger = json.load(f)

    periods = {}
    tot = {"elig": 0, "hit": 0, "first": 0, "pos": empty_pos()}
    fr_pos = {tk: [] for tk in TKS}

    for issue in sorted(ledger.get("periods", {}).keys(), key=int):
        per = ledger["periods"][issue]
        actual = per.get("actual")
        elig = hit = first = 0
        pos = empty_pos()
        fv = {tk: Counter() for tk in TKS}
        for r in per.get("stations", {}).values():
            if r.get("status") != "有九肖" or not r.get("zodiacs"):
                continue
            elig += 1
            zs = r["zodiacs"]
            for tk in TKS:
                if allowed(r, tk):
                    fv[tk][zs[0]] += 1
            if actual in zs:
                hit += 1
                idx = zs.index(actual)
                if 0 <= idx < 9:
                    pos[idx] += 1
                if idx == 0:
                    first += 1
        fr = {}
        for tk in TKS:
            order = [z for z, _ in fv[tk].most_common()]
            fr[tk] = order.index(actual) + 1 if actual in order else None
            if fr[tk] is not None:
                fr_pos[tk].append(fr[tk])
        periods[issue] = {
            "actual": actual,
            "elig": elig,
            "hit": hit,
            "firstHit": first,
            "pos": pos,
            "firstRank": fr["194"],
            "firstRankByTier": fr,
        }
        tot["elig"] += elig
        tot["hit"] += hit
        tot["first"] += first
        for i in range(9):
            tot["pos"][i] += pos[i]

    def pack(positions):
        seg = Counter(seg_of(p) for p in positions)
        return {
            "n": len(positions),
            "positions": positions,
            "seg": {k: seg.get(k, 0) for k in ("p1_3", "p4_6", "p7_9", "p10_12")},
        }

    tot["firstRank"] = {tk: pack(fr_pos[tk]) for tk in TKS}

    out = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "baseline": round(1 / 9, 4),
        "rule": "位置＝特肖在站点九肖名单原序中的位次；firstHit＝第1位(首肖)；firstRank＝特肖在跨站首肖票数排行中的名次，按站池两档(100 基线 core / 194 全量)独立聚合，0票未上榜；站点内位置/命中分母为全量有九肖站次",
        "periods": periods,
        "total": tot,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"position-stats: {len(periods)} 期, 推荐 {tot['elig']} 站次, 命中 {tot['hit']}, "
          f"首肖 {tot['first']} ({tot['first']/tot['elig']*100:.1f}%)")


if __name__ == "__main__":
    main()
