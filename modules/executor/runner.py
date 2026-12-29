"""Exécution du SQL : le seul fichier de l'exécuteur qui parle à la base."""
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError

from contracts.db import DbConfig, Dialect
from contracts.kpi import ExecutionError

DRIVERS = {
    Dialect.POSTGRES: "postgresql+psycopg",
    Dialect.MYSQL: "mysql+pymysql",
    Dialect.ORACLE: "oracle+oracledb",
}
MAX_ROWS = 1000


def run_query(sql: str, config: DbConfig) -> tuple[list[str], list[tuple]]:
    """Exécute `sql` dans une transaction en lecture seule."""
    engine = create_engine(URL.create(
        drivername=DRIVERS[config.dialect],
        username=config.username, password=config.password,
        host=config.host, port=config.port, database=config.database,
    ))
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            result = conn.exec_driver_sql(
                sql, execution_options={"no_parameters": True})
            columns = list(result.keys())
            rows = [tuple(row) for row in result.fetchmany(MAX_ROWS + 1)]
    except SQLAlchemyError as exc:
        # exc.orig : le message court du SGBD, sans les détails de SQLAlchemy
        reason = str(getattr(exc, "orig", None) or exc).strip().splitlines()[0]
        raise ExecutionError(f"Échec de la requête : {reason}") from exc
    finally:
        engine.dispose()

    if len(rows) > MAX_ROWS:
        raise ExecutionError(
            f"Plus de {MAX_ROWS} lignes : ajoutez un filtre ou un regroupement.")
    return columns, rows
