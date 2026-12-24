from sqlalchemy import create_engine, URL

DATABASE_DRIVERS = {
    "postgresql": "postgresql+psycopg",
    "mysql": "mysql+pymysql",
    "oracle": "oracle+oracledb"
}


def create_db_engine(db_type, username, password, host, port, database):
    """Crée un moteur SQLAlchemy pour le SGBD sélectionné."""

    if db_type not in DATABASE_DRIVERS:
        raise ValueError(f"SGBD non supporté : {db_type}")

    # Construire l'URL de connexion
    database_url = URL.create(
        drivername=DATABASE_DRIVERS[db_type],
        username=username,
        password=password,
        host=host,
        port=port,
        database=database
    )

    engine = create_engine(database_url)

    return engine
