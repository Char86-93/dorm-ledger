# -*- coding: utf-8 -*-
"""账目、分摊、余额与结算 —— 纯函数（不 import flask）。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Entry:
    id: int
    date: str
    desc: str
    amount_cents: int
    payer: str
    participants: list
    split: str                 # "equal" | "exact"
    shares_cents: dict         # 参与人 -> 分（均分时按“商 + 余数”分配，和恒等于总额）

    def to_dict(self):
        return {
            "id": self.id,
            "date": self.date,
            "desc": self.desc,
            "amount_cents": self.amount_cents,
            "payer": self.payer,
            "participants": list(self.participants),
            "split": self.split,
            "shares_cents": dict(self.shares_cents),
        }


def equal_shares(amount_cents: int, participants) -> dict:
    """均分：按“商 + 余数”分配（前 rem 个人各多 1 分），保证份额之和 == 总额。"""
    n = len(participants)
    if n <= 0:
        raise ValueError("participants 不能为空")
    base, rem = divmod(int(amount_cents), n)
    return {p: base + (1 if i < rem else 0) for i, p in enumerate(participants)}


def balances_of(entries, members) -> dict:
    """每个人的净余额（分）= 付出的钱 − 应分摊的钱。所有人之和恒为 0。"""
    bal = {m: 0 for m in members}
    for e in entries:
        bal[e.payer] = bal.get(e.payer, 0) + e.amount_cents
        for p, c in e.shares_cents.items():
            bal[p] = bal.get(p, 0) - c
    return bal


def settle(balances: dict):
    """结算方案：每次让“最大债务人”转给“最大债权人”，最多 n−1 笔，执行后所有人余额归零。"""
    creditors = [[name, bal] for name, bal in balances.items() if bal > 0]
    debtors = [[name, -bal] for name, bal in balances.items() if bal < 0]
    creditors.sort(key=lambda x: (-x[1], x[0]))
    debtors.sort(key=lambda x: (-x[1], x[0]))

    out = []
    i = j = 0
    while i < len(creditors) and j < len(debtors):
        c = creditors[i]
        d = debtors[j]
        amt = min(c[1], d[1])
        if amt > 0:
            out.append({"from": d[0], "to": c[0], "amount_cents": amt})
        c[1] -= amt
        d[1] -= amt
        if c[1] == 0:
            i += 1
        if d[1] == 0:
            j += 1
    return out


def apply_settlement(balances: dict, transfers) -> dict:
    """把结算方案套回余额（用于验证：执行后应全部归零）。"""
    bal = dict(balances)
    for t in transfers:
        bal[t["from"]] = bal.get(t["from"], 0) + t["amount_cents"]
        bal[t["to"]] = bal.get(t["to"], 0) - t["amount_cents"]
    return bal
