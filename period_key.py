# -*- coding: utf-8 -*-
"""跨年期号规范（方案 A：内部复合号唯一 key，页面显示新年第 N 期）。

背景：彩票期号每年重置，2026 年 1–365 期，2027 年重新从第 1 期起。
历史台账/开奖库 JSON 里存的是纯期号（1..365），无年度字段；为避免跨年同号撞键，
新期内部一律用复合号 ``year*1000 + period``（如 2027 第 1 期 = 2027001）。

兼容约定：
- 历史纯号（1..999，不足 4 位年）默认归属 DEFAULT_YEAR=2026。
- 7 位复合号：前 4 位年、后 3 位期（2027001 -> 2027 / 1）。
- 复合号本身可直接 int 比较：同年比期号，跨年天然新期在后。

显示层只做格式化，不参与判重/结算。
"""
from datetime import date
import json as _json

# 历史纯期号默认归属年度（2026 台账样本起点）
DEFAULT_YEAR = 2026

# 农历春节兜底表：优先用 lunar_python 实时算年肖；库缺历法包时退回此表。
# 分界为正月初一当天换年肖；除夕当天仍属上一年（与历史台账惯例一致）。
# 与 build_zhengpiao.CNY 保持同口径。
CNY = {
    2024: (2, 10, "龙"), 2025: (1, 29, "蛇"), 2026: (2, 17, "马"),
    2027: (2, 6, "羊"), 2028: (1, 26, "猴"), 2029: (2, 13, "鸡"),
}
Z = "鼠牛虎兔龙蛇马羊猴鸡狗猪"

try:
    from lunar_python import Solar as _Solar
    _HAVE_LUNAR = True
except Exception:
    _HAVE_LUNAR = False


def split(raw, year=None):
    """把期号输入解析为 (year, period, composite)。

    接受 int / str；无法解析返回 None。
    纯号 1..365 归 DEFAULT_YEAR；7 位号按 年4+期3 切分。
    """
    if raw is None:
        return None
    s = str(raw).strip()
    if not s.isdigit():
        return None
    if len(s) >= 6:  # 2027001 / 2026365
        y = int(s[:4])
        p = int(s[4:])
    else:
        y = year or DEFAULT_YEAR
        p = int(s)
    return y, p, y * 1000 + p


def composite(raw, year=None):
    """返回内部复合号 int；无法解析返回 None。"""
    r = split(raw, year)
    return r[2] if r else None


def to_composite(raw, year=None):
    """返回内部复合号 int；无法解析返回 0（供 max/sorted/比较兜底）。"""
    c = composite(raw, year)
    return c if c is not None else 0


def next_composite(c, now_date=None):
    """推算已结算最大期 c 的下一期复合号。

    c: 复合号 int（to_composite 结果）。now_date 为空取当前日期。
    跨年判定按日历年份：now 年份 > 已结算年份 → 新年第 1 期（next.year*1000+1）；
    同年 → 次年内递增（c+1）。不假设每年固定期数（不靠 p=年末值判断跨年）。
    """
    if not c:
        return None
    y, p = c // 1000, c % 1000
    if now_date is None:
        now_date = date.today()
    elif hasattr(now_date, "year"):
        now_date = now_date.date() if hasattr(now_date, "date") else now_date
    if now_date.year > y:
        return now_date.year * 1000 + 1
    return c + 1


def read_settled_from_latest(latest_path):
    """从 draw-latest.json 的 macao 锚点读取已开奖期。

    macao 条目同时带 year / draw / drawn_at，是跨年时唯一可靠的「已结算年度」锚点
    （纯号开奖史无年度字段，跨年 max 纯号会把上年 365 误当最新）。

    返回 (year, period, composite)；读不到或缺 year/draw 返回 (None, None, 0)。
    """
    try:
        with open(latest_path, encoding="utf-8") as f:
            d = _json.load(f)
        m = d.get("macao") or {}
        y, p = m.get("year"), m.get("draw")
        if y and p:
            return int(y), int(p), int(y) * 1000 + int(p)
    except Exception:
        pass
    return None, None, 0


def pure_year(pure, settled_comp, legacy_pure=()):
    """纯号归属年度。

    - 命中 legacy_pure（历史年已归档纯号集合）→ DEFAULT_YEAR；
    - 有已结算锚点时归已结算年；
    - 都没有 → DEFAULT_YEAR。
    不靠当前日历年硬推断旧末年大期号。
    """
    if pure in legacy_pure:
        return DEFAULT_YEAR
    if settled_comp:
        return settled_comp // 1000
    return DEFAULT_YEAR


