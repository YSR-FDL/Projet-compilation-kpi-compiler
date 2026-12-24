"""Module explorer : point d'entrée public."""
from contracts.db import DbConfig
from contracts.schema import SchemaMetadata
from modules.explorer.database import create_db_engine
from modules.explorer.explorer import explore_database
from modules.explorer.schema_builder import build_mld


def explore(config: DbConfig) -> SchemaMetadata:
    """Explore la base et retourne son MLD."""
    engine = create_db_engine(
        db_type=config.dialect.value,
        username=config.username,
        password=config.password,
        host=config.host,
        port=config.port,
        database=config.database,
    )
    try:
        raw = explore_database(engine)
        mld = build_mld(raw, config.database, config.dialect.value)
    finally:
        engine.dispose()       # toujours libérer la connexion, même en cas d'erreur
    return SchemaMetadata.model_validate(mld)