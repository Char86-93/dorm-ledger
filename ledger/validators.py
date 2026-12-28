# -*- coding: utf-8 -*-
"""所有校验函数 —— 用户输入和模型输出，都要先过这里（纯 Python，不 import flask）。"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MAX_MEMBERS = 20
MIN_NAME, MAX_NAME = 1, 12
MAX_AMOUNT_CENTS = 10000 * 100     # 10000.00 元
MAX_SHARE_CENTS = 10000 * 100
MAX_DESC = 60
MAX_TEXT = 200
SPLITS = ("equal", "exact")


class ValidationError(ValueError):
    """校验失败；str(e) 是给用户看的提示。"""


# ---------- 成员 ----------

def validate_member_name(name) -> str:
    if not isinstance(name, str):
        raise ValidationError("昵称必须是文字")
    s = name.strip()
    if not (MIN_NAME <= len(s) <= MAX_NAME):
        raise ValidationError("昵称长度需为 1–12 个字符")
    if any(ord(ch) < 32 for ch in s):
        raise ValidationError("昵称不能包含控制字符")
    return s


def find_member(name, members):
    """按不区分大小写的规则找成员，返回库里的规范写法；找不到返回 None。"""
    if not isinstance(name, str):
        return None
    key = name.strip().casefold()
    for m in members:
        if m.casefold() == key:
            return m
    return None


def resolve_member(name, members) -> str:
    m = find_member(name, members)
    if m is None:
        raise ValidationError("成员不存在：%s" % (name if name is not None else "（空）"))
    return m


# ---------- 金额 ----------

def _to_cents(value, *, allow_zero: bool) -> int:
    """把“元”的输入（int / float / str）转成整数分；最多两位小数。"""
    if value is None or isinstance(value, bool):
        raise ValidationError("金额不能为空")
    s = str(value).strip()
    if s == "":
        raise ValidationError("金额不能为空")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValidationError("金额格式不正确")
    if not d.is_finite():
        raise ValidationError("金额格式不正确")
    scaled = d * 100
    if scaled != scaled.to_integral_value():
        raise ValidationError("金额最多保留两位小数")
    cents = int(scaled)
    if cents < 0 or (cents == 0 and not allow_zero):
        raise ValidationError("金额必须大于 0")
    return cents


def parse_amount_cents(value) -> int:
    """金额（元）→ 整数分。要求 0 < x <= 10000，最多两位小数。"""
    cents = _to_cents(value, allow_zero=False)
    if cents > MAX_AMOUNT_CENTS:
        raise ValidationError("金额不能超过 10000 元")
    return cents


def parse_share_cents(value) -> int:
    """指定分摊时每个人的份额（元）→ 整数分。允许 0，不能为负，不能超上限。"""
    cents = _to_cents(value, allow_zero=True)
    if cents > MAX_SHARE_CENTS:
        raise ValidationError("分摊金额不能超过 10000 元")
    return cents


def yuan_str(cents: int) -> str:
    """整数分 → 形如 '86.00' 的字符串（用于展示/回填表单）。"""
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return "%s%d.%02d" % (sign, cents // 100, cents % 100)


# ---------- 其他字段 ----------

def validate_description(desc) -> str:
    if desc is None:
        desc = ""
    if not isinstance(desc, str):
        raise ValidationError("描述必须是文字")
    s = desc.strip()
    if len(s) > MAX_DESC:
        raise ValidationError("描述不能超过 60 个字")
    return s


def validate_date(value, today=None) -> str:
    """日期必须是 YYYY-MM-DD；留空则用 today（默认今天）。"""
    if value is None or str(value).strip() == "":
        if today is None:
            today = date.today()
        return today.isoformat() if isinstance(today, date) else str(today)
    s = str(value).strip()
    if len(s) != 10:
        raise ValidationError("日期格式应为 YYYY-MM-DD")
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise ValidationError("日期格式应为 YYYY-MM-DD")
    return s


def validate_participants(value, members):
    if not isinstance(value, (list, tuple)):
        raise ValidationError("参与人必须是列表")
    if len(value) == 0:
        raise ValidationError("参与人不能为空")
    out = []
    seen = set()
    for p in value:
        m = find_member(p, members)
        if m is None:
            raise ValidationError("参与人不是成员：%s" % (p if p is not None else "（空）"))
        if m.casefold() not in seen:
            seen.add(m.casefold())
            out.append(m)
    return out


def validate_split(split) -> str:
    if split not in SPLITS:
        raise ValidationError("分摊方式只能是 equal（均分）或 exact（指定金额）")
    return split


def validate_exact_shares(shares, amount_cents: int, participants):
    """指定金额分摊：shares 为 {名字: 元}；每人 >= 0，且之和 == 总金额。"""
    if shares is None:
        shares = {}
    if not isinstance(shares, dict):
        raise ValidationError("指定金额必须是「名字→金额」的对象")
    resolved = {}
    for k, v in shares.items():
        name = find_member(k, participants)
        if name is None:
            raise ValidationError("分摊名单里有不在参与人中的名字：%s" % k)
        if name.casefold() in {x.casefold() for x in resolved}:
            raise ValidationError("分摊名单里有重复的名字：%s" % k)
        resolved[name] = parse_share_cents(v)
    # 没写到的参与人份额按 0 处理
    out = {p: 0 for p in participants}
    for k, v in resolved.items():
        out[k] = v
    if sum(out.values()) != amount_cents:
        raise ValidationError("指定金额之和必须等于总金额（误差不超过 0.01 元）")
    return out


# ---------- 一条账目的完整校验（手动记账 & AI 解析共用） ----------

def validate_entry_payload(payload, members, today=None):
    """返回规范化后的 dict（金额为整数分；exact 时含 shares_cents）。"""
    if not isinstance(payload, dict):
        raise ValidationError("请求格式错误：需要 JSON 对象")
    date_s = validate_date(payload.get("date"), today)
    desc = validate_description(payload.get("desc", ""))
    amount_cents = parse_amount_cents(payload.get("amount"))
    if not members:
        raise ValidationError("还没有成员，请先添加成员")
    payer = resolve_member(payload.get("payer"), members)
    participants = validate_participants(payload.get("participants"), members)
    split = validate_split(payload.get("split", "equal"))
    shares_cents = None
    if split == "exact":
        shares_cents = validate_exact_shares(payload.get("shares"), amount_cents, participants)
    return {
        "date": date_s,
        "desc": desc,
        "amount_cents": amount_cents,
        "payer": payer,
        "participants": participants,
        "split": split,
        "shares_cents": shares_cents,
    }


def validate_parsed_entry(data, members, today=None):
    """AI 返回的 JSON → 规范化账目。缺字段/类型不对 → ValidationError。"""
    if not isinstance(data, dict):
        raise ValidationError("模型返回的不是 JSON 对象")
    for key in ("amount", "payer", "participants", "split"):
        if key not in data:
            raise ValidationError("模型返回缺少字段：%s" % key)
    return validate_entry_payload(data, members, today)
