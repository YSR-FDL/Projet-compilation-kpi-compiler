"""Validation humaine : stockage des décisions et application au modèle.

Les décisions sont dans un fichier SQLite à nous, jamais dans la base analysée
(qui appartient au client et reste en lecture seule).
"""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from contracts.db import DbConfig
from contracts.semantic import (ColumnSemantics, SemanticModel, TableSemantics,
                                ValidationStatus)
from contracts.validation import ValidationDecision, ValidationRequest

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS decisions (
    source     TEXT NOT NULL,   -- la base analysée
    target     TEXT NOT NULL,   -- "emp" ou "emp.sal"
    meaning    TEXT NOT NULL,
    role       TEXT,
    synonyms   TEXT NOT NULL,   -- liste en JSON
    status     TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (source, target)
)
"""


class UnknownTargetError(Exception):
    """La table ou la colonne visée n'existe pas dans le modèle."""


class ValidationStore:
    """Lit et écrit les décisions d'UNE base analysée."""

    def __init__(self, path: str | Path, config: DbConfig):
        self.path = Path(path)
        self.source = (f"{config.dialect.value}://{config.host}:{config.port}"
                       f"/{config.database}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute(_CREATE_TABLE)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def all(self) -> list[ValidationDecision]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT target, meaning, role, synonyms, status, updated_at "
                "FROM decisions WHERE source = ? ORDER BY target", (self.source,),
            ).fetchall()
        return [
            ValidationDecision(target=target, meaning=meaning, role=role,
                               synonyms=json.loads(synonyms), status=status,
                               updated_at=updated_at)
            for target, meaning, role, synonyms, status, updated_at in rows
        ]

    def save(self, d: ValidationDecision) -> None:
        """Ajoute la décision, ou remplace celle qui existe déjà."""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.source, d.target, d.meaning, d.role.value if d.role else None,
                 json.dumps(d.synonyms, ensure_ascii=False), d.status.value,
                 d.updated_at.isoformat()),
            )

    def delete(self, target: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM decisions WHERE source = ? AND target = ?",
                         (self.source, target))

    def clear(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM decisions WHERE source = ?", (self.source,))


def default_store_path() -> str:
    return os.getenv("VALIDATIONS_DB", "data/validations.db")


def find_target(sem: SemanticModel, target: str) -> TableSemantics | ColumnSemantics | None:
    """Trouve l'annotation de "emp" ou de "emp.sal"."""
    table_name, _, column_name = target.partition(".")
    table = sem.get_table(table_name)
    if table is None or not column_name:
        return table
    return table.get_column(column_name)


def make_decision(base: SemanticModel, request: ValidationRequest) -> ValidationDecision:
    """Transforme la demande en décision. Le statut est déduit, pas demandé."""
    original = find_target(base, request.target)
    if original is None:
        raise UnknownTargetError(request.target)

    is_column = isinstance(original, ColumnSemantics)
    table = base.get_table(request.target.partition(".")[0]).table
    target = f"{table}.{original.column}" if is_column else table   # noms exacts
    role = (request.role or original.role) if is_column else None
    unchanged = (request.meaning == original.meaning
                 and request.synonyms == original.synonyms
                 and (not is_column or role == original.role))
    return ValidationDecision(
        target=target, meaning=request.meaning, role=role,
        synonyms=request.synonyms,
        status=ValidationStatus.VALIDATED if unchanged else ValidationStatus.CORRECTED,
        updated_at=datetime.now(timezone.utc),
    )


def apply_decisions(base: SemanticModel,
                    decisions: list[ValidationDecision]) -> SemanticModel:
    """Pose les décisions humaines PAR-DESSUS l'analyse du LLM.

    `base` n'est jamais modifié : on peut donc toujours annuler une décision.
    """
    result = base.model_copy(deep=True)
    for decision in decisions:
        ann = find_target(result, decision.target)
        if ann is None:
            continue      # la colonne a disparu de la base depuis : on ignore
        ann.meaning = decision.meaning
        ann.synonyms = list(decision.synonyms)
        ann.status = decision.status
        if isinstance(ann, ColumnSemantics) and decision.role is not None:
            ann.role = decision.role
    return result
