"""Small BYOK AI helper for ChessField.

API keys are stored in the operating system credential store through keyring.
This module never writes keys to project files or prints/logs request headers.
"""
from __future__ import annotations

import re
from typing import Any

import keyring
import requests

SERVICE_NAME = "ChessField"
TIMEOUT = (5, 30)  # connect timeout, read timeout

# Only accept the native OS credential stores. In particular, this rejects
# file-based keyring backends that might otherwise persist secrets as files.
_SYSTEM_KEYRING_MODULES = (
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
)

# Fixed official HTTPS URLs. Keep these constants under developer control.
PROVIDERS: dict[str, dict[str, str]] = {
    "openai": {
        "name": "ChatGPT · OpenAI",
        "model": "gpt-6.2-sol",
        "url": "https://api.openai.com/v1/responses",
        "auth_header": "Authorization",
        "auth_prefix": "Bearer ",
    },
    "gemini": {
        "name": "Gemini · Google",
        "model": "gemini-3.8-flash",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "auth_header": "x-goog-api-key",
        "auth_prefix": "",
    },
    "claude": {
        "name": "Claude · Anthropic",
        "model": "claude-opus-5-6",
        "url": "https://api.anthropic.com/v1/messages",
        "auth_header": "x-api-key",
        "auth_prefix": "",
    },
    "ollama": {
        "name": "Ollama · Local LLM",
        "model": "llama3.2",
        "url": "http://127.0.0.1:11434/api/chat",
        "auth_header": "",
        "auth_prefix": "",
    },
}

# These are examples that can be selected quickly. The model field remains
# editable so users can enter newer IDs or a model name installed in Ollama.
MODEL_OPTIONS: dict[str, tuple[str, ...]] = {
    "openai": ("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna"),
    "gemini": ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview"),
    "claude": ("claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5", "claude-fable-5-2"),
    "ollama": ("llama3.2", "qwen3", "gemma3", "mistral"),
}

class AssistantError(RuntimeError):
    """Safe user-facing error that never includes a key or auth headers."""


def _ensure_system_keyring() -> None:
    """Refuse to store credentials through a non-native/file keyring backend."""
    try:
        backend_module = type(keyring.get_keyring()).__module__
    except Exception:
        raise AssistantError("The OS credential store is unavailable.") from None
    if not any(backend_module.startswith(prefix) for prefix in _SYSTEM_KEYRING_MODULES):
        raise AssistantError(
            "A native OS credential store is required. Configure Windows Credential Manager, macOS Keychain, or Linux Secret Service."
        )


def _provider(provider: str) -> dict[str, str]:
    try:
        return PROVIDERS[provider.lower()]
    except (AttributeError, KeyError):
        raise AssistantError("Unknown AI provider.") from None


def provider_name(provider: str) -> str:
    """Display label for a provider selector or assistant header."""
    return _provider(provider)["name"]


def model_options(provider: str) -> tuple[str, ...]:
    """Known model suggestions; the UI may also accept a custom model ID."""
    provider = provider.lower()
    _provider(provider)
    return MODEL_OPTIONS[provider]


def default_model(provider: str) -> str:
    return _provider(provider)["model"]


def validate_model_name(model: str) -> str:
    """Limit model identifiers to safe characters before putting them in URLs."""
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,120}", model):
        raise AssistantError("Enter a valid model name using letters, numbers, dots, underscores, or hyphens.")
    return model


def save_api_key(provider: str, key: str) -> None:
    """Save the user's key in the OS credential manager/keychain."""
    _provider(provider)
    if provider.lower() == "ollama":
        raise AssistantError("Ollama runs locally and does not use an API key.")
    cleaned = key.strip()
    if not cleaned:
        raise AssistantError("Enter an API key first.")
    try:
        _ensure_system_keyring()
        keyring.set_password(SERVICE_NAME, provider.lower(), cleaned)
    except AssistantError:
        raise
    except Exception:
        raise AssistantError("Could not save the key in the OS credential store.") from None


def delete_api_key(provider: str) -> None:
    """Remove a saved provider key from the OS credential manager/keychain."""
    _provider(provider)
    if provider.lower() == "ollama":
        return
    try:
        _ensure_system_keyring()
        keyring.delete_password(SERVICE_NAME, provider.lower())
    except keyring.errors.PasswordDeleteError:
        return
    except Exception:
        raise AssistantError("Could not remove the key from the OS credential store.") from None


def mask_key(key: str | None) -> str:
    """Return a display-only mask such as 'sk-a...9a4f'."""
    if not key or len(key) < 9:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def get_masked_api_key(provider: str) -> str:
    """Get only a masked representation for the settings UI."""
    _provider(provider)
    if provider.lower() == "ollama":
        return "Not required (local)"
    try:
        _ensure_system_keyring()
        key = keyring.get_password(SERVICE_NAME, provider.lower())
    except AssistantError:
        raise
    except Exception:
        raise AssistantError("Could not read the OS credential store.") from None
    if key is None:
        return "Not set"
    return mask_key(key)


