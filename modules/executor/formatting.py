"""Mise en forme : des valeurs brutes de la base vers le contrat KpiResult.

Fonctions pures (aucun accès à la base), donc faciles à tester.
"""
from datetime import date, datetime
from decimal import Decimal

from contracts.kpi import Cell, ChartType

MAX_BARS = 30


def to_cell(value: object) -> Cell:
    """Convertit une valeur de la base en type compatible JSON."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime) and value.time() == datetime.min.time():
        return value.date().isoformat()      # minuit : seule la date compte
    if isinstance(value, date):              # datetime hérite de date
        return value.isoformat()
    return str(value)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def choose_chart(columns: list[str], rows: list[tuple]) -> ChartType:
    """Choisit l'affichage d'après la forme du résultat."""
    if len(rows) == 1 and len(columns) == 1:
        return ChartType.NUMBER
    if len(rows) < 2 or len(columns) < 2:
        return ChartType.TABLE

    values = [row[-1] for row in rows if row[-1] is not None]
    if len(columns) != 2 or not values or not all(map(_is_number, values)):
        return ChartType.TABLE

    labels = [row[0] for row in rows if row[0] is not None]
    if labels and all(isinstance(label, date) for label in labels):
        return ChartType.LINE
    return ChartType.BAR if len(rows) <= MAX_BARS else ChartType.TABLE


def build_title(columns: list[str]) -> str:
    """["dname", "masse_salariale"] → "Masse salariale par dname"."""
    names = [column.replace("_", " ").lower() for column in columns]
    *axes, measure = names
    title = f"{measure} par {' et '.join(axes)}" if axes else measure
    return title[:1].upper() + title[1:]
