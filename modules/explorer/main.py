from getpass import getpass

from modules.explorer.database import create_db_engine
from modules.explorer.explorer import explore_database
from modules.explorer.schema_builder import build_mld, save_mld


def main():
    print("=== Exploration et reconstruction du MLD ===")

    engine = None

    try:
        db_type = input("Type (postgresql/mysql/oracle) : ").strip().lower()
        host = input("Host : ").strip()
        port = int(input("Port : "))
        database = input("Nom de la base : ").strip()
        username = input("Utilisateur : ").strip()
        password = getpass("Mot de passe : ")

        engine = create_db_engine(
            db_type=db_type,
            username=username,
            password=password,
            host=host,
            port=port,
            database=database
        )

        print("\nConnexion à la base de données...")

        # 1. Explorer la base
        schema = explore_database(engine)

        print("Exploration terminée !")

        # 2. Construire le MLD
        mld = build_mld(schema=schema, database_name=database, db_type=db_type)

        print("Reconstruction du MLD terminée !")

        # 3. Enregistrer le MLD en JSON
        output_path = save_mld(mld)

        print("\nFichier MLD généré avec succès !")
        print("Emplacement :", output_path)

        print("\nNombre de tables :", len(mld["tables"]))

    except Exception as error:
        print("\nErreur :", error)

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
    