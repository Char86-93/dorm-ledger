# 本地大模型（Ollama）接入与实测记录

> 用途：让 F3「一句话记账」用**本地 Ollama** 跑起来 —— 免费、数据不出本机。
> 本文件记录：安装方式、`.env` 配置、踩过的坑、以及一次真实调用的结果。

## 1. 安装（Windows）

- 官网下载：<https://ollama.com/download/windows>（下载链接实际重定向到 GitHub Releases）
- **国内访问 GitHub 慢/超时**时，用镜像前缀（本机就是这样下成功的）：

  ```text
  https://gh-proxy.com/https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe
  ```

  约 2.0 GB，几十秒下完；下载后可静默安装：

  ```powershell
  .\OllamaSetup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
  ```

- 装好后：程序在 `%LOCALAPPDATA%\Programs\Ollama\`；`ollama app` 在托盘运行，服务监听 `127.0.0.1:11434`。
- 拉模型：

  ```powershell
  ollama pull qwen3:8b
  ```

  `qwen3:8b` 约 5.2 GB（本机约 4 分钟）。
- 本机实测环境：Ollama 0.40.26 · qwen3:8b（id `500a1f067a9f`）· RTX 5050 Laptop GPU。

检查：

```powershell
ollama list
curl http://127.0.0.1:11434/api/tags
```

## 2. `.env` 配置（项目根目录）

```dotenv
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen3:8b
LLM_THINK=false
LLM_TIMEOUT=180
```

- `LLM_API_KEY` 对 Ollama 只是占位（随便填）。
- **`LLM_THINK=false` 很关键**：qwen3 是“思考模型”，默认会先输出一大段推理。实测一条
  “只回复两个字：好的”：默认 **113.9 s**；加上 `"think": false` 后 **11.6 s**。
  本项目的 `chat_completion()` 在 `LLM_THINK=false` 时会附带 `"think": false`（仅 Ollama 支持；云端 API 不要设）。
- `LLM_TIMEOUT`：等模型回复的最长秒数，默认 60；本地模型建议 180。
- `.env` 已在 `.gitignore` 中，**不会提交**；仓库里只有 `.env.example`。

## 3. 真实调用实测（2026-12-29）

成员：小A、小B、小C、小D；`me = 小A`。

请求：

```json
POST /api/parse
{"text": "昨天我垫了 86 块外卖，四个人平分", "me": "小A"}
```

- 耗时：**5.2 s**
- 返回的候选（未入账）：

```json
{"amount": "86.00", "amount_cents": 8600, "date": "2026-12-29",
 "desc": "外卖费用四人平分", "payer": "小A",
 "participants": ["小A", "小B", "小C", "小D"], "split": "equal"}
```

- 确认前：`entries = 0`（F4：解析不入账）→ 确认后：
  - 余额：小A **+64.50**，小B / 小C / 小D 各 **−21.50**（合计 0）
  - 结算：小B → 小A ¥21.50 · 小C → 小A ¥21.50 · 小D → 小A ¥21.50

结论：本地模型可用；输出经过 `validate_parsed_entry` 校验才进入确认表单，再由用户确认入账。

## 4. 换模型 / 常见问题

- 换更小的快模型：`ollama pull qwen3:4b`，把 `LLM_MODEL` 改成 `qwen3:4b`（`LLM_THINK=false` 照旧）。
- 首次调用会加载模型，比后续慢；之后几秒内返回。
- 若报 `未配置模型：请设置 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL`：检查 `.env` 是否在项目根目录（`app.py` 同级）。
- 若报 `调用模型失败`：确认 `ollama app` 在托盘运行、`curl http://127.0.0.1:11434/api/tags` 能返回模型列表。
- 若觉得慢：确认 `LLM_THINK=false` 已生效（不然会 1~2 分钟）。
