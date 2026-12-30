#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规律分析聚合：在既有台账/开奖序列上，做位置峰值、共识分档、冷热遗漏、
改料方向、属性流转、号码结构等描述性统计，产出 data/analytics.json。

口径纪律（与既有系统一致）：
- 样本窗口 316 起（站池成型）；不足 30 期的板块标 tentative，只作描述、不下结论。
- 生肖/波色/大小/单双/头/尾 以本地主仓开奖库为准，并已与台账期级 actual 逐期对账一致。
- 大小 1–24 小 / 25–49 大；单双按奇偶；头=十位，尾=个位。
- 位置峰值复用 rank-position-stats.json 的共识票榜名次分布，不另造共识口径。
- 本脚本只做历史统计，不生成方向、不构成预测；不改任何既有命中率/权重口径。
"""
import json, os, math, statistics
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "analytics.json")
MAIN = os.path.join(os.path.dirname(ROOT), "4901988-draws.json")

ZOD = "鼠牛虎兔龙蛇马羊猴鸡狗猪"
MIN_ISSUE = 316
SAMPLE_MIN = 30


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    return json.load(open(path, encoding="utf-8"))


def issue_key(k):
    try:
        return int(k)
    except (TypeError, ValueError):
        return 0


# ---------- 1. 位置峰值（复用 rank-position-stats 共识榜名次分布） ----------
def position_block():
    rp = load_json(os.path.join(DATA, "rank-position-stats.json"))
    if not rp or not rp.get("boards"):
        return None
    boards = {}
    # 尾数全集为 0–9 共 10 个；既有位置统计 opts 遗留为 7，这里按真实选项数修正，避免名次条缺格。
    OPTS_FIX = {"tail": 10}
    for key, b in rp["boards"].items():
        s = b["tiers"]["194"]["summary"]
        dist = s.get("rankDist") or []
        denom = s.get("denom") or s.get("periods") or 0
        opts = OPTS_FIX.get(key, b.get("opts", 12))
        dist_n = [c for c in dist]
        peak = None
        if denom > 0 and any(dist_n):
            peak_i = max(range(len(dist_n)), key=lambda i: dist_n[i])
            peak = {
                "rank": peak_i + 1,
                "count": dist_n[peak_i],
                "pct": round(dist_n[peak_i] / denom * 100, 1),
            }
        # 逐名次占比（%），选项超出 opts 记 null
        dist_pct = [round(c / denom * 100, 1) if denom > 0 else None for c in dist_n]
        boards[key] = {
            "title": b["title"],
            "direction": b.get("direction"),
            "opts": opts,
            "periods": s.get("periods"),
            "denom": denom,
            "peak": peak,
            "rankDist": dist_n,
            "rankPct": dist_pct,
            "tentative": bool(s.get("tentative")),
        }
    return {"boards": boards,
            "note": "名次＝开出项在跨站共识票榜的 1-based 位置；峰值＝占比最高的名次。单肖榜按期数口径，平特按七肖位口径。"}


# ---------- 开奖序列 ----------
def draw_sequence():
    main = load_json(MAIN, {})
    seq = []
    for iss, rec in sorted(main.items(), key=lambda kv: issue_key(kv[0])):
        if issue_key(iss) < MIN_ISSUE:
            continue
        sp = rec.get("special")
        if sp is None:
            continue
        meta = {m["n"]: m for m in rec.get("meta", [])}
        sp_meta = meta.get(sp, {})
        seq.append({
            "issue": issue_key(iss),
            "special": sp,
            "zodiac": rec.get("special_zodiac") or sp_meta.get("zodiac"),
            "wave": sp_meta.get("wave"),
            "head": sp // 10,
            "tail": sp % 10,
            "size": "小" if sp <= 24 else "大",
            "parity": "单" if sp % 2 else "双",
        })
    return seq


# ---------- 2. 冷热 / 遗漏 ----------
def cold_hot(seq):
    n = len(seq)
    recent_n = min(20, n)
    recent = seq[-recent_n:]
    # 生肖全期 / 近期
    total_z = Counter(x["zodiac"] for x in seq if x["zodiac"])
    recent_z = Counter(x["zodiac"] for x in recent if x["zodiac"])
    # 当前遗漏：距最近一次开出的期数（未出则记当前样本长度）
    last_seen = {}
    for i, x in enumerate(seq):
        if x["zodiac"]:
            last_seen[x["zodiac"]] = i
    gaps = {z: (n - 1 - last_seen[z]) if z in last_seen else n for z in ZOD}
    # 最长连开段
    max_streak = {}
    for z in ZOD:
        run = mx = 0
        for x in seq:
            if x["zodiac"] == z:
                run += 1; mx = max(mx, run)
            else:
                run = 0
        max_streak[z] = mx
    zodiac = [{
        "z": z,
        "total": total_z.get(z, 0),
        "recent20": recent_z.get(z, 0),
        "currentGap": gaps[z],
        "maxStreak": max_streak[z],
    } for z in ZOD]
    zodiac.sort(key=lambda r: -r["total"])

    def dist(field):
        c = Counter(x[field] for x in seq if x[field] is not None)
        rc = Counter(x[field] for x in recent if x[field] is not None)
        keys = sorted(c.keys(), key=str)
        return {"total": {str(k): c[k] for k in keys},
                "recent20": {str(k): rc.get(k, 0) for k in keys}}

    return {
        "windowPeriods": n,
        "recentWindow": recent_n,
        "zodiac": zodiac,
        "wave": dist("wave"),
        "size": dist("size"),
        "parity": dist("parity"),
        "head": dist("head"),
        "tail": dist("tail"),
        "tentative": n < SAMPLE_MIN,
    }


# ---------- 3. 共识强度分档（高一致 / 分歧大） ----------
def consensus_split():
    cv = load_json(os.path.join(DATA, "crowd-validation.json"))
    if not cv or not cv.get("perPeriod"):
        return None
    pp = cv["perPeriod"]
    rows = []
    for x in pp:
        score = x.get("crowdScore")
        if not isinstance(score, dict) or not score:
            continue
        vals = list(score.values())
        spread = max(vals) - min(vals)          # 极差：越大越分歧
        sd = statistics.pstdev(vals)
        rows.append({"period": x["period"], "spread": spread, "sd": sd,
                     "top3": bool(x.get("top3Hit")), "top1": bool(x.get("top1Hit")),
                     "bot3": bool(x.get("bottom3Avoid"))})
    if len(rows) < SAMPLE_MIN:
        return {"n": len(rows), "tentative": True, "bands": [],
                "note": "共识样本不足 30 期，分档仅供参考。"}
    med = statistics.median([r["spread"] for r in rows])
    bands = {"high": [r for r in rows if r["spread"] >= med],
             "split": [r for r in rows if r["spread"] < med]}
    labels = {"high": "一致度高（票数集中）", "split": "分歧大（票数分散）"}

    def agg(rs):
        m = len(rs)
        if not m:
            return {"n": 0, "top3": None, "top1": None, "bot3": None}
        return {"n": m,
                "top3": round(sum(r["top3"] for r in rs) / m * 100, 1),
                "top1": round(sum(r["top1"] for r in rs) / m * 100, 1),
                "bot3": round(sum(r["bot3"] for r in rs) / m * 100, 1)}
    out_bands = [{"key": k, "label": labels[k], **agg(rs)} for k, rs in bands.items()]
    return {"n": len(rows), "medianSpread": round(med, 3),
            "bands": out_bands,
            "note": "按共识票极差（最高−最低）中位数分两档；样本 40 期，分档后每档约 20 期，命中率仅供趋势参考，不下结论。"}


# ---------- 4. 改料方向（加入肖 / 移出肖 命中对照） ----------
def change_direction():
    cl = load_json(os.path.join(DATA, "change-ledger.json"))
    entries = (cl or {}).get("entries") or []
    ledger = load_json(os.path.join(DATA, "max-zodiac-ledger.json"), {}).get("periods", {})
    by_actual = {issue_key(k): v.get("actual") for k, v in ledger.items()}
    agg = {"rec": {"added": 0, "addedHit": 0, "removed": 0, "removedHit": 0},
           "kill": {"added": 0, "addedHit": 0, "removed": 0, "removedHit": 0}}
    n_entries = 0
    for e in entries:
        iss = issue_key(e.get("period"))
        if iss < MIN_ISSUE:
            continue
        actual = by_actual.get(iss)
        if not actual:
            continue
        kind = e.get("kind") if e.get("kind") in ("rec", "kill") else "rec"
        before = set(e.get("beforeSet") or [])
        after = set(e.get("afterSet") or [])
        added = after - before
        removed = before - after
        a = agg[kind]
        n_entries += 1
        if added:
            a["added"] += 1
            if actual in added:
                a["addedHit"] += 1
        if removed:
            a["removed"] += 1
            if actual in removed:
                a["removedHit"] += 1
    def rate(h, d):
        return round(h / d * 100, 1) if d else None
    summary = {}
    for kind, a in agg.items():
        summary[kind] = {
            "addedSites": a["added"], "addedHitRate": rate(a["addedHit"], a["added"]),
            "removedSites": a["removed"], "removedHitRate": rate(a["removedHit"], a["removed"]),
        }
    return {"changeEntries": n_entries, "byKind": summary,
            "note": "加入＝晚版新增进名单的肖，移出＝晚版从名单删掉的肖；按站次聚合。杀三为反向口径，加入/移出语义与推榜相反，分开列示。样本不足只作描述。"}


# ---------- 5. 属性流转（相邻期 跟随 / 反转） ----------
def transition(seq):
    def flow(field):
        same = diff = n = 0
        for a, b in zip(seq, seq[1:]):
            if a[field] is None or b[field] is None:
                continue
            n += 1
            if a[field] == b[field]:
                same += 1
            else:
                diff += 1
        return {"n": n, "same": same, "diff": diff,
                "sameRate": round(same / n * 100, 1) if n else None}
    # 复号：上期肖本期再开
    rep = rep_n = 0
    for a, b in zip(seq, seq[1:]):
        if a["zodiac"] and b["zodiac"]:
            rep_n += 1
            if a["zodiac"] == b["zodiac"]:
                rep += 1
    return {
        "wave": flow("wave"), "size": flow("size"), "parity": flow("parity"),
        "head": flow("head"), "tail": flow("tail"),
        "repeatZodiac": {"n": rep_n, "repeat": rep,
                         "rate": round(rep / rep_n * 100, 1) if rep_n else None},
        "note": "相邻两期同一属性的跟随率（same）；复号＝上期特肖本期再开。随机基线：单属性 1/选项数，复号 1/12。"}


# ---------- 6. 号码结构 ----------
def number_structure(seq):
    intervals = {"1–12": 0, "13–24": 0, "25–36": 0, "37–49": 0}
    tail = Counter(); head = Counter(); consec = 0; consec_n = 0
    for x in seq:
        sp = x["special"]
        if sp <= 12: intervals["1–12"] += 1
        elif sp <= 24: intervals["13–24"] += 1
        elif sp <= 36: intervals["25–36"] += 1
        else: intervals["37–49"] += 1
        tail[x["tail"]] += 1
        head[x["head"]] += 1
    # 特码与上期特码同尾
    same_tail = 0
    for a, b in zip(seq, seq[1:]):
        if a["tail"] == b["tail"]:
            same_tail += 1
    n = len(seq)
    return {
        "interval": intervals,
        "tailDist": {str(k): tail[k] for k in sorted(tail)},
        "headDist": {str(k): head[k] for k in sorted(head)},
        "adjacentTailRepeat": {"n": n - 1, "repeat": same_tail,
                               "rate": round(same_tail / (n - 1) * 100, 1) if n > 1 else None},
        "note": "特码区间 / 头尾数分布；同尾重复＝相邻两期特码尾数相同。描述性统计，不预测。"}


# ---------- 7. 各维度整体成绩概览（复用 site-performance，不重复逐站排名） ----------
def dimension_overall():
    sp = load_json(os.path.join(DATA, "site-performance.json"))
    if not sp or not sp.get("dimensions"):
        return None
    out = []
    for k, d in sp["dimensions"].items():
        ov = d.get("overall") or {}
        out.append({
            "key": k, "label": d.get("label", k),
            "baseline": d.get("baseline"),
            "n": ov.get("n"), "hits": ov.get("hits"),
            "rate": round(ov["rate"] * 100, 1) if ov.get("rate") is not None else None,
        })
    return {"dimensions": out, "note": "站次口径整体命中率，宽榜天然偏高；逐站长期排名与置信区间见「逐站明细」。"}


# ---------- 8. 高票排除 / 未开结论（复用 engine 假设检验，现成结论） ----------
def exclusion_block():
    en = load_json(os.path.join(DATA, "engine.json"))
    hy = (en or {}).get("hypotheses") or []
    if not hy:
        return None
    items = [{
        "id": h.get("id"), "label": h.get("label"),
        "observed": h.get("observed"), "rate": round((h.get("observedRate") or 0) * 100, 1),
        "nullRate": round((h.get("nullRate") or 0) * 100, 1) if h.get("nullRate") is not None else None,
        "status": h.get("status"), "note": h.get("note"),
    } for h in hy]
    return {"items": items, "note": "均为历史假设检验，not_significant 表示未跑赢随机基线；高票不被开是常态，不构成排除依据。"}


def main():
    seq = draw_sequence()
    out = {
        "updated_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "window": {"from": MIN_ISSUE, "to": seq[-1]["issue"] if seq else None, "periods": len(seq)},
        "position": position_block(),
        "consensusSplit": consensus_split(),
        "coldHot": cold_hot(seq),
        "changeDirection": change_direction(),
        "transition": transition(seq),
        "number": number_structure(seq),
        "dimensionOverall": dimension_overall(),
        "exclusion": exclusion_block(),
        "disclaimer": "本页为站方公开资料与历史开奖的描述性统计，不构成开奖预测；随机事件历史结果不代表未来。",
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"analytics: {len(seq)} 期 -> {OUT}")
    ch = out["coldHot"]
    print("  生肖频次 top:", [(r["z"], r["total"]) for r in ch["zodiac"][:4]])
    cs = out["consensusSplit"]
    if cs: print("  共识分档:", [(b["label"], b["n"], b["top3"]) for b in cs["bands"]])
    cd = out["changeDirection"]
    print("  改料:", cd["byKind"])
    tr = out["transition"]
    print("  流转 复号率:", tr["repeatZodiac"], " 大小跟随:", tr["size"]["sameRate"])


if __name__ == "__main__":
    main()
