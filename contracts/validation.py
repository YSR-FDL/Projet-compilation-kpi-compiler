"""Contrat de la validation humaine (fin de l'étape 2).

Produit par : ui (écran de validation).
Utilisé par : orchestrator, ui.
"""
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from contracts.semantic import ColumnRole, SemanticModel, ValidationStatus


class ValidationRequest(BaseModel):
    """Ce que l'humain a décidé pour une table ("emp") ou une colonne ("emp.sal")."""
    target: str = Field(min_length=1)
    meaning: str = Field(min_length=1, max_length=300)
    role: ColumnRole | None = None        # uniquement pour une colonne
    synonyms: list[str] = []

    @field_validator("target", "meaning", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        """Enlève les espaces : "   " devient "" et sera donc refusé."""
        return value.strip() if isinstance(value, str) else value


class ValidationDecision(ValidationRequest):
    """Une décision enregistrée : le serveur ajoute le statut et la date."""
    status: ValidationStatus
    updated_at: datetime


class ValidationState(BaseModel):
    """L'état complet après une décision : l'interface remplace le sien."""
    semantic: SemanticModel
    decisions: list[ValidationDecision]
