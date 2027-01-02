"""Faux modules (mocks) pour faire tourner le pipeline sans attendre l'équipe.

Chaque fonction respecte EXACTEMENT la signature et le contrat du vrai module.
Les données correspondent à la base de test db/seed_scott_postgres.sql.
"""
from contracts.compile import CompileMessage, CompileResult
from contracts.db import DbConfig, Dialect
from contracts.kpi import ChartType, KpiResult
from contracts.schema import Column, ForeignKey, NormalizedType, SchemaMetadata, Table
from contracts.semantic import ColumnRole, ColumnSemantics, SemanticModel, TableSemantics


# Étape 1 : explorer

def mock_explore(config: DbConfig) -> SchemaMetadata:
    """MLD fixe : DEPT et EMP (sans connexion à une base)."""
    return SchemaMetadata(
        database=config.database,
        db_type=config.dialect,
        tables=[
            Table(name="dept", primary_key=["deptno"], columns=[
                Column(name="deptno", original_type="INTEGER",
                    normalized_type=NormalizedType.INTEGER,
                    primary_key=True, nullable=False),
                Column(name="dname", original_type="VARCHAR(14)",
                    normalized_type=NormalizedType.STRING),
            ]),
            Table(name="emp", primary_key=["empno"], columns=[
                Column(name="empno", original_type="INTEGER",
                    normalized_type=NormalizedType.INTEGER,
                    primary_key=True, nullable=False),
                Column(name="ename", original_type="VARCHAR(10)",
                    normalized_type=NormalizedType.STRING),
                Column(name="sal", original_type="NUMERIC(7,2)",
                    normalized_type=NormalizedType.DECIMAL),
                Column(name="deptno", original_type="INTEGER",
                    normalized_type=NormalizedType.INTEGER),
            ], foreign_keys=[
                ForeignKey(columns=["deptno"], references_table="dept",
                        references_columns=["deptno"]),
            ]),
        ],
    )


# Étape 2 : semantic

def _guess_role(col: Column, fk_columns: set[str]) -> ColumnRole:   # ← paramètre ajouté
    """Devine un rôle à partir du type (heuristique simple, sans LLM)."""
    if col.primary_key or col.name in fk_columns:                   # ← "or ..." ajouté
        return ColumnRole.IDENTIFIER
    if col.normalized_type in (NormalizedType.DATE, NormalizedType.DATETIME):
        return ColumnRole.TEMPORAL
    if col.is_numeric:
        return ColumnRole.MEASURE
    return ColumnRole.DIMENSION


def mock_enrich(meta: SchemaMetadata) -> SemanticModel:
    """Annote TOUTES les tables et colonnes reçues, avec des rôles devinés."""
    tables = []
    for table in meta.tables:
        fk_columns = {c for fk in table.foreign_keys for c in fk.columns}   # ← ICI
        columns = [
            ColumnSemantics(
                column=col.name,
                meaning=col.comment or f"Colonne {col.name}",
                role=_guess_role(col, fk_columns),                          # ← fk_columns transmis
                confidence=0.9 if col.comment else 0.5,
            )
            for col in table.columns
        ]
        tables.append(TableSemantics(
            table=table.name,
            meaning=table.comment or f"Table {table.name}",
            confidence=0.9 if table.comment else 0.5,
            columns=columns,
        ))
    return SemanticModel(mld=meta, tables=tables)


# Étape 4 : nl2script

def mock_nl_to_script(question: str, sem: SemanticModel) -> str:
    """Renvoie un script fixe selon quelques mots-clés de la question."""
    q = question.lower()
    if "erreur" in q:
        return "AFFICHER TOTAL(EMP[ENAME]) APPELÉ somme"         # pour tester les erreurs
    if "nombre" in q or "combien" in q:
        return "AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ nb_employes"
    return "AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale REGROUPE_PAR DEPT[DNAME]"


# Étape 5 : compiler

_KNOWN_SCRIPTS = {
    "AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale REGROUPE_PAR DEPT[DNAME]":
        "SELECT d.dname, SUM(e.sal) AS masse_salariale "
        "FROM emp e JOIN dept d ON e.deptno = d.deptno GROUP BY d.dname",
    "AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ nb_employes":
        "SELECT COUNT(e.empno) AS nb_employes FROM emp e",
}


def mock_compile_script(script: str, sem: SemanticModel) -> CompileResult:
    """Traduit les scripts connus ; tout le reste produit une erreur."""
    sql = _KNOWN_SCRIPTS.get(script)
    if sql is None:
        return CompileResult(script=script, messages=[
            CompileMessage(phase="semantic",
                        message="[mock] Script non reconnu par le faux compilateur."),
        ])
    return CompileResult(script=script, sql=sql)


# Étape 6 : executor

def mock_execute(sql: str, config: DbConfig) -> KpiResult:
    """Renvoie les vrais résultats attendus sur la base scott."""
    if "COUNT" in sql:
        return KpiResult(title="Nombre d'employés", sql=sql,
                        columns=["nb_employes"], rows=[[14]],
                        chart=ChartType.NUMBER)
    return KpiResult(
        title="Masse salariale par département", sql=sql,
        columns=["dname", "masse_salariale"],
        rows=[["ACCOUNTING", 8750.0], ["RESEARCH", 10875.0], ["SALES", 9400.0]],
        chart=ChartType.BAR,
    )