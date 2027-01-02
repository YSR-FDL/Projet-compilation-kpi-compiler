"""Mesure la qualité du VRAI LLM sur les questions de référence.

Prérequis : Ollama lancé, modèle installé, base kpi_test démarrée, .env rempli.
Lancer    : uv run python -m scripts.evaluer_llm
"""
import logging
import time

from contracts.answer import QuestionNotUnderstoodError
from contracts.db import DbConfig
from contracts.kpi import ExecutionError
from modules import ollama
from orchestrator.pipeline import build_pipeline
from orchestrator.validations import (ValidationStore, apply_decisions,
                                      default_store_path)
from tests.e2e.questions import QUESTIONS, QUESTIONS_CONTROLE, meme_resultat


def main() -> None:
    logging.basicConfig(format="   [%(message)s]")
    logging.getLogger("modules").setLevel(logging.INFO)
    config = DbConfig.from_env()
    pipeline = build_pipeline(mocked=set())
    if not ollama.is_ready():
        raise SystemExit(f"Ollama ne répond pas, ou le modèle « {ollama.model_name()} » "
                         f"manque : ollama pull {ollama.model_name()}")

    print(f"Modèle : {ollama.model_name()}. Analyse de la base...")
    sem = apply_decisions(pipeline.prepare(config),
                          ValidationStore(default_store_path(), config).all())
    for name, ann in sem.to_review():
        synonyms = f" ({', '.join(ann.synonyms)})" if ann.synonyms else ""
        print(f"  à valider : {name} = {ann.meaning}{synonyms}")

    for title, questions in (("Questions de réglage", QUESTIONS),
                             ("Questions de contrôle", QUESTIONS_CONTROLE)):
        print(f"\n=== {title} ===")
        good = sum(evaluate(pipeline, sem, config, q, expected) for q, _, expected in questions)
        print(f"\n{title} : {good}/{len(questions)}")


def evaluate(pipeline, sem, config, question, expected) -> bool:
    start = time.perf_counter()
    try:
        result = pipeline.ask(question, sem, config)
        ok = result.kpi is not None and meme_resultat(result.kpi.rows, expected)
        detail = result.script
        if result.kpi is None:
            detail += "\n   " + " ; ".join(m.message for m in result.compilation.errors)
    except (QuestionNotUnderstoodError, ExecutionError) as exc:
        ok, detail = False, f"refusée : {exc}"
    print(f"{'✅' if ok else '❌'} {question} ({time.perf_counter() - start:.1f} s)\n   {detail}\n")
    return ok


if __name__ == "__main__":
    main()
