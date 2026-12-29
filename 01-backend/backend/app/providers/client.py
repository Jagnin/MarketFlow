"""One non-streaming chat completion. No tools, redirects, fallback or retries."""

import json
from dataclasses import dataclass

import httpx2 as httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .catalog import MAX_OUTPUT, Provider

MAX_RESPONSE = 2 * 1024 * 1024


class Usage(BaseModel):
    model_config = ConfigDict(strict=True)
    prompt_tokens: int = Field(ge=0, le=2_000_000)
    completion_tokens: int = Field(ge=0, le=2_000_000)

    def cost(self, provider: Provider) -> int:
        return provider.cost(self.prompt_tokens, self.completion_tokens)


@dataclass(frozen=True)
class Result:
    body: str | None = None
    usage: Usage | None = None
    error: str = ""


REJECTED = {
    400: "请求格式被拒绝，请核对模型配置。",
    401: "密钥验证失败（401），请核对所选供应商的 API Key 并在 .env 更新。",
    402: "账户余额不足，请先检查官方控制台。",
    403: "当前账户无权调用此模型。",
    422: "请求参数被拒绝，请检查输入。",
    429: "请求过于频繁，请稍后再试。",
}


def rejection(status: int) -> str:
    return "文本服务" + REJECTED.get(status, "服务暂时不可用，请先核对官方用量。")


def headers(provider: Provider) -> dict[str, str]:
    if not provider.enabled or (not provider.local and not provider.key):
        raise ValueError("Disabled text provider")
    if provider.local:
        return {}
    return {"Authorization": f"Bearer {provider.key}"}


def exchange(provider: Provider, payload: dict | None = None) -> tuple[int, dict]:
    """Read a bounded JSON response. Ignore every error body and redirect target."""
    check = payload is None
    url = provider.destination + ("/models" if check else "/chat/completions")
    timeout = 10 if check else 120 if provider.local else 60
    with (
        httpx.Client(
            timeout=httpx.Timeout(timeout, connect=8), trust_env=False, follow_redirects=False
        ) as client,
        client.stream(
            "GET" if check else "POST", url, headers=headers(provider), json=payload
        ) as response,
    ):
        if response.status_code != 200:
            return response.status_code, {}
        data = bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            if len(data) + len(chunk) > MAX_RESPONSE:
                raise ValueError("Oversized model response")
            data.extend(chunk)
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Expected object")
    return 200, result


def check_model(provider: Provider) -> str | None:
    """Verify only the configured identifier. Never return the remote inventory."""
    try:
        status, data = exchange(provider)
        if status != 200:
            return rejection(status)
        models = data["data"]
        if not isinstance(models, list):
            return "模型列表格式异常，请核对服务接口。"
        if any(isinstance(m, dict) and m.get("id") == provider.model for m in models):
            return None
        if provider.id == "deepseek":
            return "密钥验证通过，但模型列表中没有 DeepSeek Flash。"
        return "服务已响应，但列表中没有配置的模型，请核对模型标识。"
    except httpx.TimeoutException:
        return "等待文本服务超时，请检查服务状态。"
    except httpx.HTTPError:
        return "查询模型列表失败，请检查地址和服务状态。"
    except ValueError, KeyError, TypeError, RecursionError:
        return "无法解析服务返回的模型列表。"


def parse(payload: dict, provider: Provider) -> Result:
    try:
        usage = Usage.model_validate(payload.get("usage"))
    except ValidationError:
        usage = None

    try:
        choice = payload["choices"][0]
        if choice["finish_reason"] == "length":
            return Result(usage=usage, error="生成超过长度限制，未保存截断的稿件。")
        body = choice["message"]["content"]
        if choice["finish_reason"] == "stop" and isinstance(body, str) and body.strip():
            if provider.key and provider.key in body:
                return Result(usage=usage, error="模型回复包含敏感内容，未保存。")
            if len(body) <= 16_000:
                return Result(body=body.strip(), usage=usage)
    except KeyError, TypeError, IndexError:
        pass
    return Result(usage=usage, error="模型没有返回完整正文，未保存草稿。")


def complete(
    provider: Provider, prompt: list[dict[str, str]], *, max_tokens: int = MAX_OUTPUT
) -> Result:
    payload = {
        "model": provider.model,
        "messages": prompt,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if provider.id == "deepseek":
        payload["thinking"] = {"type": "disabled"}
    try:
        status, data = exchange(provider, payload)
        if status != 200:
            return Result(error=rejection(status))
        return parse(data, provider)
    except httpx.TimeoutException:
        return Result(error="等待文本服务超时，请核对服务状态和用量。")
    except httpx.HTTPError:
        return Result(error="连接文本服务失败，请检查服务状态和用量。")
    except ValueError, AttributeError, RecursionError:
        return Result(error="无法解析模型回复，请核对服务状态和用量。")