def _request_body(provider: str, prompt: str, instructions: str, model: str) -> dict[str, Any]:
    cfg = _provider(provider)
    provider = provider.lower()
    if provider == "openai":
        return {"model": model, "instructions": instructions, "input": prompt}
    if provider == "gemini":
        return {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 1200},
        }
    if provider == "ollama":
        return {
            "model": model,
            "stream": False,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
        }
    return {
        "model": model,
        "max_tokens": 1200,
        "system": instructions,
        "messages": [{"role": "user", "content": prompt}],
    }


def _extract_text(provider: str, data: dict[str, Any]) -> str:
    provider = provider.lower()
    if provider == "openai":
        pieces = []
        for item in data.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                        pieces.append(part["text"])
        return "\n".join(pieces).strip()
    if provider == "gemini":
        candidates = data.get("candidates") or []
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            return "\n".join(part.get("text", "") for part in parts if isinstance(part.get("text"), str)).strip()
        return ""
    if provider == "ollama":
        return data.get("message", {}).get("content", "").strip()
    blocks = data.get("content", [])
    return "\n".join(block.get("text", "") for block in blocks if block.get("type") == "text").strip()


def ask_assistant(
    prompt: str,
    provider: str = "openai",
    *,
    model: str | None = None,
    instructions: str = "You are a helpful assistant inside ChessField, a desktop chess app. Be clear, concise, and honest.",
) -> str:
    """Send one HTTPS request and return only the provider's text response.

    The API key exists in a local variable only during this call. Errors are
    deliberately generic so request objects, credentials, and auth headers are
    not copied into UI messages or logs.
    """
    provider = provider.lower()
    cfg = _provider(provider)
    model = validate_model_name(model or cfg["model"])
    if not isinstance(prompt, str) or not prompt.strip():
        raise AssistantError("Enter a message first.")

    api_key = None
    if provider != "ollama":
        try:
            _ensure_system_keyring()
            api_key = keyring.get_password(SERVICE_NAME, provider)
        except AssistantError:
            raise
        except Exception:
            raise AssistantError("Could not read the OS credential store.") from None
        if not api_key:
            raise AssistantError(f"No {cfg['name']} API key is saved.")

    headers = {"Content-Type": "application/json"}
    if cfg["auth_header"]:
        headers[cfg["auth_header"]] = cfg["auth_prefix"] + api_key
    if provider == "claude":
        headers["anthropic-version"] = "2023-06-01"
    body = _request_body(provider, prompt.strip(), instructions, model)
    url = cfg["url"].format(model=model)

    try:
        response = requests.post(
            url,
            headers=headers,
            json=body,
            timeout=TIMEOUT,
            verify=True,
            allow_redirects=False,
        )
    except requests.exceptions.RequestException:
        raise AssistantError("Network request failed. Check your connection and try again.") from None
    finally:
        # Drop our local references as soon as the HTTP operation is complete.
        if cfg["auth_header"]:
            headers.pop(cfg["auth_header"], None)
        api_key = None

    if not 200 <= response.status_code < 300:
        raise AssistantError(f"{cfg['name']} returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError:
        raise AssistantError("The provider returned an unreadable response.") from None
    answer = _extract_text(provider.lower(), data)
    if not answer:
        raise AssistantError("The provider returned no text response.")
    return answer


COACH_LEVELS: dict[str, str] = {
    "beginner": "Use very simple language. Explain one main lesson at a time and define chess terms.",
    "club": "Give a club-level review. Prioritize the most important tactical and positional moments, with practical alternatives.",
    "advanced": "Give a detailed advanced review. Discuss candidate moves, calculation, strategic plans, and endgame technique where relevant.",
}

COACH_INSTRUCTIONS = """You are ChessField's chess coach. Review only the game data supplied by the user.
Be supportive, specific, and educational. Never invent a move, evaluation, or engine result.
If the notation is incomplete or invalid, say what is missing. Refer to moves by move number and SAN.
Focus on the player's chosen side. Give a short overall summary, then the most instructive moments,
explain why each mattered, and suggest a practical improvement. Do not reveal hidden chain-of-thought.
"""


def build_coach_prompt(pgn: str, difficulty: str = "club", question: str = "") -> tuple[str, str]:
    """Build the system instructions and user prompt for the future Coach panel."""
    try:
        level = COACH_LEVELS[difficulty.lower()]
    except (AttributeError, KeyError):
        raise AssistantError("Choose beginner, club, or advanced coach level.") from None
    if not isinstance(pgn, str) or not pgn.strip():
        raise AssistantError("The game notation is empty.")
    prompt = (
        f"Difficulty: {difficulty.lower()}\n{level}\n\n"
        f"Game PGN or move list:\n{pgn.strip()}\n\n"
        f"Player question:\n{question.strip() if question else 'Give me a useful review of my game.'}"
    )
    return COACH_INSTRUCTIONS, prompt
