"""Communication avec Ollama (bibliothèque standard uniquement)."""
import json
import os
import urllib.error
import urllib.request

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

ROLES = ["IDENTIFIER", "MEASURE", "DIMENSION", "TEMPORAL", "DESCRIPTIVE"]

# Schéma JSON imposé à la réponse (une table à la fois)
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "meaning": {"type": "string"},
        "synonyms": {"type": "array", "items": {"type": "string"}},
        "columns": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "meaning": {"type": "string"},
                    "synonyms": {"type": "array", "items": {"type": "string"}},
                    "role": {"type": "string", "enum": ROLES},
                },
                "required": ["column", "meaning", "synonyms", "role"],
            },
        },
    },
    "required": ["meaning", "synonyms", "columns"],
}


class LLMError(Exception):
    """Ollama est injoignable ou sa réponse est inutilisable."""


def ask_llm(prompt: str, timeout: float = 180) -> dict:
    """Envoie le prompt au modèle et retourne le JSON décodé."""
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "format": RESPONSE_SCHEMA,
        "stream": False,
        "options": {"temperature": 0},
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.load(response)
        return json.loads(body["message"]["content"])
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise LLMError(f"Ollama a répondu {e.code} : {detail}") from e
    except (OSError, ValueError, KeyError) as e:
        raise LLMError(f"Appel à Ollama impossible : {e}") from e
