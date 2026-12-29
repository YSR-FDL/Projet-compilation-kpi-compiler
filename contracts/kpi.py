"""Contrat de l'étape 6 : KPI calculé, prêt à être affiché.

Produit par : executor.
Utilisé par : orchestrator, ui.
"""
from enum import Enum

from pydantic import BaseModel, model_validator

# Valeurs autorisées dans une cellule : uniquement des types compatibles JSON.
# L'exécuteur convertit Decimal → float et date → str (ISO 8601).
Cell = str | int | float | bool | None


class ExecutionError(Exception):
    """La base a refusé ou n'a pas pu exécuter la requête."""


class ChartType(str, Enum):
    NUMBER = "number"   # une seule valeur : « 42 employés »
    BAR = "bar"         # comparaison entre catégories
    LINE = "line"       # évolution dans le temps
    TABLE = "table"     # tableau brut


class KpiResult(BaseModel):
    title: str
    sql: str
    columns: list[str]
    rows: list[list[Cell]]
    chart: ChartType = ChartType.TABLE

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @model_validator(mode="after")
    def check_row_width(self) -> "KpiResult":
        """Chaque ligne doit avoir autant de valeurs que de colonnes."""
        for i, row in enumerate(self.rows):
            if len(row) != len(self.columns):
                raise ValueError(
                    f"Ligne {i} : {len(row)} valeurs pour {len(self.columns)} colonnes."
                )
        return self
