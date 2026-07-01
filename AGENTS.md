# agent-gateway

## 目的

`agent-gateway` 是一個 **動態任務路由閘道(Dynamic Agent Workflow Gateway)**。它接收程式碼生成請求,自動判斷該任務適合交給「本地模型」還是「雲端 Claude API」處理,目標是在成本/速度與品質之間取得平衡:簡單任務盡量在本地解決,複雜任務才動用雲端 API,且本地產出的結果會先經過自動驗證,失敗時無縫降級到雲端重新生成。

## 架構與資料流

```
Client
  │  POST /v1/chat/completions  { prompt, file_type }
  ▼
app/main.py  (FastAPI)
  │
  ├─ 1. LLMService.predict_route(prompt)
  │      本地模型(Qwen)擔任「守門員」,判斷 route = LOCAL | CLOUD
  │      (連線或解析失敗時,安全降級為 CLOUD)
  │
  ├─ 2a. route == LOCAL
  │      LLMService.generate_local(prompt) → 本地產生程式碼
  │      → VerifyService.verify_code(code, file_type) 驗證閘門
  │          ├─ 驗證通過 → 回傳 status=success, dispatcher=LOCAL
  │          └─ 驗證失敗 → 組合 fallback_prompt(含錯誤訊息)
  │                        → LLMService.generate_cloud(...)
  │                        → 回傳 status=fallback_success, dispatcher=CLOUD
  │
  └─ 2b. route == CLOUD
         LLMService.generate_cloud(prompt) → 直接雲端生成
         → 回傳 status=success, dispatcher=CLOUD
```

## 模組職責

| 檔案 | 職責 | 現況 |
|---|---|---|
| `app/main.py` | FastAPI app,定義 `/v1/chat/completions`,串接路由判斷 → 生成 → 驗證 → fallback 的完整流程 | 已實作 |
| `app/schemas.py` | Pydantic 請求/回應模型:`TaskRequest{prompt, file_type}`、`TaskResponse{status, dispatcher, code}` | 已實作(最小可用版本) |
| `app/services/llm_service.py` | `LLMService`:封裝本地與雲端兩個 LLM client,提供 `predict_route`(路由判斷)、`generate_local`、`generate_cloud` | 本地端(LM Studio + `qwen/qwen3.5-9b`)已驗證可完整跑通;雲端 client 仍為**佔位設定**(見下方「已知限制」) |
| `app/services/verify_service.py` | `VerifyService.verify_code`:目前針對 Python 用 `py_compile` 做語法檢查;TypeScript/JavaScript 尚未實作(直接視為通過) | 部分實作 |
| `app/services/usage_logger.py` | `log_usage()`:把每次請求的路由結果追加寫入 `logs/usage.jsonl`(JSONL,一行一筆) | 已實作 |
| `scripts/usage_report.py` | 讀取 `logs/usage.jsonl`,印出用量統計報表(狀態/路由/dispatcher 分布、fallback 比例、平均延遲、常見錯誤) | 已實作 |
| `app/config.py` | 預留給集中管理設定(如 API 金鑰、本地模型 endpoint)的模組 | 空檔案,尚未實作 |
| `app/router.py` | 預留給拆分路由(目前路由邏輯內嵌在 `main.py`) | 空檔案,尚未實作 |

## 技術棧與環境管理

