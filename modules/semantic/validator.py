"""Contrôle le rôle proposé par le LLM et calcule la confiance."""
from contracts.schema import Column, NormalizedType, Table
from contracts.semantic import ColumnRole as R

TEMPORAL_TYPES = {NormalizedType.DATE, NormalizedType.DATETIME, NormalizedType.TIME}


def expected_roles(table: Table, column: Column) -> list[R]:
    """Rôles plausibles, le premier étant le choix par défaut."""
    name = column.name.upper()
    pk = [n.upper() for n in table.primary_key] or [
        c.name.upper() for c in table.columns if c.primary_key]
    fks = {n.upper() for fk in table.foreign_keys for n in fk.columns}

    if name in pk:
        # Clé composée : chaque partie peut aussi servir d'axe d'analyse
        return [R.IDENTIFIER] if len(pk) == 1 else [R.IDENTIFIER, R.DIMENSION]
    if name in fks:
        return [R.DIMENSION]
    if column.normalized_type in TEMPORAL_TYPES:
        return [R.TEMPORAL]
    if column.normalized_type == NormalizedType.BOOLEAN:
        return [R.DIMENSION]
    if column.normalized_type == NormalizedType.UUID:
        return [R.IDENTIFIER]
    if column.is_numeric:
        if name.endswith(("ID", "NO", "CODE", "YEAR")):
            return [R.DIMENSION, R.IDENTIFIER]
        return [R.MEASURE]
    return [R.DIMENSION, R.DESCRIPTIVE]


def check_role(table: Table, column: Column, proposed: R | None) -> tuple[R, float]:
    """Retourne (rôle retenu, confiance)."""
    expected = expected_roles(table, column)
    if proposed is None:
        return expected[0], 0.3
    if proposed in expected:
        if len(expected) == 1:
            return proposed, 0.9
        return proposed, 0.8 if column.comment else 0.6

    # Désaccord : on refuse ce qui est techniquement faux, un humain tranchera
    pk_or_date = expected in ([R.IDENTIFIER], [R.TEMPORAL])
    if pk_or_date or (proposed == R.MEASURE and not column.is_numeric):
        return expected[0], 0.5
    return proposed, 0.5
