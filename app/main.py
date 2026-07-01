# app/main.py
import time
from fastapi import FastAPI, HTTPException
from app.schemas import TaskRequest, TaskResponse
from app.services.llm_service import LLMService
from app.services.verify_service import VerifyService
from app.services.usage_logger import log_usage

app = FastAPI(title="Dynamic Agent Workflow Gateway")
llm_service = LLMService()

@app.post("/v1/chat/completions", response_model=TaskResponse)
async def handle_agent_task(request: TaskRequest):
    user_prompt = request.prompt
    file_type = request.file_type # e.g., "python", "typescript"
    start = time.monotonic()
    route = None

    try:
        # 1. 動態路由判斷
        route = await llm_service.predict_route(user_prompt)

        if route == "LOCAL":
            print("🤖 [Route] 任務分配至本地端模型...")
            code, local_usage = await llm_service.generate_local(user_prompt)

            # 2. 進入驗證閘門
            is_valid, error_msg = await VerifyService.verify_code(code, file_type)
            if is_valid:
                print("✅ [Verify] 本地程式碼驗證通過！")
                log_usage(
                    route="LOCAL", dispatcher="LOCAL", status="success",
                    file_type=file_type, fallback=False, prompt_chars=len(user_prompt),
                    latency_ms=round((time.monotonic() - start) * 1000),
                    usage={"local": local_usage},
                )
                return TaskResponse(status="success", dispatcher="LOCAL", code=code)

            # 3. 驗證失敗，自動觸發 Fallback 降級機制
            print(f"❌ [Verify] 本地代碼驗證失敗。原因：{error_msg}")
            print("🚀 [Fallback] 啟動自動降級，轉發至雲端 Claude API...")

            fallback_prompt = (
                f"User Task: {user_prompt}\n\n"
                f"The local model generated code that FAILED verification.\n"
                f"Verification Error:\n{error_msg}\n\n"
                f"Please fix the bugs and provide the high-quality corrected code:\n{code}"
            )
            cloud_code, cloud_usage = await llm_service.generate_cloud(fallback_prompt)
            log_usage(
                route="LOCAL", dispatcher="CLOUD", status="fallback_success",
                file_type=file_type, fallback=True, verify_error=error_msg,
                prompt_chars=len(user_prompt),
                latency_ms=round((time.monotonic() - start) * 1000),
                usage={"local": local_usage, "cloud": cloud_usage},
            )
            return TaskResponse(status="fallback_success", dispatcher="CLOUD", code=cloud_code)

        else:
            print("☁️ [Route] 複雜任務，直接分配至雲端 Claude API...")
            cloud_code, cloud_usage = await llm_service.generate_cloud(user_prompt)
            log_usage(
                route="CLOUD", dispatcher="CLOUD", status="success",
                file_type=file_type, fallback=False, prompt_chars=len(user_prompt),
                latency_ms=round((time.monotonic() - start) * 1000),
                usage={"cloud": cloud_usage},
            )
            return TaskResponse(status="success", dispatcher="CLOUD", code=cloud_code)

    except Exception as exc:
        log_usage(
            route=route, dispatcher=None, status="error",
            file_type=file_type, fallback=False, prompt_chars=len(user_prompt),
            latency_ms=round((time.monotonic() - start) * 1000),
            error=str(exc),
        )
        raise HTTPException(status_code=500, detail=str(exc))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
