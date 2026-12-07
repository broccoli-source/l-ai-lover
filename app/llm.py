"""多模型接入：OpenAI 兼容接口 + 本地 Ollama，统一为流式输出。"""
import json

import httpx

TIMEOUT = httpx.Timeout(connect=15.0, read=300.0, write=30.0, pool=30.0)


def _openai_url(base: str) -> str:
    base = (base or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _ollama_url(base: str) -> str:
    base = (base or "").strip().rstrip("/")
    if base.endswith("/api/chat"):
        return base
    if base.endswith("/api"):
        return base + "/chat"
    return base + "/api/chat"


def _temperature(settings: dict) -> float:
    try:
        return max(0.0, min(1.5, float(settings.get("temperature", 0.9))))
    except (TypeError, ValueError):
        return 0.9


async def _stream_openai(settings: dict, messages: list[dict]):
    url = _openai_url(settings.get("api_base", ""))
    api_key = (settings.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("还没有填写 API Key，请先在「设置」里完成配置。")

    payload = {
        "model": settings.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": _temperature(settings),
        "stream": True,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", url, json=payload, headers=headers) as resp:
            if resp.status_code >= 400:
                detail = (await resp.aread()).decode("utf-8", "ignore")[:400]
                raise RuntimeError(f"模型接口返回 {resp.status_code}：{detail}")
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                content = (choices[0].get("delta") or {}).get("content")
                if content:
                    yield content


async def _stream_ollama(settings: dict, messages: list[dict]):
    url = _ollama_url(settings.get("ollama_base", ""))
    payload = {
        "model": settings.get("ollama_model") or "qwen2.5:7b",
        "messages": messages,
        "stream": True,
        "options": {"temperature": _temperature(settings)},
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        async with client.stream("POST", url, json=payload) as resp:
            if resp.status_code >= 400:
                detail = (await resp.aread()).decode("utf-8", "ignore")[:400]
                raise RuntimeError(f"Ollama 返回 {resp.status_code}：{detail}")
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("error"):
                    raise RuntimeError(f"Ollama 错误：{obj['error']}")
                content = (obj.get("message") or {}).get("content")
                if content:
                    yield content
                if obj.get("done"):
                    break


async def stream_reply(settings: dict, messages: list[dict]):
    """按配置选择模型，产出回复文本片段。"""
    if (settings.get("provider") or "openai") == "ollama":
        async for chunk in _stream_ollama(settings, messages):
            yield chunk
    else:
        async for chunk in _stream_openai(settings, messages):
            yield chunk


async def complete(settings: dict, messages: list[dict], temperature: float | None = None) -> str:
    """非流式对话，返回完整文本（用于多消息拆分）。"""
    temp = _temperature(settings) if temperature is None else temperature
    if (settings.get("provider") or "openai") == "ollama":
        url = _ollama_url(settings.get("ollama_base", ""))
        payload = {
            "model": settings.get("ollama_model") or "qwen2.5:7b",
            "messages": messages,
            "stream": False,
            "options": {"temperature": temp},
        }
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return (resp.json().get("message") or {}).get("content", "")

    url = _openai_url(settings.get("api_base", ""))
    api_key = (settings.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("还没有填写 API Key，请先在「设置」里完成配置。")
    payload = {
        "model": settings.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": temp,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code >= 400:
            detail = resp.text[:400]
            raise RuntimeError(f"模型接口返回 {resp.status_code}：{detail}")
        return (resp.json().get("choices") or [{}])[0].get("message", {}).get("content", "")


async def json_reply(settings: dict, messages: list[dict]) -> str:
    """非流式调用，用于好感度 / 记忆分析。"""
    if (settings.get("provider") or "openai") == "ollama":
        url = _ollama_url(settings.get("ollama_base", ""))
        payload = {
            "model": settings.get("ollama_model") or "qwen2.5:7b",
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.3},
        }
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return (resp.json().get("message") or {}).get("content", "")

    url = _openai_url(settings.get("api_base", ""))
    api_key = (settings.get("api_key") or "").strip()
    if not api_key:
        raise RuntimeError("未配置 API Key")
    payload = {
        "model": settings.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": 0.3,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return (resp.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
