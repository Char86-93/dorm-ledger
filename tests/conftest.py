# -*- coding: utf-8 -*-
"""pytest 公共夹具：临时账本 + Flask 测试客户端 + 假模型。"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ledger.store import LedgerStore  # noqa: E402
from app import create_app  # noqa: E402


class FakeLLM:
    """可注入的假模型：返回预置文本，并记录收到的 (system, user)。"""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def __call__(self, system, user):
        self.calls.append((system, user))
        return self.reply


VALID_JSON = (
    '{"amount": 86.0, "payer": "小A", '
    '"participants": ["小A","小B","小C","小D"], '
    '"split": "equal", "desc": "外卖"}'
)


@pytest.fixture
def store():
    return LedgerStore()


@pytest.fixture
def members(store):
    for n in ["小A", "小B", "小C", "小D"]:
        store.add_member(n)
    return store


@pytest.fixture
def client(store):
    app = create_app(store=store, llm=None)
    app.config.update(TESTING=True)
    return app.test_client()
