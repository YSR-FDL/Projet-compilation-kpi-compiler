"""Nettoie la réponse JSON du LLM."""
from contracts.semantic import ColumnRole


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _synonyms(values, name: str) -> list[str]:
    result, seen = [], {name.lower()}
    for value in values if isinstance(values, list) else []:
        word = _text(value)
        if word and word.lower() not in seen:
            seen.add(word.lower())
            result.append(word)
    return result


def parse_table(raw: dict, table_name: str) -> dict:
    return {
        "meaning": _text(raw.get("meaning")),
        "synonyms": _synonyms(raw.get("synonyms"), table_name),
    }


def parse_columns(raw: dict) -> dict[str, dict]:
    """Annotations indexées par nom de colonne en majuscules."""
    columns = {}
    for item in raw.get("columns") or []:
        if not isinstance(item, dict) or not _text(item.get("column")):
            continue
        name = _text(item["column"])
        columns[name.upper()] = {
            "meaning": _text(item.get("meaning")),
            "synonyms": _synonyms(item.get("synonyms"), name),
            "role": ColumnRole.__members__.get(_text(item.get("role")).upper()),
        }
    return columns
