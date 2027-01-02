"""API HTTP : la porte d'entrée du système pour l'interface.

Lancer :  uv run uvicorn orchestrator.api:app --reload
Docs   :  http://localhost:8000/docs
"""
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from contracts.answer import AskResult, QuestionNotUnderstoodError
from contracts.db import DbConfig
from contracts.kpi import ExecutionError
from contracts.semantic import SemanticModel
from contracts.validation import ValidationRequest, ValidationState
from modules import ollama
from orchestrator.pipeline import build_pipeline, mocked_modules
from orchestrator.validations import (UnknownTargetError, ValidationStore,
                                      apply_decisions, default_store_path,
                                      make_decision)


class AskRequest(BaseModel):
    """Corps de la requête POST /ask."""
    question: str = Field(min_length=3, max_length=500)


class HealthStatus(BaseModel):
    """Réponse de GET /health."""
    status: str
    mocked_modules: list[str]
    llm_ready: bool | None      # None : aucun module n'utilise le LLM


def refresh_semantic(state) -> ValidationState:
    """Recalcule le modèle final : analyse du LLM + décisions humaines."""
    decisions = state.store.all()
    state.semantic = apply_decisions(state.semantic_base, decisions)
    return ValidationState(semantic=state.semantic, decisions=decisions)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Au démarrage : construire le pipeline et préparer la base (étapes 1-2)."""
    config = DbConfig.from_env()
    pipeline = build_pipeline()
    app.state.config = config
    app.state.pipeline = pipeline
    app.state.semantic_base = pipeline.prepare(config)          # 1. le LLM analyse
    app.state.store = ValidationStore(default_store_path(), config)
    app.state.lock = Lock()
    refresh_semantic(app.state)                                 # 2. l'humain par-dessus
    yield                       # l'API tourne ici
    # (rien à nettoyer à l'arrêt pour l'instant)


app = FastAPI(title="KPI Compiler", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],   # le serveur de dev Vite
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    """Vérifie que l'API tourne et indique les modules simulés."""
    mocked = mocked_modules()
    uses_llm = not {"semantic", "nl2script"} <= mocked
    return HealthStatus(status="ok", mocked_modules=sorted(mocked),
                        llm_ready=ollama.is_ready() if uses_llm else None)


@app.get("/semantic", response_model=SemanticModel)
def get_semantic(request: Request) -> SemanticModel:
    """Le MLD enrichi : utilisé par l'écran schéma et l'écran de validation."""
    return request.app.state.semantic


@app.get("/validations", response_model=ValidationState)
def get_validations(request: Request) -> ValidationState:
    """Le modèle final et les décisions humaines enregistrées."""
    state = request.app.state
    with state.lock:
        return ValidationState(semantic=state.semantic, decisions=state.store.all())


@app.put("/validations", response_model=ValidationState)
def save_validation(body: ValidationRequest, request: Request) -> ValidationState:
    """Valide ou corrige le sens d'une table ou d'une colonne."""
    state = request.app.state
    try:
        decision = make_decision(state.semantic_base, body)
    except UnknownTargetError:
        raise HTTPException(status_code=404, detail=f"Élément inconnu : {body.target}")
    with state.lock:
        state.store.save(decision)
        return refresh_semantic(state)


@app.delete("/validations/{target}", response_model=ValidationState)
def reset_validation(target: str, request: Request) -> ValidationState:
    """Annule une décision : on revient à l'analyse du LLM."""
    state = request.app.state
    with state.lock:
        state.store.delete(target)
        return refresh_semantic(state)


@app.delete("/validations", response_model=ValidationState)
def reset_all_validations(request: Request) -> ValidationState:
    """Annule toutes les décisions prises sur la base courante."""
    state = request.app.state
    with state.lock:
        state.store.clear()
        return refresh_semantic(state)


@app.post("/ask", response_model=AskResult)
def ask(body: AskRequest, request: Request) -> AskResult:
    """Pose une question en langage naturel et renvoie script, compilation et KPI."""
    state = request.app.state
    try:
        return state.pipeline.ask(body.question, state.semantic, state.config)
    except QuestionNotUnderstoodError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
