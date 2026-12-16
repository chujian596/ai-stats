#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账 JSON 安全读写样板（供云端生成链路与离线打包回填同口径使用）。

两份能力：
- load_json_safe：容错读取。原生 parse 失败时按 raw_decode 取首个合法顶层对象，
  忽略尾部碎片；仍失败返回 default，不让单份台账损坏打断整条链。
- atomic_write_json：原子写盘。临时文件 + os.replace，避免半截结构 / 碎片落盘；
  落盘后由调用方回读校验，非法再回滚。

口径不变：不重算历史、不改成绩；坏数据不落盘。
"""
import json
import os
import tempfile


def load_json_safe(path, default=None):
    """容错读取台账 JSON；解析失败返回 default，不抛异常。"""
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return default
    if not text.strip():
        return default
    # 1) 原生 parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 2) raw_decode 取首个合法顶层对象，忽略尾部碎片 / 孤儿记录
    try:
        decoder = json.JSONDecoder()
        obj, _end = decoder.raw_decode(text.lstrip())
        return obj
    except (json.JSONDecodeError, ValueError):
        return default


def atomic_write_json(path, obj, indent=2, separators=None):
    """原子写盘：临时文件写好后 os.replace 覆盖目标。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=indent, separators=separators)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        # 清理临时文件，不留半截
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_back_valid(path, expect_periods=None):
    """落盘后回读校验：JSON 合法；可选校验 periods 非空。返回 (ok, obj)。"""
    obj = load_json_safe(path, default=None)
    if obj is None:
        return False, None
    if expect_periods and isinstance(obj, dict):
        periods = obj.get("periods", {})
        if not periods:
            return False, obj
    return True, obj
