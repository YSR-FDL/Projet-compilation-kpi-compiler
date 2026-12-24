import json
from pathlib import Path


def normalize_type(sql_type):
    """
    Convertit un type SQLAlchemy en type commun, indépendant du SGBD.
    """

    type_name = type(sql_type).__name__.upper()

    if type_name in ("TINYINT", "SMALLINT", "MEDIUMINT", "INTEGER", "BIGINT"):
        return "INTEGER"
    elif type_name in ("NUMERIC", "DECIMAL", "NUMBER"):
        return "DECIMAL"
    elif type_name in ("FLOAT", "REAL", "DOUBLE", "DOUBLE_PRECISION",
                        "BINARY_FLOAT", "BINARY_DOUBLE"):
        return "FLOAT"
    elif "BOOLEAN" in type_name:
        return "BOOLEAN"
    elif "DATETIME" in type_name or "TIMESTAMP" in type_name:
        return "DATETIME"
    elif type_name == "DATE":
        return "DATE"
    elif "TIME" in type_name:
        return "TIME"
    elif any(word in type_name for word in ("CHAR", "TEXT", "STRING", "CLOB", "ENUM")):
        return "STRING"
    elif any(word in type_name for word in ("BINARY", "BLOB", "BYTEA")):
        return "BINARY"
    elif "JSON" in type_name:
        return "JSON"
    elif "UUID" in type_name:
        return "UUID"

    return "UNKNOWN"


def build_mld(schema, database_name, db_type):
    """
    Transforme les métadonnées extraites en structure MLD normalisée.
    """

    tables = []

    for table_name, details in schema.items():

        # Récupérer les colonnes de la clé primaire
        pk_columns = details["primary_key"].get(
            "constrained_columns", []
        )

        columns = []

        for column in details["columns"]:

            sql_type = column["type"]

            columns.append({
                "name": column["name"],
                "comment": column.get("comment") or None,
                "original_type": str(sql_type),
                "normalized_type": normalize_type(sql_type),
                "primary_key": column["name"] in pk_columns,
                "nullable": column["nullable"],
                "default": str(column["default"])
                if column["default"] is not None else None
            })

        # Une entrée par clé étrangère, même composée
        foreign_keys = [
            {
                "name": fk["name"],
                "columns": fk["constrained_columns"],
                "references_schema": fk["referred_schema"],
                "references_table": fk["referred_table"],
                "references_columns": fk["referred_columns"]
            }
            for fk in details["foreign_keys"]
        ]

        # Construire les contraintes UNIQUE
        unique_constraints = []

        for constraint in details["unique_constraints"]:
            unique_constraints.append({
                "name": constraint["name"],
                "columns": constraint["column_names"]
            })

        # Construire les contraintes CHECK
        check_constraints = []

        for constraint in details["check_constraints"]:
            check_constraints.append({
                "name": constraint["name"],
                "expression": constraint["sqltext"]
            })

        tables.append({
            "name": table_name,
            "comment": details["comment"],
            "columns": columns,
            "primary_key": pk_columns,
            "foreign_keys": foreign_keys,
            "unique_constraints": unique_constraints,
            "check_constraints": check_constraints
        })

    return {
        "database": database_name,
        "db_type": db_type,
        "tables": tables
    }


def save_mld(mld, filename="mld.json"):
    """
    Enregistre le MLD au format JSON dans le dossier output.
    """

    output_dir = Path(__file__).resolve().parent.parent / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / filename

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(mld, file, indent=4, ensure_ascii=False)

    return output_path
