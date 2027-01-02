"""Module Semantic : enrich(meta) -> SemanticModel."""
import logging

from contracts.schema import SchemaMetadata, Table
from contracts.semantic import ColumnSemantics, SemanticModel, TableSemantics

from .llm import LLMError, ask_llm
from .parser import parse_columns, parse_table
from .prompt import build_prompt
from .validator import check_role

__all__ = ["enrich"]
log = logging.getLogger(__name__)


def _enrich_table(table: Table) -> TableSemantics:
    try:
        raw = ask_llm(build_prompt(table))
    except LLMError as e:
        log.warning("Table %s sans LLM : %s", table.name, e)
        raw = {}

    info = parse_table(raw, table.name)
    annotations = parse_columns(raw)
    columns = []
    for column in table.columns:
        found = annotations.get(column.name.upper(), {})
        role, confidence = check_role(table, column, found.get("role"))
        meaning = found.get("meaning")
        if not meaning:
            log.warning("%s.%s non annotée. Colonnes reçues du LLM : %s",
                        table.name, column.name, sorted(annotations))
            meaning, confidence = column.comment or column.name, 0.3
        columns.append(ColumnSemantics(
            column=column.name, role=role, confidence=confidence,
            meaning=meaning, synonyms=found.get("synonyms", [])))

    meaning = info["meaning"]
    weak = not meaning or meaning.lower().startswith("table ")
    return TableSemantics(
        table=table.name,
        meaning=meaning or table.comment or table.name,
        synonyms=info["synonyms"],
        confidence=0.5 if weak else 0.75,
        columns=columns)


def enrich(meta: SchemaMetadata) -> SemanticModel:
    return SemanticModel(mld=meta, tables=[_enrich_table(t) for t in meta.tables])
