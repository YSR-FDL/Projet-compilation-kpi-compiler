"""Tests du compilateur DSL complet : modules/compiler/.

Les tests de refus et de structure ne demandent aucune base. Les tests
d'exécution comparent de vrais résultats et sont ignorés si la variable
KPI_TEST_PG_DSN n'est pas définie, ex. :
    KPI_TEST_PG_DSN="host=localhost dbname=test user=postgres password=..."
Ils créent leurs tables dans une transaction annulée à la fin.
"""
import os
from decimal import Decimal
from pathlib import Path

import pytest

from contracts.db import Dialect
from contracts.schema import Column, ForeignKey, NormalizedType as T, SchemaMetadata, Table
from contracts.semantic import SemanticModel
from modules.compiler import compile_script


def _table(nom, colonnes, fks=()):
    return Table(
        name=nom,
        columns=[Column(name=c, original_type=t.value, normalized_type=t) for c, t in colonnes],
        foreign_keys=[ForeignKey(columns=[c], references_table=r, references_columns=[rc])
                      for c, r, rc in fks],
    )


def _modele(dialecte=Dialect.POSTGRES) -> SemanticModel:
    return SemanticModel(mld=SchemaMetadata(database="t", db_type=dialecte, tables=[
        _table("dept", [("deptno", T.INTEGER), ("dname", T.STRING), ("loc", T.STRING)]),
        _table("emp", [("empno", T.INTEGER), ("ename", T.STRING), ("job", T.STRING),
                       ("hiredate", T.DATE), ("sal", T.DECIMAL), ("comm", T.DECIMAL),
                       ("deptno", T.INTEGER)], [("deptno", "dept", "deptno")]),
        _table("categorie", [("id", T.INTEGER), ("libelle", T.STRING)]),
        _table("produit", [("id", T.INTEGER), ("categorie_id", T.INTEGER), ("prix", T.DECIMAL)],
               [("categorie_id", "categorie", "id")]),
        _table("vente", [("id", T.INTEGER), ("produit_id", T.INTEGER), ("quantite", T.INTEGER),
                         ("date_vente", T.DATETIME)], [("produit_id", "produit", "id")]),
        _table("contractuel", [("id", T.INTEGER)]),
        # Deux clés vers la même table : jointure ambiguë.
        _table("transfert", [("id", T.INTEGER), ("origine", T.INTEGER), ("destination", T.INTEGER)],
               [("origine", "dept", "deptno"), ("destination", "dept", "deptno")]),
    ]))


TOTAL = "AFFICHER TOTAL(EMP[SAL]) APPELÉ t "
PAR_DEPT = TOTAL + "REGROUPE_PAR DEPT[DNAME] "


# -- Refus ---------------------------------------------------------------

def _imbrique(niveaux: int) -> str:
    sous = "(AFFICHER MOYENNE(EMP[SAL]) APPELÉ m)"
    for _ in range(niveaux - 1):
        sous = f"(AFFICHER MOYENNE(EMP[SAL]) APPELÉ m SI_RESULTAT m > {sous})"
    return TOTAL + f"SI_RESULTAT t > {sous}"


