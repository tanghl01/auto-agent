"""Provider presets and run-time selection for hosted language models."""

from dataclasses import dataclass
import os
import re
from typing import Any


@dataclass(frozen=True)
class ApiProvider:
    label: str
    key_vars: tuple[str, ...]
    base_url: str
    models: tuple[str, ...]


API_PROVIDERS = {
    "openai": ApiProvider("OpenAI", ("OPENAI_API_KEY",), "https://api.openai.com/v1",
                          ("gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-sol", "gpt-5.6-sol",
                           "gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.5", "gpt-5.4-mini")),
    "anthropic": ApiProvider("Anthropic Claude", ("ANTHROPIC_API_KEY",), "https://api.anthropic.com/v1",
                             ("claude-sonnet-4-6", "claude-sonnet-5", "claude-opus-5", "claude-haiku-4-5-20251001")),
    "gemini": ApiProvider("Google Gemini", ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
                         "https://generativelanguage.googleapis.com/v1beta/openai",
                         ("gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon")),
    "deepseek": ApiProvider("DeepSeek", ("DEEPSEEK_API_KEY",), "https://api.deepseek.com",
                           ("deepseek-flash", "deepseek-v4-pro")),
    "qwen": ApiProvider("通义千问 · 百炼", ("DASHSCOPE_API_KEY",), "https://dashscope.aliyuncs.com/compatible-mode/v1",
                       ("qwen-plus", "qwen-flash", "qwen-max", "qwen4-max")),
    "kimi": ApiProvider("Kimi · Moonshot", ("MOONSHOT_API_KEY",), "https://api.moonshot.cn/v1",
                       ("kimi-k3.1-pro", "kimi-k3", "kimi-k3.1-pro-highspeed")),
    "glm": ApiProvider("智谱 GLM", ("ZHIPUAI_API_KEY", "ZHIPU_API_KEY"), "https://open.bigmodel.cn/api/paas/v4",
                      ("glm-5.1", "glm-5", "glm-4.7-flash")),
    "doubao": ApiProvider("豆包 · 火山方舟", ("ARK_API_KEY",), "https://ark.cn-beijing.volces.com/api/v3",
                         ("doubao-seed-2-1-pro-260915",)),
    "minimax": ApiProvider("MiniMax", ("MINIMAX_API_KEY",), "https://api.minimax.cn/v1",
                          ("MiniMax-M3.1-Flash", "MiniMax-M3")),
    "mistral": ApiProvider("Mistral", ("MISTRAL_API_KEY",), "https://api.mistral.ai/v1",
                          ("mistral-large-latest", "mistral-small-latest")),
    "xai": ApiProvider("xAI Grok", ("XAI_API_KEY",), "https://api.x.ai/v1",
                       ("grok-4.7", "grok-4.5-latest", "grok-4.3-latest")),
    "openrouter": ApiProvider("OpenRouter", ("OPENROUTER_API_KEY",), "https://openrouter.ai/api/v1",
                             ("openai/gpt-6.2-sol", "anthropic/claude-sonnet-5", "google/gemini-4-hydrogen",
                              "openai/gpt-5.4-mini")),
    "ollama": ApiProvider("本地 Ollama", (), "http://127.0.0.1:11434/v1",
                          ("qwen3:8b", "deepseek-r1:8b", "qwen2.5-coder:7b")),
    "local": ApiProvider("本地兼容接口", (), "http://127.0.0.1:1234/v1", ("local-model",)),
}


def provider_for_backend(backend: str | None) -> str | None:
    if backend == "gpt-api":
        return "openai"
    if backend and backend.endswith("-api"):
        provider = backend.removesuffix("-api")
        if provider in API_PROVIDERS:
            return provider
    return None


def provider_settings(llm: dict[str, Any], provider: str) -> dict[str, Any]:
    preset = API_PROVIDERS[provider]
    configured = llm.get(provider, {})
    api_key = next((key for name in preset.key_vars if (key := os.getenv(name))), None)
    url_variable = {"ollama": "ARA_OLLAMA_URL", "local": "ARA_LOCAL_BASE_URL"}.get(provider)
    base_url = os.getenv(url_variable) if url_variable else None
    default_config = {key: value for key, value in configured.items() if value is not None and value != ""}
    if provider == "ollama":
        # Legacy Ollama configuration uses the native endpoint without /v1.
        default_config["base_url"] = (base_url or default_config.get("base_url", preset.base_url)).rstrip("/")
        if not default_config["base_url"].endswith("/v1"):
            default_config["base_url"] += "/v1"
    elif base_url:
        default_config["base_url"] = base_url
    return {
        "base_url": preset.base_url,
        "model": preset.models[0],
        **default_config,
        "api_key": api_key or configured.get("api_key") or "",
    }


def configure_api_model(cfg: dict[str, Any], provider: str | None, model: str | None) -> tuple[str | None, str | None]:
    """Apply the chosen provider and pin its model before launching a run."""
    llm = cfg.setdefault("llm", {})
    if provider is not None and provider not in API_PROVIDERS:
        raise ValueError(f"Unknown model provider: {provider}")
    provider = provider or provider_for_backend(llm.get("backend"))
    if provider is None:
        if model is not None:
            raise ValueError("Select an API provider before specifying a model.")
        return None, None
    settings = provider_settings(llm, provider)
    preset = API_PROVIDERS[provider]
    if llm.get("disable_api_backends"):
        raise ValueError("Model API backends are disabled in this configuration.")
    if preset.key_vars and not settings["api_key"]:
        raise ValueError(f"{preset.label} API key is missing. Set {' or '.join(preset.key_vars)} on the server.")
    model = settings["model"] if model is None else model
    if isinstance(model, str):
        model = model.strip()
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/@+\-]{0,199}", model):
        raise ValueError("Enter a valid API model ID or inference endpoint ID.")
    llm["backend"] = f"{provider}-api"
    llm.setdefault(provider, {})["model"] = model
    return provider, model


def api_model_selection(llm: dict[str, Any]) -> dict[str, str] | None:
    provider = provider_for_backend(llm.get("backend"))
    if provider is None:
        return None
    settings = provider_settings(llm, provider)
    return {"provider": provider, "model": settings["model"]}


def provider_catalog(llm: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": provider,
            "label": preset.label,
            "models": list(dict.fromkeys((settings["model"], *preset.models))),
            "configured": (not preset.key_vars or bool(settings["api_key"])) and not llm.get("disable_api_backends"),
            "key_env": " / ".join(preset.key_vars),
            "local": not preset.key_vars,
        }
        for provider, preset in API_PROVIDERS.items()
        for settings in (provider_settings(llm, provider),)
    ]
