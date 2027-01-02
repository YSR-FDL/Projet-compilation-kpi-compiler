"""De la question au résultat, avec les vrais modules (seul le LLM est remplacé)."""
import pytest

import modules.nl2script as nl2script
from contracts.db import DbConfig, Dialect
from contracts.kpi import ExecutionError
from modules.executor import execute
from orchestrator.pipeline import build_pipeline
from tests.e2e.questions import QUESTIONS, QUESTIONS_CONTROLE, meme_resultat


@pytest.fixture(scope="module")
def config() -> DbConfig:
    try:
        config = DbConfig.from_env()
        if config.dialect is not Dialect.POSTGRES or config.database != "kpi_test":
            pytest.skip("le .env ne pointe pas vers la base PostgreSQL kpi_test")
        execute("SELECT 1 AS un", config)
    except (KeyError, ValueError, ExecutionError) as exc:
        pytest.skip(f"base de test inaccessible : {exc}")
    return config


@pytest.mark.parametrize("question, formulaire, attendu", QUESTIONS + QUESTIONS_CONTROLE,
                         ids=[q for q, _, _ in QUESTIONS + QUESTIONS_CONTROLE])
def test_question(config, monkeypatch, question, formulaire, attendu):
    monkeypatch.setattr(nl2script, "fill_form", lambda question, sem: formulaire)
    pipeline = build_pipeline(mocked={"semantic"})
    result = pipeline.ask(question, pipeline.prepare(config), config)
    assert result.compilation.success, result.compilation.errors
    assert meme_resultat(result.kpi.rows, attendu)


def test_mocks_work_with_the_real_compiler(config):
    """Mélanger faux et vrais modules doit rester possible."""
    pipeline = build_pipeline(mocked={"semantic", "nl2script"})
    sem = pipeline.prepare(config)
    assert meme_resultat(pipeline.ask("masse salariale", sem, config).kpi.rows,
                         QUESTIONS[0][2])
