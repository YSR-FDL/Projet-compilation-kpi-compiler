"""L'exécuteur sur une vraie base PostgreSQL (celle de votre .env).

Ignoré si la base de test n'est pas accessible. Lancer : podman start kpi-pg
"""
import pytest

from contracts.db import DbConfig, Dialect
from contracts.kpi import ChartType, ExecutionError
from modules.executor import execute


@pytest.fixture(scope="module")
def config() -> DbConfig:
    try:
        config = DbConfig.from_env()
    except (KeyError, ValueError):
        pytest.skip("fichier .env absent ou incomplet")
    if config.dialect is not Dialect.POSTGRES or config.database != "kpi_test":
        pytest.skip("le .env ne pointe pas vers la base PostgreSQL kpi_test")
    try:
        execute("SELECT 1 AS un", config)
    except ExecutionError as exc:
        pytest.skip(f"base de test inaccessible : {exc}")
    return config


def test_payroll_by_department(config):
    kpi = execute("SELECT d.dname, SUM(e.sal) AS masse_salariale "
                  "FROM emp e JOIN dept d ON e.deptno = d.deptno "
                  "GROUP BY d.dname ORDER BY d.dname", config)
    assert kpi.rows == [["ACCOUNTING", 8750.0], ["RESEARCH", 10875.0], ["SALES", 9400.0]]
    assert kpi.chart is ChartType.BAR


def test_percent_and_colon_are_plain_text(config):
    kpi = execute("SELECT COUNT(*) AS nb FROM emp "
                  "WHERE ename LIKE 'S%' AND ename <> ':x'", config)
    assert kpi.rows == [[2]]      # SMITH et SCOTT


@pytest.mark.parametrize("sql", [
    "DELETE FROM emp",
    "UPDATE emp SET sal = 0",
    "DROP TABLE emp",
])
def test_writes_are_refused(config, sql):
    with pytest.raises(ExecutionError):
        execute(sql, config)
    assert execute("SELECT COUNT(*) AS nb FROM emp WHERE sal > 0", config).rows == [[14]]


def test_too_many_rows_is_an_error(config):
    with pytest.raises(ExecutionError, match="Plus de 1000 lignes"):
        execute("SELECT a.empno FROM emp a, emp b, emp c", config)
