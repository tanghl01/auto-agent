"""OpenAI-compatible text inference for locked proof search."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROVIDERS = {
    "ollama": ("ARA_OLLAMA_URL", "http://127.0.0.1:11434/v1", ""),
    "local": ("ARA_LOCAL_BASE_URL", "http://127.0.0.1:1234/v1", "AMRA_LOCAL_API_KEY"),
    "openai": ("AMRA_OPENAI_URL", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    "deepseek": ("AMRA_DEEPSEEK_URL", "https://api.deepseek.com", "DEEPSEEK_API_KEY"),
}


def model_api_settings(provider: str) -> tuple[str, str]:
    url_env, default_url, key_env = PROVIDERS[provider]
    url = os.environ.get(url_env, default_url).rstrip("/")
    if provider == "ollama" and not url.endswith("/v1"):
        url += "/v1"
    key = os.environ.get(key_env, "") if key_env else ""
    if provider in {"openai", "deepseek"} and not key:
        raise ValueError(f"Missing {key_env}.")
    return url, key


def request_proof(prompt: str, *, provider: str, model: str, timeout: float) -> str:
    url, key = model_api_settings(provider)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    message = {"role": "user", "content": prompt}
    if provider == "openai":
        suffix = "responses"
        payload = {"model": model, "input": [message], "max_output_tokens": 4096}
    else:
        suffix = "chat/completions"
        payload = {"model": model, "messages": [message], "max_tokens": 4096}
    request = Request(f"{url}/{suffix}", data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read(2_000_000))
    except HTTPError as exc:
        raise ValueError(f"Model provider {provider} returned HTTP {exc.code}.") from None
    except (URLError, OSError) as exc:
        raise ValueError(f"Could not reach model provider {provider}.") from exc
    if provider == "openai":
        text = data.get("output_text") or "\n".join(
            part.get("text", "") for item in data.get("output", []) if item.get("type") == "message"
            for part in item.get("content", []) if part.get("type") == "output_text"
        )
    else:
        choices = data.get("choices") or []
        text = choices[0].get("message", {}).get("content") if choices else None
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Model returned no proof text.")
    return text.strip()
