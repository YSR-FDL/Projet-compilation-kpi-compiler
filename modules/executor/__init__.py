"""Module executor : point d'entrée public (étape 6).

Exécute le SQL du compilateur en lecture seule et renvoie un KPI affichable.
"""
from contracts.db import DbConfig
from contracts.kpi import KpiResult
from modules.executor.formatting import build_title, choose_chart, to_cell
from modules.executor.runner import run_query


def execute(sql: str, config: DbConfig) -> KpiResult:
    """Exécute la requête et met le résultat en forme."""
    columns, raw_rows = run_query(sql, config)
    return KpiResult(
        title=build_title(columns),
        sql=sql,
        columns=columns,
        rows=[[to_cell(value) for value in row] for row in raw_rows],
        chart=choose_chart(columns, raw_rows),
    )
