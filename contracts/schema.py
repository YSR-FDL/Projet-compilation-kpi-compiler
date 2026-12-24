"""Contrat de l'étape 1 : structure de la base (MLD).

Produit par : explorer.
Utilisé par : semantic, nl2script, compiler.
Les noms de champs suivent exactement le mld.json de l'explorateur.
"""
from enum import Enum

from pydantic import BaseModel

from contracts.db import Dialect


class NormalizedType(str, Enum):
    """Types communs à tous les SGBD (calculés par l'explorateur)."""
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    FLOAT = "FLOAT"
    BOOLEAN = "BOOLEAN"
    DATETIME = "DATETIME"
    DATE = "DATE"
    TIME = "TIME"
    STRING = "STRING"
    BINARY = "BINARY"
    JSON = "JSON"
    UUID = "UUID"
    UNKNOWN = "UNKNOWN"


NUMERIC_TYPES = {NormalizedType.INTEGER, NormalizedType.DECIMAL, NormalizedType.FLOAT}


class Column(BaseModel):
    name: str
    comment: str | None = None
    original_type: str                  # type natif : VARCHAR(100), NUMBER...
    normalized_type: NormalizedType     # type commun : STRING, DECIMAL...
    primary_key: bool = False
    nullable: bool = True
    default: str | None = None

    @property
    def is_numeric(self) -> bool:
        """Vrai si on peut appliquer SUM / AVG sur cette colonne."""
        return self.normalized_type in NUMERIC_TYPES


class ForeignKey(BaseModel):
    name: str | None = None
    columns: list[str]
    references_schema: str | None = None
    references_table: str
    references_columns: list[str]


class UniqueConstraint(BaseModel):
    name: str | None = None
    columns: list[str]


class CheckConstraint(BaseModel):
    name: str | None = None
    expression: str


class Table(BaseModel):
    name: str
    comment: str | None = None
    columns: list[Column]
    primary_key: list[str] = []
    foreign_keys: list[ForeignKey] = []
    unique_constraints: list[UniqueConstraint] = []
    check_constraints: list[CheckConstraint] = []

    def get_column(self, name: str) -> Column | None:
        for col in self.columns:
            if col.name.upper() == name.upper():
                return col
        return None


class SchemaMetadata(BaseModel):
    database: str
    db_type: Dialect
    tables: list[Table]

    def get_table(self, name: str) -> Table | None:
        for table in self.tables:
            if table.name.upper() == name.upper():
                return table
        return None