- **Web 框架**:FastAPI + Uvicorn
- **LLM 呼叫**:透過 `openai` SDK(`AsyncOpenAI`)以 OpenAI 相容格式呼叫本地模型與雲端 API
- **驗證**:Python 內建 `py_compile` 做語法檢查(未來可擴充 ruff/flake8/eslint)
- **套件與虛擬環境**:由 [uv](https://docs.astral.sh/uv/) 管理
  - `.python-version` 釘選 **Python 3.12**(穩定版;原本釘 3.15 beta,因缺少套件預編譯 wheel 導致安裝卡住,已調整)
  - 依賴定義於 `pyproject.toml`,鎖定版本於 `uv.lock`
  - 常用指令:
    - `uv sync` — 安裝/同步依賴
    - `uv run uvicorn app.main:app --reload --port 8000` — 啟動開發伺服器
    - `uv add <package>` — 新增依賴

## 本地模型(LM Studio)串接筆記

實測時發現並修正了三個與 LM Studio 相容性有關的問題(`app/services/llm_service.py`):

1. **模型名稱寫死錯誤**:原本寫 `model="qwen-9b"`,但 LM Studio 實際載入的 id 是 `qwen/qwen3.5-9b`(用 `GET /v1/models` 查詢實際 id),名稱不符會直接連線逾時/失敗
2. **`response_format` 相容性**:LM Studio 的 OpenAI 相容端點不支援 `{"type": "json_object"}`,只接受 `json_schema` 或 `text`,已改為帶明確 schema 的 `json_schema` 格式
3. **thinking 模型的輸出位置**:`qwen/qwen3.5-9b` 是推理(thinking)模型,啟用 `json_schema` 時最終答案會落在 `message.reasoning_content` 而不是 `message.content`(content 會是空字串),`predict_route` 已加上 fallback 讀取邏輯
4. **Markdown code fence**:本地模型生成程式碼時習慣包一層 ` ```python ... ``` `,`VerifyService` 是直接把原始字串寫檔做語法檢查,fence 本身就會造成 SyntaxError、保證每次都驗證失敗、100% 觸發 CLOUD fallback,已在 `generate_local()` 加上 `_strip_code_fence()` 去除

修正後已用真實 LM Studio 實測 LOCAL 全流程成功案例(`🤖 [Route] → ✅ [Verify]`,回應 `status=success, dispatcher=LOCAL`)。

若之後更換本地模型或 LM Studio 版本,`model=` 字串與上述 quirks 可能需要重新確認。

## 用量紀錄(usage logging)

`app/main.py` 的 `handle_agent_task` 每次請求都會呼叫 `log_usage()`,把結果追加寫入 `logs/usage.jsonl`(此檔案已加入 `.gitignore`,不進版控,因為可能含 prompt 內容)。記錄的欄位包含:

- `route`(初步路由判斷)、`dispatcher`(最終服務來源)、`status`(`success` / `fallback_success` / `error`)
- `fallback`(是否觸發降級)、`verify_error`(驗證失敗原因)、`error`(請求例外訊息)
- `prompt_chars`、`latency_ms`、`usage`(本地/雲端各自的 token 用量,取自 API 回應的 `usage` 欄位)

整個 handler 包了一層 try/except,**連失敗的請求也會被記錄**(狀態記為 `error`),避免只看得到成功案例而忽略了實際失敗率。

跑 `uv run python scripts/usage_report.py` 可以看到統計報表(總請求數、狀態/路由/dispatcher 分布百分比、LOCAL fallback 到 CLOUD 的比例、平均延遲、最常見的驗證/請求錯誤)。

**目前實測結果**:因為 `cloud_client` 還是佔位金鑰,CLOUD 路徑的請求在報表裡會顯示成 `status=error`(401 Invalid Anthropic API Key),而不是真正的雲端用量數字——LOCAL 路徑(LM Studio)則會顯示真實的 token 用量。等 `cloud_client` 換成真實金鑰後,報表才會反映真正的雲端花費。

## 已知限制(範圍外,待後續開發)

- `cloud_client` 指向 `https://api.anthropic.com/v1` 但用的是 OpenAI 相容格式與佔位 API 金鑰(`"your-api-key"`)——**這不是 Anthropic 官方 API 的正確呼叫方式**,實測會收到 `401 Invalid Anthropic API Key`。實際串接 Claude API 需要改用 Anthropic 官方 SDK(或正確的相容層)並帶入真實金鑰,`model="claude-3-5-sonnet"` 這個 model id 也需要更新為目前有效的 Claude 模型 id
- `app/config.py`、`app/router.py` 目前是空檔案,尚未把設定與路由邏輯從 `main.py` 抽離
- `VerifyService` 對 JavaScript/TypeScript 檔案尚未實作實際驗證邏輯
