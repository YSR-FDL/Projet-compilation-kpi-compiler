"""Module nl2script : question en français → script DSL (étape 4).

1. Le LLM remplit un formulaire (formulaire.py), et notre code écrit le script.
2. Si Ollama est indisponible, on se rabat sur les mots-clés (regles.py).
"""
import logging

from contracts.semantic import SemanticModel
from modules.nl2script.formulaire import fill_form, write_script
from modules.nl2script.regles import nl_to_script as rules_to_script
from modules.ollama import LLMError

__all__ = ["nl_to_script"]
log = logging.getLogger(__name__)


def nl_to_script(question: str, sem: SemanticModel) -> str:
    try:
        return write_script(fill_form(question, sem), sem)
    except LLMError as exc:
        log.warning("nl2script sans LLM : %s", exc)
        return "# Mode secours : mots-clés, sans LLM\n" + rules_to_script(question, sem)
