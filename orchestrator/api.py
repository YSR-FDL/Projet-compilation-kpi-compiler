"""API HTTP : la porte d'entrée du système pour l'interface.

Lancer :  uv run uvicorn orchestrator.api:app --reload
Docs   :  http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field

from contracts.answer import AskResult
from contracts.db import DbConfig
from contracts.semantic import SemanticModel
from orchestrator.pipeline import build_pipeline, mocked_modules

from fastapi.middleware.cors import CORSMiddleware



class AskRequest(BaseModel):
    """Corps de la requête POST /ask."""
    question: str = Field(min_length=3, max_length=500)


class HealthStatus(BaseModel):
    """Réponse de GET /health."""
    status: str
    mocked_modules: list[str]





@asynccontextmanager
async def lifespan(app: FastAPI):
    """Au démarrage : construire le pipeline et préparer la base (étapes 1-2)."""
    config = DbConfig.from_env()
    pipeline = build_pipeline()
    app.state.config = config
    app.state.pipeline = pipeline
    app.state.semantic = pipeline.prepare(config)
    yield                       # l'API tourne ici
    # (rien à nettoyer à l'arrêt pour l'instant)


app = FastAPI(title="KPI Compiler", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],   # le serveur de dev Vite
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

@app.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    """Vérifie que l'API tourne et indique les modules simulés."""
    return HealthStatus(status="ok", mocked_modules=sorted(mocked_modules()))


@app.get("/semantic", response_model=SemanticModel)
def get_semantic(request: Request) -> SemanticModel:
    """Le MLD enrichi : utilisé par l'écran schéma et l'écran de validation."""
    return request.app.state.semantic


@app.post("/ask", response_model=AskResult)
def ask(body: AskRequest, request: Request) -> AskResult:
    """Pose une question en langage naturel et renvoie script, compilation et KPI."""
    state = request.app.state
    return state.pipeline.ask(body.question, state.semantic, state.config)