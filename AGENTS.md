# AGENTS.md — 给 AI 编程助手的项目说明

> 本项目是《智能时代的软件工程》实践作业「我的智能小助手」：**宿舍小账本（DormLedger）**。
> 规格以 `docs/spec.md` 为准；本文件写给 AI 编程助手（Codex / Copilot / Cursor / Claude Code 等）看。

## 项目是什么

一个宿舍 AA 记账小工具：一句话（自然语言）记一笔账，自动算清谁欠谁，并给出最少转账方案。
技术栈：Python 3.11 + Flask + 原生 HTML/JS；无数据库（内存 + 可选 JSON 文件）。
**没有配置大模型时，核心功能照常工作**；模型只用于 F3「一句话解析」。

## 分层与目录约定（不要越界）

```
app.py                  Flask 路由：只做 HTTP 进出、参数解析、调用 ledger、返回 JSON
ledger/
  models.py             纯函数：成员/账目校验、分摊计算、余额、结算算法（禁止 import flask）
  store.py              内存存储（list/dict）+ JSON 文件读写（可选）
  ai_parse.py           调用大模型 + 输出校验（可注入假模型 llm 供测试）
  validators.py         所有 validate_* 校验函数
templates/  static/     原生 HTML / JS / CSS（手机竖屏可用）
tests/                  pytest 测试（单元测试 + Flask 测试客户端）
.env.example            环境变量模板（只放模板，不放真实值）
docs/                   spec.md、ai-log.md、test-plan.md、review-checklist.md 等
```

- `ledger/models.py`、`ledger/validators.py` 是**纯 Python**：禁止 import flask、禁止读环境变量。
- 时间/随机等外部依赖通过参数注入（方便测试）。
- `app.py` 只做参数解析、调用 `ledger`、返回 JSON；业务逻辑不要写在路由里。
- 前端只通过 `/api/...` 与后端交互；不用任何前端框架。

## 规则（必须遵守）

1. **新功能先加测试，再写实现；修 bug 先写能复现的失败测试。**
2. **用户输入和模型输出都是不可信数据**：先过 `validate_*` 再使用；模型输出不得直接入库。
3. **密钥只从环境变量读取**（`LLM_API_KEY` 等），不得写进代码、测试、日志或 git 历史。
4. **不要新增第三方依赖**；确实需要先问我（并确认包真实存在）。
5. **不要修改或跳过已有测试来让测试通过**（不要改断言、不要加 skip、不要特判测试数据）。
6. 金额用整数“分”（或 Decimal）表示，不要用 float 做累加或比较。
7. 金额约束：`0 < amount ≤ 10000`（元），最多两位小数；分摊误差 ≤ 0.01 元。
8. `docs/spec.md` 之外的功能不要做；要做先问我。
9. 改动要小：一个功能一个提交；提交信息写“为什么”。
10. 回答时先说明改了什么、怎么验证的；报错原文贴全，不要转述。

## 常用命令

```bash
pip install -r requirements.txt
python app.py                 # http://127.0.0.1:5000
pytest -q                     # 全部测试
pytest -q tests/test_models.py
```

## 环境变量（见 .env.example）

| 变量 | 说明 |
|---|---|
| `LLM_BASE_URL` | 模型 API 地址（OpenAI 兼容，如 https://api.deepseek.com） |
| `LLM_API_KEY` | API 密钥；**不得提交到仓库** |
| `LLM_MODEL` | 模型名，如 `deepseek-chat` / `qwen3:8b` |

不配置这些变量时：F1、F2、F5、F6、F7 正常；F3 返回“未配置模型”的提示（HTTP 503 / 页面提示）。
