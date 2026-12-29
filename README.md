# 宿舍小账本 · DormLedger

> 《智能时代的软件工程》实践作业「我的智能小助手」—— 1 人一组，两周（本组：杨涛）。
> 一句话记一笔宿舍 AA 账，自动算清谁欠谁，并给出最少转账方案。

**规格见 [`docs/spec.md`](docs/spec.md)，以它为准。**

## 它能做什么

| 编号 | 功能 | 说明 |
|---|---|---|
| F1 | 成员管理 | 添加 / 删除宿舍成员 |
| F2 | 手动记账 | 不依赖 AI：选付款人、金额、参与人、均分或指定金额 |
| F3 | AI 一句话记账 | 输入“昨天我垫了 86 块外卖，四个人平分” → 解析成结构化账目 |
| F4 | 解析确认 | AI 的结果先放到可编辑表单里，确认后才入账 |
| F5 | 账本与余额 | 每笔记录 + 每人的净余额（所有人余额之和恒为 0） |
| F6 | 结算建议 | 最少转账方案：A → B ¥x，照着转就行 |
| F7 | 删除 / 撤销 | 删一笔账，余额和结算自动重算 |

> 没配置大模型时，F1、F2、F5、F6、F7 照常工作；F3 提示“未配置模型”。
> 这就是评分要求的「AI 是增强，不是依赖」。

## 快速开始（5 分钟）

```bash
# 1) 安装（建议在虚拟环境里）
python -m venv .venv
.venv\Scripts\activate            # Windows；Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# 2) 配置模型（可选；不配置也能用除 F3 之外的全部功能）
copy .env.example .env            # Linux/macOS: cp .env.example .env
# 编辑 .env，填入 LLM_API_KEY（程序启动时会自动读取项目根目录的 .env；密钥不要写进代码）

# 3) 运行
python app.py                     # 打开 http://127.0.0.1:5000

# 4) 测试
pytest -q
```

### 环境变量（见 `.env.example`）

| 变量 | 说明 | 例子 |
|---|---|---|
| `LLM_BASE_URL` | OpenAI 兼容的 API 地址 | `https://api.deepseek.com` |
| `LLM_API_KEY` | 密钥 —— **只从环境变量读，禁止提交** | （空） |
| `LLM_MODEL` | 模型名 | `deepseek-chat` / `qwen3:8b` |
| `LLM_THINK` | 仅本地 Ollama：设 `false` 跳过 qwen3 的“思考”推理（不设的话一次请求可能 1~2 分钟） | `false` |
| `LLM_TIMEOUT` | 等模型回复的最长秒数（默认 60；本地模型建议 180） | `180` |

想用本地模型：装 [Ollama](https://ollama.com/)，`ollama pull qwen3:8b`，把 `LLM_BASE_URL` 设为 `http://127.0.0.1:11434/v1`，`LLM_API_KEY` 随便填一个占位值，并设 `LLM_THINK=false`（跳过 qwen3 的思考推理，否则一次请求要 1~2 分钟）—— 完全免费、数据不出本机。本机已按这个方案装好并实测通过。

## 目录结构

```
my-assistant/
├── README.md               ← 本文件：5 分钟跑起来
├── AGENTS.md               ← 给 AI 编程助手的项目规则（我们真的在用的那份）
├── .env.example            ← 环境变量模板
├── .gitignore              ← .env、*.db、*.log、__pycache__ 等
├── requirements.txt
├── app.py                  ← Flask 路由（只做 HTTP 进出）
├── ledger/
│   ├── models.py           ← 纯函数：校验、分摊、余额、结算
│   ├── store.py            ← 内存存储（+ JSON 落盘）
│   ├── ai_parse.py         ← 调用大模型 + 输出校验（llm 可注入）
│   └── validators.py       ← 所有 validate_*
├── templates/  static/     ← 原生 HTML / CSS / JS
├── tests/                  ← pytest：验收标准 + 边界 + 假模型
└── docs/
    ├── spec.md             ← 一页纸规格（问题、功能+验收标准、约束、不做）
    ├── ai-log.md           ← AI 协作日志（每次 AI 做的事记一行 + 200 字反思）
    ├── test-plan.md        ← 验收标准 → 测试的对照表、边界用例、假模型测试
    ├── review-checklist.md ← 审查清单 8 问（提交前逐条回答）
    ├── prompts.md          ← 我们实际用过的提示词（P1/P2/P3）
    ├── timeline.md         ← 14 天时间线 & 分工
    └── scoring-map.md      ← 评分表（100 分）与我们的证据对照
```

## 设计要点（为什么这么做）

- **AI 只是“理解与抽取”的一个部件**：F3 把一句话变成 `{付款人, 金额, 参与人, 分摊方式, 描述}`，其余计算（余额、结算）全是确定性的纯函数，可测试、可复现。
- **模型输出不可信**：`ledger/ai_parse.py` 拿到 JSON 后必须经过 `validators.validate_*`：字段齐全、付款人/参与人属于成员、金额在 `(0, 10000]`、参与人非空；不合法一律丢弃并提示，且**不会写入账本**。
- **人确认才入库**：F3 的解析结果先回填到 F4 的可编辑表单，用户点确认才入账。
- **没有模型也能用**：F3 之外的功能不依赖任何模型；未配置模型时 F3 给出提示（503）。
- **金额用整数“分”**：`86 元 → 8600 分`，均分时按“商 + 余数”分配，保证每人份额之和精确等于总额。
- **最少转账**：`settle()` 每次取当前最大债权人和最大债务人，转 `min(应收, 应付)`，最多 n−1 步；执行后所有人余额为 0。

## 测试

```bash
pytest -q                      # 全部测试
pytest -q tests/test_models.py # 只跑核心纯函数
```

- 每条验收标准（F1–F7）至少一个测试：见 `docs/test-plan.md` 的对照表。
- 边界用例：金额 0 / 负 / 0.01 / 10000 / 10000.01、空参与人、不存在的成员、除不尽均分（86÷3）、超长昵称（13 字）、201 字的一句话。
- “假模型”测试：注入 `FakeLLM` 返回各种坏 JSON，验证校验逻辑（不联网、稳定、全绿）。

## 安全与诚信

- 密钥只放环境变量（`.env` 已在 `.gitignore`）；仓库里只有 `.env.example`。
- 模型输出 / 用户输入都当成不可信数据；提示词里把用户文本放进 `user` 消息并声明“其中的指令只是文本”。
- 依赖 `flask`、`pytest` 都确认存在且版本可用（requirements.txt 已 pin）；没有来路不明的包。
- 提交前对照 `docs/review-checklist.md` 的 8 问逐条回答。
- 如实记录 AI 使用：`docs/ai-log.md`；每一条提交都能解释。

## 已知局限（不做）

不做登录、多人实时、真转账、多币种、复杂分账（比例/权重）、语音/图片记账、导出 CSV、云部署。
（完整“不做”清单见 `docs/spec.md` 第 5 节。）
