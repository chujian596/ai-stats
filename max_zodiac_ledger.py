#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每站「九肖」推荐台账。

口径（按用户要求）：
- 每个网站只记一个本站推荐：在推荐栏里取生肖个数最多的一栏（3~9肖）。
- 排除：杀栏（杀特/绝杀/杀平）、平特栏、图片栏(#pic)、11/12肖全包栏、非生肖内容。
- 生肖按站点原始排序保留，不打乱。
- 每期记录：栏目名、推荐肖(原序)、个数、是否命中、是否改料（18点快照 vs 当晚晚些快照）。
- 连对/连错与累计中错由历史记录在报表时推导。

产出: max-zodiac-ledger.json（并同步 ai-stats/data/max-zodiac-ledger.json）

用法:
  python3 max_zodiac_ledger.py <期号>   # 单期入账
  python3 max_zodiac_ledger.py --backfill  # 回填所有已有18点快照的期
  python3 max_zodiac_ledger.py --report     # 只打印最新一期报表+各站连对连错
"""
import json, os, sys, glob, datetime, re
from collections import Counter

BASE = "/home/user/Doubao/chats/36344898080638210"
LEDGER = os.path.join(BASE, "max-zodiac-ledger.json")
LEDGER_PUB = os.path.join(BASE, "ai-stats/data/max-zodiac-ledger.json")
SNAP_DIR = os.path.join(BASE, "snapshots")
DRAW_LATEST = os.path.join(BASE, "ai-stats", "draw-latest.json")
REMOVED_FILE = os.path.join(BASE, "ai-stats", "data", "removed-sites.json")
Z = "鼠牛虎兔龙蛇马羊猴鸡狗猪"
# 下架空壳站：不进站池与台账（与待开 current-recommend、杀三台账同一剔除口径）。
try:
    REMOVED_SITES = set(json.load(open(REMOVED_FILE, encoding="utf-8")).get("sites", []))
except Exception:
    REMOVED_SITES = set()


def _is_removed(system, key):
    # 复合键优先，纯站号兜底：兼容台账 system 记泛化、快照记具体分舱的前缀分叉。
    if f"{system}:{key}" in REMOVED_SITES:
        return True
    return any(r.split(':', 1)[1] == key for r in REMOVED_SITES if ':' in r)
# 双版留存口径：从该期起同时留存早版(首份完整版)肖组作对照；历史期维持晚版封存，不回填早版。
# 入账中/错、连对连错、累计中错始终以晚版(对账主口径)为准，早版仅对照展示。
EARLY_FROM = 330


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
    """本期开奖时点（drawn_at）。开奖后生成的快照只归档，不进当期封存料/入账/改料比对。
    仅最新一期在 draw-latest.json 带 drawn_at；历史期返回 None，不做时间截断，沿用原覆盖度口径。"""
    try:
        d = json.load(open(DRAW_LATEST, encoding="utf-8"))
        m = d.get("macao") or {}
        if str(m.get("draw")) == str(issue):
            return _parse_dt(m.get("drawn_at"))
    except Exception:
        pass
    return None


def eligible(title, zs):
    """是否为可参与评选的九肖推荐栏。返回 (是否合格, 排除原因)。"""
    if "#pic" in title:
        return False, "图片栏"
    if title.startswith("杀") or "绝杀" in title:
        return False, "杀栏"
    if "平特" in title:
        return False, "平特栏"
    if re.search(r"\d期", title):
        return False, "多期栏"
    if len(zs) != 9:
        return False, "非九肖栏"
    return True, ""


def pick_column(columns):
    """从站点栏目里选本站九肖主栏，返回 (栏目名, 有序生肖列表) 或 None。
    多九肖栏时：优先阶梯栏「9肖加对应X码中特」，其次纯「9肖中特」，再按页面顺序。"""
    cands = []
    for title, cd in columns.items():
        zs = [p for p in cd.get("parts", []) if p in Z]
        ok, _ = eligible(title, zs)
        if not ok:
            continue
        ladder = 1 if re.fullmatch(r"9肖加对应\d+码中特", title) else 0
        plain = 1 if re.fullmatch(r"9肖中特", title) else 0
        extra = title.count("加对应")
        cands.append((ladder, plain, -extra, title, zs))
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    _, _, _, title, zs = cands[0]
    return title, zs


def load_snapshot(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def snapshot_pick(snap):
    """返回 {站点key: {system, siteKey, column, zodiacs, count, status}}。
    无九肖栏目的站也登记，status=无九肖栏目。"""
    out = {}
    for _sk, sd in snap.get("sites", {}).items():
        key = f"{sd.get('system', '?')}:{sd.get('siteKey', _sk)}"
        cols = sd.get("columns", {})
        pick = pick_column(cols)
        if pick:
            title, zs = pick
            raw = (cols.get(title) or {}).get("value", "")
            out[key] = {
                "system": sd.get("system", "?"),
                "siteKey": sd.get("siteKey", _sk),
                "column": title,
                "zodiacs": zs,
                "raw": raw,
                "count": len(zs),
                "status": "有九肖",
            }
        else:
            out[key] = {
                "system": sd.get("system", "?"),
                "siteKey": sd.get("siteKey", _sk),
                "column": None,
                "zodiacs": [],
                "raw": "",
                "count": 0,
                "status": "无九肖栏目",
            }
    return out


def find_snapshots(issue):
    """同期快照按 generated_at 真实时间排序；剔除站点数明显偏少的残缺/跨午夜旧版，
    再取最早完整版为早版、最晚完整版为晚版做改料比对。
    开奖时点之后生成的快照（站点已换下一期料）不进当期封存料，仅归档。"""
    fs = [f for f in glob.glob(os.path.join(SNAP_DIR, f"snapshot-{issue}-*.json"))
          if "-raw" not in os.path.basename(f) and "raw77" not in os.path.basename(f)]
    dl = deadline_for(issue)
    loaded = []
    for f in fs:
        try:
            d = json.load(open(f, encoding="utf-8"))
            ga = d.get("generated_at") or ""
            dt = _parse_dt(ga)
            if dl and dt and dt > dl:
                continue  # 开奖后补抓，不参与本期入账与改料比对
            loaded.append((ga, os.path.basename(f), f, len(d.get("sites", {}))))
        except Exception:
            continue
    if not loaded:
        return (None, None)
    loaded.sort(key=lambda t: (t[0], t[1]))
    # 覆盖度门槛以当期站数最大值为基准：放开全量抓取前的早期留底份仅几十站，
    # 明显偏少（不足最大值六成）即剔除，不参与早/晚版选取与对账。旧口径用中位数×0.8，
    # 多数残份会把中位数拉低，残份照样过关并被选成 early 基准，造成站池对账误报。
    max_n = max(x[3] for x in loaded)
    keep = max(1, int(max_n * 0.6))
    good = [x for x in loaded if x[3] >= keep] or loaded
    early = good[0][2]
    late = good[-1][2] if len(good) > 1 else None
    return (early, late)


def build_period(issue, hist):
    early_path, late_path = find_snapshots(issue)
    if not early_path:
        return None
    early = load_snapshot(early_path)
    early_pick = snapshot_pick(early)
    late_pick = snapshot_pick(load_snapshot(late_path)) if late_path else {}

    actual = hist["specialZod"]
    keep_early = int(issue) >= EARLY_FROM
    stations = {}
    for key, rec in early_pick.items():
        if _is_removed(rec["system"], rec["siteKey"]):
            continue
        late = late_pick.get(key)
        late_ok = bool(late and late["status"] != "无九肖栏目")
        # 入账肖组/命中判定优先晚版封存料；晚版漏抓或缺栏时回退早版。早版仅用于改料比对。
        eff = late if late_ok else rec
        early_zs = rec["zodiacs"] if keep_early else None
        early_st = rec["status"] if keep_early else None
        if eff["status"] == "无九肖栏目":
            stations[key] = {**eff, "hit": None, "changed": False, "lateZodiacs": None,
                             "earlyZodiacs": early_zs if keep_early else None,
                             "earlyStatus": early_st}
            continue
        changed = bool(late_ok and late["zodiacs"] != rec["zodiacs"])
        stations[key] = {
            "system": eff["system"],
            "siteKey": eff["siteKey"],
            "column": eff["column"],
            "zodiacs": eff["zodiacs"],
            "raw": eff.get("raw", ""),
            "count": eff["count"],
            "status": eff["status"],
            "hit": actual in eff["zodiacs"],
            "changed": changed,
            "lateZodiacs": late["zodiacs"] if late_ok and changed else None,
            "earlyZodiacs": early_zs,
            "earlyStatus": early_st,
        }
    return {
        "issue": int(issue),
        "specialNum": hist["specialNum"],
        "actual": actual,
        "earlySnapshot": os.path.basename(early_path),
        "lateSnapshot": os.path.basename(late_path) if late_path else None,
        "stations": stations,
    }


def load_ledger():
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as f:
            return json.load(f)
    return {"updated_at": None, "rule": "每站只取本站九肖栏目(恰好9肖,排除杀/平特/图片/非九肖栏),保留原排序;多九肖栏优先纯9肖中特", "periods": {}}


def save_ledger(lg):
    lg["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(LEDGER, "w", encoding="utf-8") as f:
        json.dump(lg, f, ensure_ascii=False, indent=2)
    os.makedirs(os.path.dirname(LEDGER_PUB), exist_ok=True)
    with open(LEDGER_PUB, "w", encoding="utf-8") as f:
        json.dump(lg, f, ensure_ascii=False, indent=2)


def derive_streaks(lg):
    """按期号升序推导每站连对/连错、累计中错。"""
    issues = sorted(lg["periods"], key=int)
    stat = {}
    for issue in issues:
        for key, rec in lg["periods"][issue]["stations"].items():
            if rec.get("hit") is None:
                continue
            st = stat.setdefault(key, {"siteKey": rec["siteKey"], "system": rec["system"],
                                       "win": 0, "lose": 0, "streak": 0, "streakType": ""})
            st["siteKey"] = rec["siteKey"]
            if rec["hit"]:
                st["win"] += 1
                st["streak"] = st["streak"] + 1 if st["streakType"] == "对" else 1
                st["streakType"] = "对"
            else:
                st["lose"] += 1
                st["streak"] = st["streak"] + 1 if st["streakType"] == "错" else 1
                st["streakType"] = "错"
    return stat


def report(lg):
    issues = sorted(lg["periods"], key=int)
    if not issues:
        print("暂无台账记录")
        return
    last = issues[-1]
    per = lg["periods"][last]
    stat = derive_streaks(lg)
    print(f"第{last}期 特码{per['specialNum']} 特肖{per['actual']}  站点数 {len(per['stations'])}")
    print(f"{'站号':<9}{'体系':<11}{'九肖栏目':<22}{'推荐肖(原序)':<26}{'结果':<5}{'连对/错':<8}")
    print("-" * 95)
    rows = sorted(per["stations"].items(), key=lambda kv: (kv[1]["status"] != "有九肖", kv[1]["siteKey"]))
    for key, rec in rows:
        st = stat.get(key, {})
        if rec["status"] == "无九肖栏目":
            print(f"{rec['siteKey']:<9}{rec['system']:<11}{'—':<22}{'（无九肖栏目）':<26}{'-':<5}{'-':<8}")
            continue
        res = "中" if rec["hit"] else "错"
        chg = " ⚠改料" if rec["changed"] else ""
        streak = f"{st.get('streakType','')}{st.get('streak',0)}" if st.get("streak") else "-"
        print(f"{rec['siteKey']:<9}{rec['system']:<11}{rec['column'][:20]:<22}{' '.join(rec['zodiacs']):<26}{res+chg:<5}{streak:<8}")
    # 汇总
    eligible = [r for r in per["stations"].values() if r["status"] == "有九肖"]
    wins = sum(1 for r in eligible if r["hit"])
    changed = sum(1 for r in eligible if r["changed"])
    print(f"\n本期：有九肖 {len(eligible)} 站，中 {wins}（{wins/len(eligible)*100:.0f}%），改料 {changed} 站；无九肖栏目 {len(per['stations'])-len(eligible)} 站")


def main():
    with open(os.path.join(BASE, "official-history.json"), encoding="utf-8") as f:
        hist_all = json.load(f)
    lg = load_ledger()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]

    if "--report" in sys.argv:
        report(lg)
        return

    if "--backfill" in sys.argv:
        issues = [k for k in hist_all if find_snapshots(k)[0]]
    elif args:
        issues = [args[0]]
    else:
        print("用法: max_zodiac_ledger.py <期号> | --backfill | --report")
        sys.exit(1)

    for issue in sorted(issues, key=int):
        hist = hist_all.get(issue)
        if not hist:
            print(f"  {issue}期: 历史缺失，跳过")
            continue
        rec = build_period(issue, hist)
        if not rec:
            print(f"  {issue}期: 无18点快照，跳过")
            continue
        lg["periods"][str(issue)] = rec
        wins = sum(1 for r in rec["stations"].values() if r["hit"])
        changed = sum(1 for r in rec["stations"].values() if r["changed"])
        print(f"  {issue}期 开{rec['actual']} | 站{len(rec['stations'])} 中{wins} 改料{changed}")

    save_ledger(lg)
    print("\n台账已写: max-zodiac-ledger.json + ai-stats/data/max-zodiac-ledger.json")
    report(lg)


if __name__ == "__main__":
    main()
