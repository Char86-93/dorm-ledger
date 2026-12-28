# -*- coding: utf-8 -*-
"""宿舍小账本 · Flask 入口。

路由只做 HTTP 进出：解析 JSON → 调 ledger → 返回 JSON；业务逻辑都在 ledger/ 里。
错误统一转成 JSON：400 ValidationError、503 未配置模型、502 模型调用失败。
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, render_template, request

from ledger.ai_parse import LLMError, LLMNotConfigured, parse_entry
from ledger.store import LedgerStore
from ledger.validators import ValidationError


def load_dotenv(path=None):
    """极简 .env 读取：KEY=VALUE 每行一个；已存在的环境变量不覆盖。

    这样 `copy .env.example .env` 后填上 LLM_API_KEY 就能生效（不需要 python-dotenv）。
    密钥只从环境变量读取 —— 不写进代码，也不提交 .env。
    """
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k:
                    os.environ.setdefault(k, v)
    except OSError:
        pass


def create_app(store=None, llm=None, data_path=None):
    load_dotenv()
    app = Flask(__name__)
    app.json.ensure_ascii = False

    if store is None:
        store = LedgerStore(data_path or os.environ.get("DORM_LEDGER_DATA") or None)
    app.config["STORE"] = store
    app.config["LLM"] = llm          # 测试时注入 FakeLLM；生产为 None → 走真实模型/未配置提示

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def api_state():
        return jsonify(app.config["STORE"].state())

    @app.post("/api/members")
    def api_add_member():
        data = request.get_json(silent=True) or {}
        st = app.config["STORE"]
        name = st.add_member(data.get("name"))
        return jsonify({"member": name, "state": st.state()}), 201

    @app.delete("/api/members/<path:name>")
    def api_remove_member(name):
        st = app.config["STORE"]
        removed = st.remove_member(name)
        return jsonify({"removed": removed, "state": st.state()})

    @app.post("/api/entries")
    def api_add_entry():
        data = request.get_json(silent=True) or {}
        st = app.config["STORE"]
        entry = st.add_entry(data)
        return jsonify({"entry": entry.to_dict(), "state": st.state()}), 201

    @app.delete("/api/entries/<int:entry_id>")
    def api_delete_entry(entry_id):
        st = app.config["STORE"]
        deleted = st.delete_entry(entry_id)
        return jsonify({"deleted": deleted.to_dict(), "state": st.state()})

    @app.post("/api/parse")
    def api_parse():
        data = request.get_json(silent=True) or {}
        st = app.config["STORE"]
        candidate = parse_entry(
            data.get("text", ""),
            st.members,
            llm=app.config.get("LLM"),
            me=data.get("me"),
        )
        return jsonify({"candidate": candidate})

    # ---------- 统一错误 → JSON ----------
    @app.errorhandler(ValidationError)
    def _on_validation_error(e):
        return jsonify({"error": str(e)}), 400

    @app.errorhandler(LLMNotConfigured)
    def _on_llm_not_configured(e):
        return jsonify({"error": str(e)}), 503

    @app.errorhandler(LLMError)
    def _on_llm_error(e):
        return jsonify({"error": str(e)}), 502

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
