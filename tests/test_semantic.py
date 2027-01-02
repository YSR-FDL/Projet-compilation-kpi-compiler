"""Tests du module semantic (sans Ollama)."""
import modules.semantic as semantic
from contracts.db import Dialect
from contracts.schema import Column, ForeignKey, SchemaMetadata, Table
from contracts.semantic import ColumnRole, ValidationStatus
from modules.semantic.llm import LLMError
from modules.semantic.parser import parse_columns, parse_table
from modules.semantic.validator import check_role


def col(name, norm, pk=False, comment=None):
    return Column(name=name, original_type=norm, normalized_type=norm,
                  primary_key=pk, comment=comment)


EMP = Table(
    name="emp", primary_key=["empno"],
    columns=[col("empno", "INTEGER", pk=True), col("ename", "STRING"),
             col("sal", "DECIMAL"), col("deptno", "INTEGER"), col("hiredate", "DATE")],
    foreign_keys=[ForeignKey(columns=["deptno"], references_table="dept",
                             references_columns=["deptno"])])
META = SchemaMetadata(database="scott", db_type=list(Dialect)[0], tables=[EMP])


def check(name, proposed):
    return check_role(EMP, EMP.get_column(name), proposed)


def test_parser_nettoie_les_synonymes():
    info = parse_table({"meaning": " Employés ", "synonyms": ["emp", "salarié", "Salarié", ""]}, "emp")
    assert info == {"meaning": "Employés", "synonyms": ["salarié"]}


def test_parser_tolere_une_reponse_invalide():
    columns = parse_columns({"columns": ["x", {}, {"column": "sal", "role": "AUTRE"}]})
    assert list(columns) == ["SAL"]
    assert columns["SAL"]["role"] is None


def test_parser_retrouve_le_nom_de_colonne():
    columns = parse_columns({"columns": [{"column": "dept.dname", "meaning": "a"},
                                         {"column": "loc : VARCHAR(13)", "meaning": "b"}]})
    assert list(columns) == ["DNAME", "LOC"]


def test_roles_evidents():
    assert check("empno", ColumnRole.IDENTIFIER) == (ColumnRole.IDENTIFIER, 0.9)
    assert check("sal", ColumnRole.MEASURE) == (ColumnRole.MEASURE, 0.9)
    assert check("deptno", ColumnRole.DIMENSION) == (ColumnRole.DIMENSION, 0.9)


def test_role_ambigu_ou_absent():
    assert check("ename", ColumnRole.DESCRIPTIVE) == (ColumnRole.DESCRIPTIVE, 0.6)
    assert check("sal", None) == (ColumnRole.MEASURE, 0.3)


def test_roles_impossibles_refuses():
    assert check("ename", ColumnRole.MEASURE) == (ColumnRole.DIMENSION, 0.5)
    assert check("hiredate", ColumnRole.MEASURE) == (ColumnRole.TEMPORAL, 0.5)


def test_enrich_avec_faux_llm(monkeypatch):
    answer = {"meaning": "Les employés", "synonyms": [], "columns": [
        {"column": "SAL", "meaning": "Salaire", "synonyms": ["rémunération"], "role": "MEASURE"}]}
    monkeypatch.setattr(semantic, "ask_llm", lambda prompt: answer)
    table = semantic.enrich(META).get_table("emp")
    assert len(table.columns) == 5
    assert table.get_column("sal").status == ValidationStatus.AUTO
    assert table.get_column("ename").status == ValidationStatus.PENDING


def test_enrich_sans_ollama(monkeypatch):
    def down(prompt):
        raise LLMError("injoignable")
    monkeypatch.setattr(semantic, "ask_llm", down)
    model = semantic.enrich(META)
    assert len(model.to_review()) == 6
