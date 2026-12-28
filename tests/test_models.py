# -*- coding: utf-8 -*-
"""核心计算（纯函数/账本）：均分、余额、结算 —— 不需要 Flask、不联网。"""
from datetime import date

import pytest

from ledger.models import (
    Entry,
    apply_settlement,
    balances_of,
    equal_shares,
    settle,
)
from ledger.store import LedgerStore
from ledger.validators import ValidationError


def make_entry(eid, payer, amount_cents, participants, split="equal", shares=None):
    if split == "equal":
        shares = equal_shares(amount_cents, participants)
    return Entry(
        id=eid, date="2026-12-28", desc="test", amount_cents=amount_cents,
        payer=payer, participants=list(participants), split=split,
        shares_cents=shares,
    )


# ---------- 均分 ----------

def test_equal_shares_86_over_4():
    s = equal_shares(8600, ["小A", "小B", "小C", "小D"])
    assert s == {"小A": 2150, "小B": 2150, "小C": 2150, "小D": 2150}
    assert sum(s.values()) == 8600


def test_equal_shares_86_over_3_remainder():
    """86 元 ÷ 3 人：除不尽不能丢分，份额之和必须精确等于 86.00。"""
    s = equal_shares(8600, ["小A", "小B", "小C"])
    assert sum(s.values()) == 8600
    assert sorted(s.values()) == [2866, 2867, 2867]
    assert all(isinstance(v, int) for v in s.values())


def test_equal_shares_1_cent_over_3():
    s = equal_shares(1, ["a", "b", "c"])
    assert sum(s.values()) == 1
    assert sorted(s.values()) == [0, 0, 1]


# ---------- 余额 ----------

def test_balance_after_one_bill_86_over_4():
    members = ["小A", "小B", "小C", "小D"]
    e = make_entry(1, "小A", 8600, members)
    bal = balances_of([e], members)
    assert bal["小A"] == 6450       # 付了 86 元，自己摊 21.50 → 净 +64.50
    assert bal["小B"] == -2150
    assert bal["小C"] == -2150
    assert bal["小D"] == -2150
    assert sum(bal.values()) == 0


def test_balances_always_sum_to_zero():
    members = ["小A", "小B", "小C"]
    entries = [
        make_entry(1, "小A", 8600, members),
        make_entry(2, "小B", 3000, ["小B", "小C"]),
        make_entry(3, "小C", 1234, members, split="exact",
                   shares={"小A": 400, "小B": 400, "小C": 434}),
    ]
    bal = balances_of(entries, members)
    assert sum(bal.values()) == 0


# ---------- 结算 ----------

def test_settle_basic():
    """小A 垫 120 元（3 人均分）→ 小B、小C 各转 40 元给小A。"""
    members = ["小A", "小B", "小C"]
    e = make_entry(1, "小A", 12000, members)
    bal = balances_of([e], members)
    transfers = settle(bal)
    assert len(transfers) == 2
    assert all(t["to"] == "小A" for t in transfers)
    assert {t["from"]: t["amount_cents"] for t in transfers} == {"小B": 4000, "小C": 4000}
    assert all(v == 0 for v in apply_settlement(bal, transfers).values())


def test_settle_all_zero_returns_empty():
    bal = {"小A": 0, "小B": 0}
    assert settle(bal) == []


def test_settle_complex_scenario_zero_after():
    """多笔账后的余额，结算方案执行完必须全部归零，且笔数 ≤ n−1。"""
    members = ["小A", "小B", "小C", "小D"]
    entries = [
        make_entry(1, "小A", 8600, members),
        make_entry(2, "小B", 3000, ["小B", "小C"]),
        make_entry(3, "小C", 5000, ["小A", "小C"]),
        make_entry(4, "小D", 2400, members),
    ]
    bal = balances_of(entries, members)
    transfers = settle(bal)
    after = apply_settlement(bal, transfers)
    assert all(v == 0 for v in after.values())
    assert len(transfers) <= len(members) - 1
    assert all(t["amount_cents"] > 0 for t in transfers)


def test_settle_only_debtors_and_creditors():
    bal = {"小A": 500, "小B": -300, "小C": -200, "小D": 0}
    transfers = settle(bal)
    assert {t["from"] for t in transfers} == {"小B", "小C"}
    after = apply_settlement(bal, transfers)
    assert all(v == 0 for v in after.values())


# ---------- Store：成员 + 记账 + 删除 ----------

def test_store_member_rules():
    s = LedgerStore()
    assert s.add_member(" 小A ") == "小A"
    with pytest.raises(ValidationError):
        s.add_member("小a")            # 不区分大小写去重
    with pytest.raises(ValidationError):
        s.add_member("")
    for i in range(2, 21):
        s.add_member("室友%d" % i)
    with pytest.raises(ValidationError):
        s.add_member("第21人")          # 最多 20 人


def test_store_add_entry_and_delete_recompute():
    s = LedgerStore()
    for n in ["小A", "小B", "小C"]:
        s.add_member(n)
    e = s.add_entry({"date": "2026-12-28", "desc": "外卖", "amount": 86,
                     "payer": "小A", "participants": ["小A", "小B", "小C"],
                     "split": "equal"})
    assert e.id == 1
    assert sum(s.balances().values()) == 0

    s.delete_entry(1)
    assert s.entries == []
    assert s.balances() == {"小A": 0, "小B": 0, "小C": 0}
    assert s.state()["settlement"] == []


def test_store_delete_nonexistent_raises():
    s = LedgerStore()
    with pytest.raises(ValidationError):
        s.delete_entry(999)


def test_store_cannot_delete_member_with_entries():
    s = LedgerStore()
    for n in ["小A", "小B"]:
        s.add_member(n)
    s.add_entry({"amount": 10, "payer": "小A", "participants": ["小A", "小B"],
                 "split": "equal"})
    with pytest.raises(ValidationError):
        s.remove_member("小A")
    s.delete_entry(1)
    assert s.remove_member("小A") == "小A"        # 删掉账目后就能删成员
