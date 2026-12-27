"""Contrat de l'étape 5 : résultat de la compilation d'un script DSL.

Produit par : compiler.
Utilisé par : orchestrator, executor, ui.
"""
from enum import Enum
from typing import Any

from pydantic import BaseModel, model_validator


class CompilePhase(str, Enum):
    LEXICAL = "lexical"
    SYNTAX = "syntax"
    SEMANTIC = "semantic"
    CODEGEN = "codegen"


class Severity(str, Enum):
    ERROR = "error"       # bloque la génération du SQL
    WARNING = "warning"   # signalé, mais le SQL est généré


class CompileMessage(BaseModel):
    phase: CompilePhase
    severity: Severity = Severity.ERROR
    message: str
    line: int | None = None
    column: int | None = None


class CompileResult(BaseModel):
    script: str
    sql: str | None = None
    messages: list[CompileMessage] = []
    tokens: list[str] | None = None        # pour l'affichage (facultatif)
    ast: dict[str, Any] | None = None      # arbre syntaxique (facultatif)

    @property
    def errors(self) -> list[CompileMessage]:
        return [m for m in self.messages if m.severity == Severity.ERROR]

    @property
    def success(self) -> bool:
        return self.sql is not None

    @model_validator(mode="after")
    def check_consistency(self) -> "CompileResult":
        """Invariant : du SQL si et seulement s'il n'y a aucune erreur."""
        if self.errors and self.sql is not None:
            raise ValueError("Un résultat avec des erreurs ne peut pas contenir de SQL.")
        if not self.errors and self.sql is None:
            raise ValueError("Sans erreur, le compilateur doit fournir du SQL.")
        return self