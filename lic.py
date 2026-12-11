#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
授权控制台：改 ai-stats/lic.json，控制客户手机上的会员状态。
用法（在 ai-stats 目录下运行）：

  python3 lic.py list                          看当前黑名单/到期调整
  python3 lic.py revoke A0AF-E9B3-D696          停用这台设备（立刻失效）
  python3 lic.py revoke 3f2a9c1e                停用这张码（按码指纹）
  python3 lic.py unrevoke A0AF-E9B3-D696        恢复
  python3 lic.py until A0AF-E9B3-D696 2026-12-31 把到期日提前到某天（当天结束）
  python3 lic.py until A0AF-E9B3-D696 clear     取消到期调整
  python3 lic.py upload                         提交并推到 GitHub（线上 1-2 分钟生效）
  python3 lic.py show A0AF-E9B3-D696            这台设备当前的下发状态

客户手机每 2 小时拉一次名单；刚启动时也会拉一次，所以改完最多 2 小时内生效。
"""
import json, os, subprocess, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "lic.json")


def load():
    if not os.path.exists(FILE):
        return {"updated": "", "revoked": [], "until": {}}
    with open(FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save(d):
    d["updated"] = datetime.date.today().isoformat()
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")


def cmd_list():
    d = load()
    print("名单更新：", d.get("updated") or "（未设置）")
    print("停用：", "、".join(d.get("revoked") or []) or "（无）")
    u = d.get("until") or {}
    if u:
        for k, v in u.items():
            print("  到期提前：%s -> %s" % (k, v))
    else:
        print("到期提前：（无）")


def cmd_revoke(key):
    d = load()
    r = d.setdefault("revoked", [])
    if key in r:
        print("已经在名单里：", key)
        return
    r.append(key)
    save(d)
    print("已停用：", key, "（记得 python3 lic.py upload）")


def cmd_unrevoke(key):
    d = load()
    r = d.get("revoked") or []
    if key not in r:
        print("不在名单里：", key)
        return
    r.remove(key)
    d["revoked"] = r
    save(d)
    print("已恢复：", key)


def cmd_until(key, day):
    d = load()
    u = d.setdefault("until", {})
    if day == "clear":
        u.pop(key, None)
        save(d)
        print("已取消到期调整：", key)
        return
    datetime.date.fromisoformat(day)   # 校验格式
    u[key] = day
    save(d)
    print("已设定：%s 的授权在 %s 当天结束后失效" % (key, day))


def cmd_show(key):
    d = load()
    print("设备：", key)
    print("  是否停用：", "是" if key in (d.get("revoked") or []) else "否")
    print("  到期调整：", (d.get("until") or {}).get(key, "无"))


def cmd_upload():
    msg = "授权名单更新 " + datetime.date.today().isoformat()
    for args in (["add", "lic.json"],
                 ["commit", "-m", msg],
                 ["push", "origin", "HEAD"]):
        p = subprocess.run(["git"] + args, cwd=HERE, capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        print(("$ git " + " ".join(args)))
        print(out.strip()[:800])
        if p.returncode not in (0,):
            if args[0] == "commit" and "nothing to commit" in out:
                continue
            print("!! 这一步失败了，按上面的提示处理")
            return
    print("已推送。线上地址：https://chujian596.github.io/ai-stats/lic.json")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "list":
        cmd_list()
    elif a[0] == "revoke" and len(a) >= 2:
        cmd_revoke(a[1])
    elif a[0] == "unrevoke" and len(a) >= 2:
        cmd_unrevoke(a[1])
    elif a[0] == "until" and len(a) >= 3:
        cmd_until(a[1], a[2])
    elif a[0] == "show" and len(a) >= 2:
        cmd_show(a[1])
    elif a[0] == "upload":
        cmd_upload()
    else:
        print(__doc__)