# app/services/llm_service.py
from openai import AsyncOpenAI
import json
import re

def _strip_code_fence(text: str) -> str:
    match = re.search(r"```(?:\w+)?\n(.*)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()

class LLMService:
    def __init__(self):
        # 本地 MLX 或 LM Studio 的 Endpoint
        self.local_client = AsyncOpenAI(base_url="http://127.0.0.1:1234/v1", api_key="local")
        # 雲端 Claude API (透過相容 OpenAI 格式的中介或專用 SDK，此處以 AsyncOpenAI 示意)
        self.cloud_client = AsyncOpenAI(base_url="https://api.anthropic.com/v1", api_key="your-api-key")

    async def predict_route(self, task_prompt: str) -> str:
        """讓本地 Qwen 擔任守門員，決定任務分流"""
        system_prompt = (
            "You are a code task router. Analyze the user request.\n"
            "Respond ONLY with a JSON object containing the key 'route'.\n"
            "Value must be either 'LOCAL' or 'CLOUD'.\n"
            "Choose LOCAL for: single function refactor, unit tests, docstrings, boilerplate, simple UI styles.\n"
            "Choose CLOUD for: system architecture, DB schema/migrations, complex transactions, multi-file changes."
        )
        try:
            response = await self.local_client.chat.completions.create(
                model="qwen/qwen3.5-9b",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": task_prompt}
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "route_decision",
                        "schema": {
                            "type": "object",
                            "properties": {"route": {"type": "string", "enum": ["LOCAL", "CLOUD"]}},
                            "required": ["route"]
                        }
                    }
                }
            )
            message = response.choices[0].message
            # LM Studio 的 thinking 模型會把最終答案放進 reasoning_content，content 反而是空的
            raw = message.content or getattr(message, "reasoning_content", None) or ""
            res_json = json.loads(raw)
            return res_json.get("route", "LOCAL")
        except Exception:
            return "CLOUD" # 發生異常時，安全降級至雲端

    async def generate_local(self, prompt: str) -> tuple[str, dict]:
        response = await self.local_client.chat.completions.create(
            model="qwen/qwen3.5-9b",
            messages=[{"role": "user", "content": prompt}]
        )
        usage = response.usage.model_dump() if response.usage else {}
        return _strip_code_fence(response.choices[0].message.content), usage

    async def generate_cloud(self, prompt: str) -> tuple[str, dict]:
        response = await self.cloud_client.chat.completions.create(
            model="claude-3-5-sonnet",
            messages=[{"role": "user", "content": prompt}]
        )
        usage = response.usage.model_dump() if response.usage else {}
        return response.choices[0].message.content, usage