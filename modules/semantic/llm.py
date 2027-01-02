"""Ce que le module semantic demande au LLM (l'appel lui-même : modules/ollama.py)."""
from modules.ollama import LLMError, chat_json

__all__ = ["LLMError", "ask_llm"]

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


def ask_llm(prompt: str, timeout: float = 180) -> dict:
    """Envoie le prompt au modèle et retourne le JSON décodé."""
    return chat_json(prompt, RESPONSE_SCHEMA, timeout)
