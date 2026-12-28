# -*- coding: utf-8 -*-
"""Flask 接口测试：F1–F7 的端到端流程 + 错误码。"""
import pytest

from app import create_app

GOOD = ('{"amount": 86.0, "payer": "小A", '
        '"participants": ["小A","小B","小C","小D"], '
        '"split": "equal", "desc": "外卖"}')


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def __call__(self, system, user):
        self.calls.append((system, user))
        return self.reply


def add_members(client, names=("小A", "小B", "小C", "小D")):
    for n in names:
        r = client.post("/api/members", json={"name": n})
        assert r.status_code == 201, r.get_json()


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "宿舍小账本" in r.get_data(as_text=True)


def test_state_initially_empty(client):
    data = client.get("/api/state").get_json()
    assert data["members"] == []
    assert data["entries"] == []
    assert data["balances"] == []
    assert data["settlement"] == []
    assert data["sum_cents"] == 0


# ---------- F1 成员 ----------

def test_add_member_and_duplicate(client):
    r = client.post("/api/members", json={"name": "  小A  "})
    assert r.status_code == 201
    assert r.get_json()["member"] == "小A"
    # 不区分大小写去重（换成大写 A 的 X）
    r = client.post("/api/members", json={"name": "小a"})
    assert r.status_code == 400
    assert "已有同名成员" in r.get_json()["error"]
    assert client.get("/api/state").get_json()["members"] == ["小A"]


def test_add_member_name_bounds(client):
    assert client.post("/api/members", json={"name": ""}).status_code == 400
    assert client.post("/api/members", json={"name": "a" * 13}).status_code == 400
    assert client.post("/api/members", json={"name": "a" * 12}).status_code == 201


def test_delete_member(client):
    client.post("/api/members", json={"name": "小A"})
    r = client.delete("/api/members/" + "小A")
    assert r.status_code == 200
    assert client.get("/api/state").get_json()["members"] == []
    r = client.delete("/api/members/" + "路人")
    assert r.status_code == 400


def test_cannot_delete_member_with_entries(client):
    add_members(client, ["小A", "小B"])
    r = client.post("/api/entries", json={
        "amount": 10, "payer": "小A", "participants": ["小A", "小B"], "split": "equal"})
    assert r.status_code == 201
    r = client.delete("/api/members/" + "小A")
    assert r.status_code == 400
    assert "已有账目" in r.get_json()["error"]


# ---------- F2 手动记账 ----------

def test_add_entry_flow(client):
    add_members(client)
    r = client.post("/api/entries", json={
        "date": "2026-12-28", "desc": "外卖", "amount": 86.0,
        "payer": "小A", "participants": ["小A", "小B", "小C", "小D"],
        "split": "equal",
    })
    assert r.status_code == 201
    entry = r.get_json()["entry"]
    assert entry["amount_cents"] == 8600
    assert entry["shares_cents"] == {"小A": 2150, "小B": 2150, "小C": 2150, "小D": 2150}

    st = client.get("/api/state").get_json()
    assert len(st["entries"]) == 1
    bal = {b["name"]: b["cents"] for b in st["balances"]}
    assert bal == {"小A": 6450, "小B": -2150, "小C": -2150, "小D": -2150}
    assert st["sum_cents"] == 0
    # 结算：3 个人各转 21.50 给小A
    assert len(st["settlement"]) == 3
    assert all(t["to"] == "小A" and t["cents"] == 2150 for t in st["settlement"])


@pytest.mark.parametrize("amount", [0, -1, 10000.01, 0.001, "abc"])
def test_add_entry_bad_amount(client, amount):
    add_members(client)
    r = client.post("/api/entries", json={
        "amount": amount, "payer": "小A", "participants": ["小A"],
        "split": "equal"})
    assert r.status_code == 400
    assert client.get("/api/state").get_json()["entries"] == []


def test_add_entry_non_member_payer(client):
    add_members(client)
    r = client.post("/api/entries", json={
        "amount": 10, "payer": "路人", "participants": ["小A"], "split": "equal"})
    assert r.status_code == 400


