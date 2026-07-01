# agent-gateway

Dynamic Agent Workflow Gateway — 一個 FastAPI 服務,接收程式碼生成請求後,自動判斷該交給本地模型(LM Studio)還是雲端 Claude API 處理,並在本地產出的程式碼未通過驗證時自動 fallback 到雲端。

完整架構、資料流、各模組現況與已知限制請見 [AGENTS.md](./AGENTS.md)。

## 環境需求

- [uv](https://docs.astral.sh/uv/)(管理 Python 版本與依賴)
- 本地推論服務(如 [LM Studio](https://lmstudio.ai/)),監聽 `http://127.0.0.1:1234/v1`

## 快速開始

```bash
# 安裝依賴(會自動建立 .venv 並使用 .python-version 指定的 Python 3.12)
uv sync

# 啟動開發伺服器
uv run uvicorn app.main:app --reload --port 8000
```

啟動後可呼叫:

```bash
curl -X POST http://127.0.0.1:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Write a simple python function that adds two numbers", "file_type": "python"}'
```

## 專案結構

```
app/
├── main.py               # FastAPI app、路由判斷 → 生成 → 驗證 → fallback 主流程
├── schemas.py             # TaskRequest / TaskResponse
├── config.py              # (預留)設定管理
├── router.py              # (預留)路由拆分
└── services/
    ├── llm_service.py      # 本地/雲端 LLM 呼叫與路由判斷
    └── verify_service.py   # 產出程式碼的驗證閘門
```
