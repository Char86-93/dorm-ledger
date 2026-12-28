# -*- coding: utf-8 -*-
"""账本存储：内存 + 可选 JSON 文件落地（线程安全）。"""
from __future__ import annotations

import json
import os
import threading

from .models import Entry, balances_of, equal_shares, settle
from .validators import (
    MAX_MEMBERS,
    ValidationError,
    find_member,
    validate_entry_payload,
    validate_member_name,
    yuan_str,
)

EMPTY_STATE = {"members": [], "entries": [], "next_id": 1}


class LedgerStore:
    """一个宿舍的账本：成员、账目、余额与结算。"""

    def __init__(self, data_path=None):
        self._lock = threading.RLock()
        self.members = []
        self.entries = []
        self._next_id = 1
        self.data_path = data_path
        if data_path and os.path.exists(data_path):
            self._load()

    # ---------- 持久化（可选） ----------

    def _load(self):
        with open(self.data_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.members = list(data.get("members", []))
        self.entries = []
        for d in data.get("entries", []):
            self.entries.append(
                Entry(
                    id=int(d["id"]),
                    date=d["date"],
                    desc=d.get("desc", ""),
                    amount_cents=int(d["amount_cents"]),
                    payer=d["payer"],
                    participants=list(d["participants"]),
                    split=d.get("split", "equal"),
                    shares_cents={k: int(v) for k, v in d["shares_cents"].items()},
                )
            )
        self._next_id = int(data.get("next_id", (max([e.id for e in self.entries]) + 1) if self.entries else 1))

    def _save(self):
        if not self.data_path:
            return
        data = {
            "members": list(self.members),
            "entries": [e.to_dict() for e in self.entries],
            "next_id": self._next_id,
        }
        tmp = self.data_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.data_path)

    # ---------- F1 成员管理 ----------

    def add_member(self, name):
        n = validate_member_name(name)
        with self._lock:
            if len(self.members) >= MAX_MEMBERS:
                raise ValidationError("成员最多 20 人")
            if find_member(n, self.members) is not None:
                raise ValidationError("已有同名成员：%s" % n)
            self.members.append(n)
            self._save()
            return n

    def remove_member(self, name):
        with self._lock:
            m = find_member(name, self.members)
            if m is None:
                raise ValidationError("成员不存在：%s" % name)
            for e in self.entries:
                if e.payer == m or m in e.shares_cents:
                    raise ValidationError("成员「%s」已有账目，不能删除；请先删除相关账目" % m)
            self.members.remove(m)
            self._save()
            return m

    # ---------- F2–F5 记账 ----------

    def add_entry(self, payload, today=None):
        """校验 → 计算分摊 → 入账（F2 手动记账、F4 确认入账 都走这里）。"""
        with self._lock:
            norm = validate_entry_payload(payload, self.members, today)
            if norm["split"] == "equal":
                shares = equal_shares(norm["amount_cents"], norm["participants"])
            else:
                shares = norm["shares_cents"]
            entry = Entry(
                id=self._next_id,
                date=norm["date"],
                desc=norm["desc"],
                amount_cents=norm["amount_cents"],
                payer=norm["payer"],
                participants=list(norm["participants"]),
                split=norm["split"],
                shares_cents=dict(shares),
            )
            self._next_id += 1
            self.entries.append(entry)
            self._save()
            return entry

    def delete_entry(self, entry_id):
        with self._lock:
            for i, e in enumerate(self.entries):
                if e.id == entry_id:
                    del self.entries[i]
                    self._save()
                    return e
            raise ValidationError("记录不存在（id=%s）" % entry_id)

    # ---------- F5 / F6 余额与结算 ----------

    def balances(self):
        with self._lock:
            return balances_of(self.entries, self.members)

    def state(self):
        with self._lock:
            bal = balances_of(self.entries, self.members)
            transfers = settle(bal)
            return {
                "members": list(self.members),
                "entries": [e.to_dict() for e in self.entries],
                "balances": [
                    {"name": m, "cents": bal.get(m, 0), "yuan": yuan_str(bal.get(m, 0))}
                    for m in self.members
                ],
                "settlement": [
                    {
                        "from": t["from"],
                        "to": t["to"],
                        "cents": t["amount_cents"],
                        "amount": yuan_str(t["amount_cents"]),
                    }
                    for t in transfers
                ],
                "sum_cents": sum(bal.values()),
            }
