"""Mise en forme de l'exécuteur : aucun besoin de base de données."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from contracts.kpi import ChartType
from modules.executor.formatting import build_title, choose_chart, to_cell


@pytest.mark.parametrize("value, expected", [
    (Decimal("8750.50"), 8750.5),
    (date(2026, 12, 29), "2026-12-29"),
    (datetime(2026, 12, 1), "2026-12-01"),
    (datetime(2026, 12, 1, 14, 30), "2026-12-01T14:30:00"),
    (None, None),
    (14, 14),
])
def test_to_cell(value, expected):
    assert to_cell(value) == expected


@pytest.mark.parametrize("columns, rows, expected", [
    (["nb"], [(14,)], ChartType.NUMBER),
    (["dname", "total"], [("SALES", 1), ("RESEARCH", 2)], ChartType.BAR),
    (["mois", "total"], [(date(2026, 1, 1), 1), (date(2026, 2, 1), 2)], ChartType.LINE),
    (["dname", "total"], [("SALES", None), ("RESEARCH", 2)], ChartType.BAR),
    (["ename", "job"], [("KING", "PRESIDENT"), ("FORD", "ANALYST")], ChartType.TABLE),
    (["dname", "total"], [], ChartType.TABLE),
    (["id", "total"], [(i, i) for i in range(31)], ChartType.TABLE),
])
def test_choose_chart(columns, rows, expected):
    assert choose_chart(columns, rows) is expected


def test_build_title():
    assert build_title(["dname", "masse_salariale"]) == "Masse salariale par dname"
    assert build_title(["NB_EMPLOYES"]) == "Nb employes"