@pytest.mark.parametrize("script, extrait", [
    (TOTAL + "TOP abc", "entier"),
    (TOTAL + "TOP 2.5", "entier"),
    (TOTAL + "TOP 5 TRIE_PAR t", "Fin du script"),
    (TOTAL + "n'importe", "Caractère inattendu"),
    (TOTAL + "TRIE_PAR inconnu", "aucune colonne de résultat"),
    ("AFFICHER TOTAL(EMP[SAL]) APPELÉ 5", "identifiant"),
    (TOTAL + ", NOMBRE(EMP[EMPNO]) APPELÉ t", "même nom"),
    ("AFFICHER TOTAL(EMP[ENAME] + 1) APPELÉ t", "n'est pas numérique"),
    ("AFFICHER TOTAL(EMP[SAL] / 0) APPELÉ t", "Division par zéro"),
    ("AFFICHER TOTAL(EMP[SAL]) % NOMBRE(EMP[EMPNO]) APPELÉ t", "APPELÉ"),
    ("AFFICHER TOTAL(EMP[SAL, COMM] * 2) APPELÉ t", "une seule colonne"),
    (TOTAL + "SI_RESULTAT inconnu > 1", "n'est pas un alias"),
    (TOTAL + 'SI_RESULTAT t > "abc"', "Comparaison impossible"),
    (PAR_DEPT + "SI_RESULTAT EMP[SAL] > 1", "REGROUPE_PAR"),
    ("AFFICHER TOTAL(EMP[SAL, COMM]) APPELÉ t SI_RESULTAT t > 1", "précisez laquelle"),
    (TOTAL + "SI (AFFICHER TOTAL(EMP[SAL])) > 1", "sous-requête"),
    (TOTAL + "SI_RESULTAT t > (AFFICHER TOTAL(EMP[SAL]) REGROUPE_PAR EMP[JOB])", "AU_MOINS_UN"),
    (TOTAL + "SI_RESULTAT t > AU_MOINS_UN 5", "AU_MOINS_UN doit"),
    (TOTAL + "PERIODE EMP[SAL] DERNIER MOIS", "DATE"),
    (TOTAL + 'PERIODE EMP[HIREDATE] ENTRE "2026-02-30" ET "2026-03-01"', "Date invalide"),
    (TOTAL + 'PERIODE EMP[HIREDATE] ENTRE "2026-03-02" ET "2026-03-01"', "après"),
    (TOTAL + "PERIODE EMP[HIREDATE] DERNIER 5", "JOUR, MOIS ou ANNEE"),
    (TOTAL + "UNION AFFICHER NOMBRE(CONTRACTUEL[ID]) APPELÉ n REGROUPE_PAR CONTRACTUEL[ID]",
     "UNION"),
    ("AFFICHER NOMBRE(CONTRACTUEL[ID]) APPELÉ n REGROUPE_PAR DEPT[DNAME]", "relier"),
    ("AFFICHER NOMBRE(TRANSFERT[ID]) APPELÉ n REGROUPE_PAR DEPT[DNAME]", "ambiguë"),
    (_imbrique(4), "imbriquées"),
])
def test_script_refuse(script, extrait):
    resultat = compile_script(script, _modele())
    assert resultat.sql is None
    assert any(extrait in m.message for m in resultat.errors), [m.message for m in resultat.errors]


def test_trois_niveaux_acceptes():
    assert compile_script(_imbrique(3), _modele()).success


@pytest.mark.parametrize("dialecte, limite, periode", [
    (Dialect.POSTGRES, "LIMIT 3", "INTERVAL '1 month'"),
    (Dialect.MYSQL, "LIMIT 3", "INTERVAL 1 MONTH"),
    (Dialect.ORACLE, "FETCH FIRST 3 ROWS ONLY", "ADD_MONTHS"),
])
def test_dialectes(dialecte, limite, periode):
    sql = compile_script(TOTAL + "PERIODE EMP[HIREDATE] DERNIER MOIS TOP 3", _modele(dialecte)).sql
    assert limite in sql and periode in sql


# -- Exécution sur PostgreSQL ------------------------------------------------

@pytest.fixture(scope="module")
def curseur():
    dsn = os.getenv("KPI_TEST_PG_DSN")
    if not dsn:
        pytest.skip("KPI_TEST_PG_DSN non défini")
    psycopg = pytest.importorskip("psycopg")
    seed = (Path(__file__).parent.parent / "db" / "seed_scott_postgres.sql").read_text("utf-8")
    with psycopg.connect(dsn) as conn:
        cur = conn.cursor()
        cur.execute("CREATE SCHEMA test_dsl; SET LOCAL search_path TO test_dsl")
        cur.execute(seed)
        cur.execute("""
            CREATE TABLE categorie (id int PRIMARY KEY, libelle text);
            CREATE TABLE produit (id int PRIMARY KEY, categorie_id int REFERENCES categorie, prix numeric);
            CREATE TABLE vente (id int PRIMARY KEY, produit_id int REFERENCES produit,
                                quantite int, date_vente timestamp);
            CREATE TABLE contractuel (id int PRIMARY KEY);
            INSERT INTO categorie VALUES (1, 'A');
            INSERT INTO produit VALUES (1, 1, 10);
            INSERT INTO vente VALUES
                (1, 1, 2, CURRENT_DATE + time '15:00'),
                (2, 1, 3, CURRENT_DATE - interval '10 days'),
                (3, 1, 100, '2000-01-31 18:00'),
                (4, 1, 1000, CURRENT_DATE + interval '10 days');
            INSERT INTO contractuel VALUES (1), (2);
        """)
        yield cur
        conn.rollback()


def _executer(curseur, script):
    resultat = compile_script(script, _modele())
    assert resultat.success, [m.message for m in resultat.errors]
    curseur.execute(resultat.sql)
    lignes = [tuple(round(float(v), 2) if isinstance(v, Decimal) else v for v in ligne)
              for ligne in curseur.fetchall()]
    return sorted(lignes, key=repr)


TOUS = [("ACCOUNTING", 8750), ("RESEARCH", 10875), ("SALES", 9400)]
VENTES = "AFFICHER TOTAL(VENTE[QUANTITE]) APPELÉ q PERIODE VENTE[DATE_VENTE] "


