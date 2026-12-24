from sqlalchemy import inspect


def explore_database(engine):

    inspector = inspect(engine)

    schema = {}

    # Récupérer les tables
    tables = inspector.get_table_names()

    for table_name in tables:

        # Récupérer les colonnes
        columns = inspector.get_columns(table_name)

        # Récupérer la clé primaire
        primary_key = inspector.get_pk_constraint(table_name)

        # Récupérer les clés étrangères
        foreign_keys = inspector.get_foreign_keys(table_name)

        # Récupérer les contraintes UNIQUE
        unique_constraints = inspector.get_unique_constraints(table_name)

        # Récupérer les contraintes CHECK
        check_constraints = inspector.get_check_constraints(table_name)

        # Récupérer le commentaire de la table
        comment = inspector.get_table_comment(table_name)["text"]

        schema[table_name] = {
            "comment": comment or None,
            "columns": columns,
            "primary_key": primary_key,
            "foreign_keys": foreign_keys,
            "unique_constraints": unique_constraints,
            "check_constraints": check_constraints
        }

    return schema
