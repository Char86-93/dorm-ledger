# -*- coding: utf-8 -*-
"""校验函数测试：成员、金额、日期、参与人、分摊、AI 解析结果校验。"""
from datetime import date

import pytest

from ledger import validators as V
from ledger.validators import ValidationError


# ---------- 成员 ----------

def test_member_name_trim_and_lengths():
    assert V.validate_member_name("  小A  ") == "小A"
    assert V.validate_member_name("a" * 12) == "a" * 12
    with pytest.raises(ValidationError):
        V.validate_member_name("")
    with pytest.raises(ValidationError):
        V.validate_member_name("   ")
    with pytest.raises(ValidationError):
        V.validate_member_name("a" * 13)


def test_find_member_case_insensitive():
    members = ["Alice", "bob"]
    assert V.find_member("alice", members) == "Alice"
    assert V.find_member("BOB", members) == "bob"
    assert V.find_member("carol", members) is None


# ---------- 金额 ----------

@pytest.mark.parametrize("value,cents", [
    (0.01, 1),
    (1, 100),
    (86, 8600),
    (86.5, 8650),
    ("86.00", 8600),
    ("10000", 1000000),
    (10000, 1000000),
])
def test_amount_valid(value, cents):
    assert V.parse_amount_cents(value) == cents


@pytest.mark.parametrize("value", [
    0, -1, -0.01, 10000.01, 0.001, 100000, "", None, "abc", True,
])
def test_amount_invalid(value):
    with pytest.raises(ValidationError):
        V.parse_amount_cents(value)


def test_yuan_str():
    assert V.yuan_str(8600) == "86.00"
    assert V.yuan_str(-2150) == "-21.50"
    assert V.yuan_str(1) == "0.01"
    assert V.yuan_str(0) == "0.00"


# ---------- 其他字段 ----------

def test_description_length():
    assert V.validate_description(" " + "字" * 60 + " ") == "字" * 60
    with pytest.raises(ValidationError):
        V.validate_description("字" * 61)


def test_date_validation():
    assert V.validate_date("2026-12-28") == "2026-12-28"
    assert V.validate_date("", today=date(2026, 12, 29)) == "2026-12-29"
    with pytest.raises(ValidationError):
        V.validate_date("2026/12/28")
    with pytest.raises(ValidationError):
        V.validate_date("2026-13-01")


def test_participants():
    members = ["小A", "小B", "小C"]
    assert V.validate_participants(["小A", "小B", "小A"], members) == ["小A", "小B"]
    with pytest.raises(ValidationError):
        V.validate_participants([], members)
    with pytest.raises(ValidationError):
        V.validate_participants(["小A", "路人"], members)
    with pytest.raises(ValidationError):
        V.validate_participants("小A", members)


def test_split():
    assert V.validate_split("equal") == "equal"
    assert V.validate_split("exact") == "exact"
    with pytest.raises(ValidationError):
        V.validate_split("half")


def test_exact_shares_ok():
    shares = V.validate_exact_shares({"小A": 30, "小B": 70}, 10000, ["小A", "小B"])
    assert shares == {"小A": 3000, "小B": 7000}


@pytest.mark.parametrize("shares", [
    {"小A": 30, "小B": 60},          # 和 != 100
    {"小A": -10, "小B": 110},        # 负数
    {"小A": 30, "小C": 70},          # 小C 不是参与人
    {"小A": 30},                     # 缺小B -> 70 没给到，和不足
])
def test_exact_shares_bad(shares):
    with pytest.raises(ValidationError):
        V.validate_exact_shares(shares, 10000, ["小A", "小B"])


# ---------- 一条账目 ----------

def test_validate_entry_payload_manual():
    members = ["小A", "小B", "小C", "小D"]
    p = {
        "date": "2026-12-28", "desc": " 外卖 ", "amount": 86.0,
        "payer": "小a", "participants": ["小A", "小B", "小C", "小D"],
        "split": "equal",
    }
    norm = V.validate_entry_payload(p, members)
    assert norm["amount_cents"] == 8600
    assert norm["payer"] == "小A"
    assert norm["desc"] == "外卖"
    assert norm["shares_cents"] is None   # 均分的份额由 models.equal_shares 计算


def test_validate_entry_payload_exact():
    members = ["小A", "小B"]
    p = {"amount": 100, "payer": "小A", "participants": ["小A", "小B"],
         "split": "exact", "shares": {"小A": 30, "小B": 70}}
    norm = V.validate_entry_payload(p, members, today=date(2026, 12, 28))
    assert norm["shares_cents"] == {"小A": 3000, "小B": 7000}
    assert norm["date"] == "2026-12-28"


@pytest.mark.parametrize("data", [
    {"payer": "小A", "participants": ["小A"], "split": "equal"},          # 缺 amount
    {"amount": 86, "participants": ["小A"], "split": "equal"},            # 缺 payer
    {"amount": 86, "payer": "小A", "split": "equal"},                     # 缺 participants
    {"amount": 86, "payer": "小A", "participants": ["小A"]},              # 缺 split
])
def test_validate_parsed_entry_missing_fields(data):
    with pytest.raises(ValidationError):
        V.validate_parsed_entry(data, ["小A", "小B"])


def test_validate_parsed_entry_rejects_bad_fields():
    members = ["小A", "小B"]
    good = {"amount": 86, "payer": "小A", "participants": ["小A", "小B"],
            "split": "equal", "desc": "外卖"}
    assert V.validate_parsed_entry(good, members)["amount_cents"] == 8600

    bad_cases = [
        {**good, "amount": 0},
        {**good, "amount": 99999},
        {**good, "payer": "路人甲"},
        {**good, "participants": []},
        {**good, "participants": ["小A", "路人甲"]},
        {**good, "split": "weird"},
        {**good, "participants": "小A"},
    ]
    for bad in bad_cases:
        with pytest.raises(ValidationError):
            V.validate_parsed_entry(bad, members)