def year_of(raw, year=None):
    r = split(raw, year)
    return r[0] if r else None


def period_of(raw, year=None):
    r = split(raw, year)
    return r[1] if r else None


def fmt_short(raw, year=None):
    """短号：补零三位，如 1 -> 001。"""
    r = split(raw, year)
    return f"{r[1]:03d}" if r else str(raw)


def fmt_label(raw, year=None):
    """展示标签：2027 第 1 期。"""
    r = split(raw, year)
    return f"{r[0]} 第 {r[1]} 期" if r else str(raw)


def zodiac_seg(d):
    """按农历返回该日期所属年的生肖基准（如 '马' / '羊'）。

    d: datetime.date / datetime.datetime / ISO 字符串。优先 lunar_python 实时算，
    缺历法包时退回 CNY 兜底表。除夕当天仍属上一年生肖。
    """
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    elif hasattr(d, "date"):
        d = d.date()
    if _HAVE_LUNAR:
        try:
            return _Solar.fromYmd(d.year, d.month, d.day).getLunar().getYearShengXiao()
        except Exception:
            pass
    y = d.year
    if y in CNY and (d.month, d.day) >= CNY[y][:2]:
        return CNY[y][2]
    if (y - 1) in CNY:
        return CNY[y - 1][2]
    # 兜底：相对 2026 马年线性推
    base = Z.index("马")
    return Z[(base + (y - 2026)) % 12]


def zod_of(num, seg):
    """号码 -> 当年生肖。seg 为 zodiac_seg 返回的基准生肖。"""
    return Z[(Z.index(seg) - (num - 1) % 12) % 12]


# ===== 开奖库 official-history 读取（跨年撞号） =====
# 约定：2026 及以前的记录用纯号键（'1'..'365'，无 year 字段时按 DEFAULT_YEAR 认）；
# 2027 起用 7 位复合号键（'2027001'）。同号期不再互相覆盖。

def hist_year(key, rec):
    """开奖库单条记录的所属年度。"""
    try:
        if isinstance(rec, dict) and rec.get("year"):
            return int(rec["year"])
    except Exception:
        pass
    s = str(key)
    if s.isdigit() and len(s) >= 6:
        return int(s[:4])
    return DEFAULT_YEAR


def hist_rec(hist, period, year=None):
    """按期号取开奖记录，兼容纯号（=DEFAULT_YEAR）与 7 位复合号。

    period: 1..365（纯号）或 2027001（复合号）；year 可显式指定归属年。
    年份不符一律返回 None —— 跨年后 2027 第 2 期绝不能读到 2026 第 2 期。
    """
    if not isinstance(hist, dict) or period is None:
        return None
    s = str(period).strip()
    if not s.isdigit():
        return None
    p = int(s) % 1000 if len(s) >= 6 else int(s)
    y = int(year) if year else (int(s) // 1000 if len(s) >= 6 else None)
    # 1) 复合号直接命中
    if y:
        for k in (str(y * 1000 + p), y * 1000 + p):
            if k in hist:
                return hist[k]
    # 2) 纯号键：年份要对得上
    for k in (str(p), p):
        if k in hist:
            rec = hist[k]
            if y is None or hist_year(k, rec) == y:
                return rec
    # 3) 扫一遍 7 位复合号
    for k, v in hist.items():
        ks = str(k)
        if ks.isdigit() and len(ks) >= 6 and int(ks) % 1000 == p:
            if y is None or hist_year(k, v) == y:
                return v
    return None


def hist_set(hist, period, rec, year=None):
    """写入一条开奖记录，并返回实际使用的键（跨年用复合号，同年用纯号）。"""
    s = str(period).strip()
    p = int(s) % 1000 if len(s) >= 6 else int(s)
    y = int(year) if year else (int(s) // 1000 if len(s) >= 6 else None) or DEFAULT_YEAR
    key = str(p) if y == DEFAULT_YEAR else str(y * 1000 + p)
    rec = dict(rec or {})
    rec["year"] = y
    # 内存里与 load_history() 的 int 键保持一致，避免 int/str 混键让 max()/sorted() 崩
    hist[int(key)] = rec
    return key


def hist_latest(hist):
    """返回 (year, period, composite) —— 开奖库里最新一期（跨年按复合号比大小）。"""
    best = None
    if not isinstance(hist, dict):
        return None, None, 0
    for k, v in hist.items():
        ks = str(k)
        if not ks.isdigit():
            continue
        y = hist_year(k, v)
        p = int(ks) % 1000 if len(ks) >= 6 else int(ks)
        c = y * 1000 + p
        if best is None or c > best[2]:
            best = (y, p, c)
    return best or (None, None, 0)
