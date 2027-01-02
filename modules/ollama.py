"""Client Ollama partagé par semantic et nl2script (bibliothèque standard).

Ce n'est pas une station du pipeline : seulement un outil pour parler au LLM.
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:3b"


class LLMError(Exception):
    """Ollama est injoignable ou sa réponse est inutilisable."""


def base_url() -> str:
    """Adresse d'Ollama, que le .env contienne ou non /api/chat à la fin."""
    url = os.getenv("OLLAMA_URL", DEFAULT_URL).strip().rstrip("/")
    return url.removesuffix("/api/chat")


def model_name() -> str:
    return os.getenv("OLLAMA_MODEL", DEFAULT_MODEL).strip()


def chat_json(prompt: str, schema: dict, timeout: float = 180) -> dict:
    """Envoie le prompt et renvoie le JSON du modèle, contraint par `schema`."""
    payload = {
        "model": model_name(),
        "messages": [{"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "options": {"temperature": 0},
    }
    request = urllib.request.Request(
        f"{base_url()}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            answer = json.loads(json.load(response)["message"]["content"])
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise LLMError(f"Ollama a répondu {e.code} : {detail}") from e
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise LLMError(f"Appel à Ollama impossible : {e}") from e
    if not isinstance(answer, dict):
        raise LLMError("La réponse du modèle n'est pas un objet JSON.")
    return answer


def is_ready(timeout: float = 1.0) -> bool:
    """Vrai si Ollama répond ET si le modèle configuré est installé."""
    try:
        with urllib.request.urlopen(f"{base_url()}/api/tags", timeout=timeout) as response:
            installed = {m["name"] for m in json.load(response)["models"]}
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return model_name() in installed or f"{model_name()}:latest" in installed
