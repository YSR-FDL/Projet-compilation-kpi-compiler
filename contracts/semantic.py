"""Contrat de l'étape 2 : compréhension sémantique de la base.

Produit par : semantic (LLM + validation humaine).
Utilisé par : nl2script, compiler, ui (écran de validation).
"""

from enum import Enum

from pydantic import BaseModel, Field, model_validator

from contracts.schema import SchemaMetadata


class ColumnRole(str, Enum):
    """Rôle d'une colonne dans un calcul KPI"""
    IDENTIFIER = "identifier"  # clé, id : on compte
    MEASURE = "measure"  # valeur chiffrée : on agrège (SUM, AVG)
    DIMENSION = "dimension"  # axe d'analyse : on regroupe (GROUP BY)
    TEMPORAL = "temporal"  # date : on suit une évolution
    DESCRIPTIVE = "descriptive"  # texte libre : on affiche


class ValidationStatus(str, Enum):
    """Statut de validation d'une table ou colonne"""
    AUTO = "auto"  # confiance >= seuil : acceptée automatiquement
    PENDING = "pending"  # confiance < seuil : attend un humain
    VALIDATED = "validated"  # confirmée par un humain
    CORRECTED = "corrected"  # corrigée par un humain


class Annotation(BaseModel):
    """Champs communs a une table et une colonne"""
    meaning: str
    synonyms: list[str] = []
    confidence: float = Field(ge=0.0, le=1.0)
    status: ValidationStatus | None = None


class ColumnSemantics(Annotation):
    column: str
    role: ColumnRole

class TableSemantics(Annotation):
    table: str
    columns: list[ColumnSemantics] = []

    def get_column(self, column_name: str) -> ColumnSemantics | None:
        for column in self.columns:
            if column.column.upper() == column_name.upper():
                return column
        return None


class SemanticModel(BaseModel):
    """Le MLD enrichi du sens metier"""
    mld: SchemaMetadata
    tables: list[TableSemantics] = []
    threshold: float = Field(default=0.7 ,ge=0.0, le=1.0) # applique une seule fois a la creation

    @model_validator(mode="after")
    def apply_threshold(self) -> "SemanticModel":
        """Décide le statut des éléments qui n'en ont pas encore."""
        for table in self.tables:
            for ann in [table, *table.columns]:
                if ann.status is None:
                    ann.status = (ValidationStatus.AUTO
                            if ann.confidence >= self.threshold
                            else ValidationStatus.PENDING)
        return self

    def get_table(self, table_name: str) -> TableSemantics | None:
        for table in self.tables:
            if table.table.upper() == table_name.upper():
                return table
        return None

    def to_review(self) -> list[tuple[str, Annotation]]:
        """Elements en attente de validation par un humain"""
        items = []
        for table in self.tables:
            if table.status == ValidationStatus.PENDING:
                items.append((table.table, table))

            for column in table.columns:
                if column.status == ValidationStatus.PENDING:
                    items.append((f"{table.table}.{column.column}", column))

        return items