def test_exact_split_via_api(client):
    add_members(client, ["小A", "小B"])
    r = client.post("/api/entries", json={
        "amount": 100, "payer": "小A", "participants": ["小A", "小B"],
        "split": "exact", "shares": {"小A": 30, "小B": 70}})
    assert r.status_code == 201
    st = client.get("/api/state").get_json()
    bal = {b["name"]: b["cents"] for b in st["balances"]}
    assert bal == {"小A": 7000, "小B": -7000}

    r = client.post("/api/entries", json={
        "amount": 100, "payer": "小A", "participants": ["小A", "小B"],
        "split": "exact", "shares": {"小A": 30, "小B": 60}})
    assert r.status_code == 400


# ---------- F3/F4 AI 解析 + 确认 ----------

def test_parse_without_model_returns_503(client, monkeypatch):
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    add_members(client)
    r = client.post("/api/parse", json={"text": "昨天我垫了 86 块外卖，四个人平分"})
    assert r.status_code == 503
    assert "未配置模型" in r.get_json()["error"]
    assert client.get("/api/state").get_json()["entries"] == []   # 不会产生账目


def test_parse_returns_candidate_not_saved(client, store):
    add_members(client)
    app = create_app(store=store, llm=FakeLLM(GOOD))
    app.config.update(TESTING=True)
    c = app.test_client()
    r = c.post("/api/parse", json={"text": "昨天我垫了 86 块外卖，四个人平分", "me": "小A"})
    assert r.status_code == 200
    cand = r.get_json()["candidate"]
    assert cand["amount"] == "86.00"
    assert cand["payer"] == "小A"
    # F4：解析完还没入账
    assert c.get("/api/state").get_json()["entries"] == []
    # 用户确认（把候选原样回传给 /api/entries）
    r2 = c.post("/api/entries", json={
        "date": cand["date"], "desc": cand["desc"], "amount": cand["amount"],
        "payer": cand["payer"], "participants": cand["participants"],
        "split": cand["split"]})
    assert r2.status_code == 201
    assert len(c.get("/api/state").get_json()["entries"]) == 1


def test_parse_invalid_model_output_returns_400(client, store):
    add_members(client)
    app = create_app(store=store, llm=FakeLLM("我不是 JSON"))
    app.config.update(TESTING=True)
    r = app.test_client().post("/api/parse", json={"text": "记一笔"})
    assert r.status_code == 400
    assert "error" in r.get_json()


# ---------- F7 删除 ----------

def test_delete_entry_recomputes(client):
    add_members(client, ["小A", "小B"])
    r = client.post("/api/entries", json={
        "amount": 100, "payer": "小A", "participants": ["小A", "小B"], "split": "equal"})
    eid = r.get_json()["entry"]["id"]
    r = client.delete("/api/entries/%d" % eid)
    assert r.status_code == 200
    st = client.get("/api/state").get_json()
    assert st["entries"] == []
    assert all(b["cents"] == 0 for b in st["balances"])
    assert st["settlement"] == []
    assert client.delete("/api/entries/%d" % eid).status_code == 400


# ---------- 多笔账：余额和恒为 0，结算后归零 ----------

def test_multi_entries_balances_and_settlement(client):
    add_members(client)
    for body in [
        {"amount": 86, "payer": "小A", "participants": ["小A", "小B", "小C", "小D"], "split": "equal"},
        {"amount": 30, "payer": "小B", "participants": ["小B", "小C"], "split": "equal"},
        {"amount": 50, "payer": "小C", "participants": ["小A", "小C"], "split": "equal"},
    ]:
        assert client.post("/api/entries", json=body).status_code == 201
    st = client.get("/api/state").get_json()
    assert sum(b["cents"] for b in st["balances"]) == 0
    bal = {b["name"]: b["cents"] for b in st["balances"]}
    after = dict(bal)
    for t in st["settlement"]:
        after[t["from"]] += t["cents"]
        after[t["to"]] -= t["cents"]
    assert all(v == 0 for v in after.values())
    assert len(st["settlement"]) <= len(st["members"]) - 1