@pytest.mark.parametrize("script, attendu", [
    # DISTINCT : trois départements, dont deux ont le même nombre de métiers
    ("AFFICHER NOMBRE(DISTINCT EMP[JOB]) APPELÉ n REGROUPE_PAR EMP[DEPTNO]",
     [(10, 3), (20, 3), (30, 3)]),
    ("AFFICHER DISTINCT NOMBRE(EMP[DEPTNO]) APPELÉ n", [(14,)]),
    ("AFFICHER NOMBRE(DISTINCT EMP[DEPTNO]) APPELÉ n", [(3,)]),
    # Arithmétique
    ("AFFICHER TOTAL(EMP[SAL] - EMP[COMM]) APPELÉ net", [(3400,)]),
    ("AFFICHER TOTAL((EMP[SAL] + EMP[SAL]) * 2 - EMP[SAL]) APPELÉ x", [(87075,)]),
    ("AFFICHER TOTAL(EMP[SAL] - 100 - 100) APPELÉ x", [(26225,)]),
    ("AFFICHER NOMBRE(EMP[DEPTNO]) / NOMBRE(EMP[EMPNO]) APPELÉ r", [(1,)]),
    ("AFFICHER TOTAL(EMP[COMM]) / NOMBRE(EMP[COMM]) APPELÉ r", [(550,)]),
    (TOTAL + "SI (EMP[SAL] + 100) * 2 > 10000", [(5000,)]),
    (TOTAL + "SI (EMP[SAL] > 4000 || EMP[SAL] < 900) && !(EMP[DEPTNO] == 20)", [(5000,)]),
    # Plusieurs agrégations
    ("AFFICHER TOTAL(EMP[SAL]) APPELÉ t, NOMBRE(EMP[EMPNO]) APPELÉ n", [(29025, 14)]),
    # SI_RESULTAT
    (PAR_DEPT + "SI_RESULTAT t > 9000", TOUS[1:]),
    (PAR_DEPT + 'SI_RESULTAT t > 9000 && DEPT[DNAME] != "SALES"', [TOUS[1]]),
    ("AFFICHER TOTAL(EMP[SAL, COMM]) APPELÉ x REGROUPE_PAR DEPT[DNAME] SI_RESULTAT x[COMM] > 0 "
     "TRIE_PAR x[SAL]", [("SALES", 2200, 9400)]),
    # Sous-requêtes : scalaire, ratio, appariée par groupe, AU_MOINS_UN
    (PAR_DEPT + "SI_RESULTAT t > (AFFICHER MOYENNE(EMP[SAL]) APPELÉ m)", TOUS),
    ("AFFICHER TOTAL(EMP[SAL]) / (AFFICHER TOTAL(EMP[SAL])) APPELÉ part REGROUPE_PAR DEPT[DNAME]",
     [("ACCOUNTING", 0.3), ("RESEARCH", 0.37), ("SALES", 0.32)]),
    (PAR_DEPT + "SI_RESULTAT t == (AFFICHER TOTAL(EMP[SAL]) REGROUPE_PAR DEPT[DNAME])", TOUS),
    ("AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ n REGROUPE_PAR DEPT[DNAME] SI_RESULTAT n < AU_MOINS_UN "
     "(AFFICHER NOMBRE(EMP[EMPNO]) REGROUPE_PAR EMP[JOB])", [("ACCOUNTING", 3)]),
    # PERIODE
    (VENTES + "DERNIER JOUR", [(2,)]),
    (VENTES + "DERNIER MOIS", [(5,)]),
    (VENTES + 'ENTRE "2000-01-01" ET "2000-01-31"', [(100,)]),
    (VENTES.replace("PERIODE", "SI VENTE[QUANTITE] > 2 || VENTE[QUANTITE] < 0 PERIODE")
     + "DERNIER MOIS", [(3,)]),
    # Jointure transitive vente -> produit -> categorie
    ("AFFICHER TOTAL(VENTE[QUANTITE] * PRODUIT[PRIX]) APPELÉ ca REGROUPE_PAR CATEGORIE[LIBELLE]",
     [("A", 11050)]),
    # UNION, avec TRIE_PAR / TOP dans une branche
    ("AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ n UNION AFFICHER NOMBRE(CONTRACTUEL[ID]) APPELÉ n",
     [(14,), (2,)]),
    (PAR_DEPT + "TRIE_PAR t DECROISSANT TOP 1 UNION "
     "AFFICHER NOMBRE(EMP[EMPNO]) APPELÉ n REGROUPE_PAR EMP[JOB] SI_RESULTAT n > 3 TOP 5",
     [("CLERK", 4), ("RESEARCH", 10875), ("SALESMAN", 4)]),
])
def test_resultat(curseur, script, attendu):
    assert _executer(curseur, script) == sorted(attendu, key=repr)
