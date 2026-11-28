#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从杀三肖台账复算每期「各肖被杀票数」排行，按期累积落盘。

口径：
- 杀肖票数＝当期把该肖列入本站杀三肖的站点数；排行按票数降序（同票按生肖固定序）。
- specialKilled＝特肖出现在多少个站的杀肖名单内（即这些站杀错了特肖）。
- 累计 total：每肖累计被杀站次、特肖累计被杀期次，供后续看高杀票肖的开出率。

产出: data/kill-rank-stats.json
口径：站池两档（100 基线＝core 原始站；194 全量＝全部站），各档独立聚合票榜与特肖名次；0 票肖未上榜、不记名次。
"""
import json, os, datetime
from collections import Counter

ROOT = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.path.join(ROOT, "data", "kill3-ledger.json")
DIR_PATH = os.path.join(ROOT, "data", "site-directory.json")
OUT = os.path.join(ROOT, "data", "kill-rank-stats.json")
ZOD = "鼠牛虎兔龙蛇马羊猴鸡狗猪"
ZIDX = {z: i for i, z in enumerate(ZOD)}
TKS = ["100", "194"]

DIR_BY_ID = {}


def load_directory():
    if not os.path.exists(DIR_PATH):
        return
    for s in json.load(open(DIR_PATH, encoding="utf-8")).get("sites", []):
        DIR_BY_ID[s["siteId"]] = s


def allowed(rec, tk):
    """194 全量放行；100 基线仅 core。目录缺记录默认放行。"""
    if tk == "194":
        return True
    d = DIR_BY_ID.get(rec.get("siteId"))
    if d is None:
        return True
    return d.get("tier") == "core"


def rank_of(votes):
    # 仅列有票肖；0 票肖未上榜
    return sorted({z: n for z, n in votes.items() if n > 0}.items(),
                  key=lambda kv: (-kv[1], ZIDX[kv[0]]))


def rank_pos(votes, actual):
    """特肖在本档票榜的 1-based 名次；0 票/未上榜返回 None。"""
    if not actual:
        return None
    order = [z for z, _ in rank_of(votes)]
    return order.index(actual) + 1 if actual in order else None


def main():
    load_directory()
    with open(LEDGER, encoding="utf-8") as f:
        ledger = json.load(f)

    periods = {}
    tot_votes = {tk: Counter() for tk in TKS}
    open_count = Counter()
    special_killed_times = {tk: 0 for tk in TKS}
    n_periods = 0
    pos_all = {tk: [] for tk in TKS}
    pos_cred = {tk: [] for tk in TKS}

    def seg_of(pos):
        if pos <= 3:
            return "p1_3"
        if pos <= 6:
            return "p4_6"
        if pos <= 9:
            return "p7_9"
        return "p10_12"

    for issue in sorted(ledger.get("periods", {}).keys(), key=int):
        per = ledger["periods"][issue]
        actual = per.get("actual")
        votes = {tk: Counter() for tk in TKS}
        sites = {tk: 0 for tk in TKS}
        special_killed = {tk: 0 for tk in TKS}
        early_votes = Counter()
        early_sites = 0
        early_sk = 0
        for r in per.get("stations", {}).values():
            if r.get("status") != "有三肖" or not r.get("zodiacs"):
                continue
            zs = r["zodiacs"]
            for tk in TKS:
                if not allowed(r, tk):
                    continue
                votes[tk].update(zs)
                sites[tk] += 1
                if actual and actual in zs:
                    special_killed[tk] += 1
            # 早版对照：仅作前后展示，不进累计票次/名次/开出率，也不参与中错成绩判定
            ez = r.get("earlyZodiacs")
            if ez:
                early_sites += 1
                early_votes.update(ez)
                if actual and actual in ez:
                    early_sk += 1
        rank_by_tier = {tk: [{"z": z, "kill": n} for z, n in rank_of(votes[tk])] for tk in TKS}
        rank_early = rank_of(early_votes) if early_sites else []
        periods[issue] = {
            "actual": actual,
            "sites": sites["194"],
            "specialKilled": special_killed["194"],
            "hasSnapshot": bool(per.get("hasSnapshot", False)),
            "rank": rank_by_tier["194"],
            "rankByTier": rank_by_tier,
            "sitesByTier": sites,
            "specialKilledByTier": special_killed,
            "rankEarly": [{"z": z, "kill": n} for z, n in rank_early],
            "sitesEarly": early_sites,
            "specialKilledEarly": early_sk,
            "hasEarly": early_sites > 0,
        }
        for tk in TKS:
            tot_votes[tk].update(votes[tk])
            special_killed_times[tk] += special_killed[tk]
            pos = rank_pos(votes[tk], actual)
            if pos is not None:
                pos_all[tk].append(pos)
                if per.get("hasSnapshot", False):
                    pos_cred[tk].append(pos)
        if actual:
            open_count[actual] += 1
        n_periods += 1

    def pack_pos(positions):
        seg = Counter(seg_of(p) for p in positions)
        return {
            "n": len(positions),
            "positions": positions,
            "seg": {k: seg.get(k, 0) for k in ("p1_3", "p4_6", "p7_9", "p10_12")},
        }

    out = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tiers": [{"key": tk, "name": "基线" if tk == "100" else "全量"} for tk in TKS],
        "rule": "杀肖票数＝当期把该肖列入杀三肖的站点数；排行按票数降序，仅列有票肖（0票未上榜）；specialKilled＝特肖被多少站杀掉（杀错）；specialRank 记特肖在当期被杀排行中的名次，0票记未上榜、不计名次，cred 仅含有本地快照、记录较全的期；各站池档位（100 基线 core / 194 全量）独立聚合；rankEarly/sitesEarly 为早版对照口径，仅展示前后差异，不进累计票次/名次/开出率，不参与中错成绩判定",
        "periods": periods,
        "total": {
            "periods": n_periods,
            "killVotes": {tk: {z: tot_votes[tk].get(z, 0) for z in ZOD} for tk in TKS},
            "openCount": {z: open_count.get(z, 0) for z in ZOD},
            "specialKilledTimes": special_killed_times,
            "specialRank": {tk: {"all": pack_pos(pos_all[tk]), "cred": pack_pos(pos_cred[tk])} for tk in TKS},
        },
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    top = rank_of(tot_votes["194"])[:3]
    print(f"kill-rank-stats: {n_periods} 期, 累计被杀票次(194) {sum(tot_votes['194'].values())}, "
          f"特肖被杀(194) {special_killed_times['194']} 站次; 累计被杀最多: {top}")
    for tk in TKS:
        sr = out["total"]["specialRank"][tk]
        print(f"  档 {tk}: 上榜 {sr['all']['n']} 期, cred {sr['cred']['n']} 期")


if __name__ == "__main__":
    main()
