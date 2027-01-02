"""Génération de code SQL — modules/compiler/codegen.py

Phase 4 (dernière) du compilateur : transforme l'AST validé (après lexer,
parser, vérification sémantique) en une requête SQL exécutable par
modules/executor/.

Les jointures sont déduites des clés étrangères (jointures.py), jamais
écrites dans le DSL. Le SQL s'adapte au SGBD (SchemaMetadata.db_type) pour
TOP et PERIODE : PostgreSQL, MySQL et Oracle.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from contracts.db import Dialect
from contracts.schema import SchemaMetadata
from contracts.semantic import SemanticModel

from modules.compiler.jointures import JointureError, arbre_de_jointure
from modules.compiler.semantic_check import (
    colonnes_de_regroupement, groupes_communs, tables_de,
)

# Correspondance DSL -> SQL pour les fonctions d'agrégation.
_SQL_FONCTIONS = {
    "TOTAL": "SUM",
    "MOYENNE": "AVG",
    "NOMBRE": "COUNT",
    "MINIMUM": "MIN",
    "MAXIMUM": "MAX",
}

_SQL_COMPARATEURS = {
    "==": "=",
    "!=": "<>",
    "<": "<",
    "<=": "<=",
    ">": ">",
    ">=": ">=",
}


class CodegenError(Exception):
    """Erreur de génération de code (cas limite non gérable en SQL)."""


class _Portee:
    """Contexte d'une requête : ses alias de table et ses agrégations."""

    def __init__(self, requete: dict[str, Any], alias_tables: dict[str, str]):
        self.requete = requete
        self.alias_tables = alias_tables          # TABLE (majuscules) -> alias SQL
        self.resultats: dict[tuple[str, str | None], str] = {}  # (ALIAS, COL) -> SQL

    def colonne(self, table: str, colonne: str) -> str:
        return f"{self.alias_tables[table.upper()]}.{colonne.lower()}"


class CodeGenerator:
    """Construit une requête SQL à partir de l'AST validé du DSL."""

    def __init__(self, ast: dict[str, Any], sem: SemanticModel):
        self.ast = ast
        self.mld: SchemaMetadata = sem.mld
        self.dialecte = sem.mld.db_type
        # Alias SQL courts, uniques dans TOUTE la requête : une sous-requête
        # corrélée ne doit pas masquer les alias de la requête externe.
        self._alias_pris: set[str] = set()

    # -- Point d'entrée ---------------------------------------------------

    def generer(self) -> str:
        if self.ast["type"] != "union":
            return self._requete(self.ast)
        branches = []
        for numero, script in enumerate(self.ast["scripts"], start=1):
            sql = self._requete(script)
            # ORDER BY / LIMIT propres à un script : il faut l'isoler.
            if "trie_par" in script or "top" in script:
                sql = f"SELECT * FROM ({sql}) u{numero}"
            branches.append(sql)
        return " UNION ".join(branches)

    # -- Une requête (script ou sous-requête) ----------------------------------

    def _requete(self, requete: dict[str, Any], externe: _Portee | None = None) -> str:
        """`externe` n'est fourni que pour une sous-requête."""
        tables = tables_de(requete, self.mld)
        if not tables:
            raise CodegenError("Aucune table référencée dans le script.")
        portee = _Portee(requete, {t.upper(): self._nouvel_alias(t) for t in tables})
        from_sql = self._from_join(tables, portee)

        select: list[str] = []
        group_by = [portee.colonne(t, c) for t, c in colonnes_de_regroupement(requete)]
        sous_requete = externe is not None

        if not sous_requete:  # colonnes de regroupement d'abord
            for ref in requete.get("regroupe_par", {}).get("colonnes", []):
                for c in ref["colonnes"]:
                    select.append(f"{portee.colonne(ref['table'], c)} AS {c.lower()}")

        for item in requete["affiche"]["agregations"]:
            for cle, nom, sql in self._agregats(item, portee):
                portee.resultats[(item["alias"].upper(), cle)] = sql
                select.append(sql if sous_requete else f"{sql} AS {nom}")

        conditions = self._where(requete, portee)
        if externe is not None and groupes_communs(requete, externe.requete):
            # Appariement groupe par groupe (y compris le groupe NULL).
            for table, col in colonnes_de_regroupement(requete):
                ici, la_bas = portee.colonne(table, col), externe.colonne(table, col)
                conditions.append(f"({ici} = {la_bas} OR ({ici} IS NULL AND {la_bas} IS NULL))")

        distinct = "DISTINCT " if requete["affiche"]["distinct"] else ""
        morceaux = [f"SELECT {distinct}{', '.join(select)}", f"FROM {from_sql}"]
        if conditions:
            morceaux.append("WHERE " + " AND ".join(conditions))
        if group_by:
            morceaux.append("GROUP BY " + ", ".join(group_by))
        if "si_resultat" in requete:
            morceaux.append("HAVING " + self._expr_logique(requete["si_resultat"]["condition"], portee))
        if "trie_par" in requete:
            morceaux.append("ORDER BY " + self._order_by(requete["trie_par"]))
        if "top" in requete:
            morceaux.append(self._limite(requete["top"]["valeur"]))
        return " ".join(morceaux)

    # -- Alias et FROM + JOIN -------------------------------------------------

    def _nouvel_alias(self, table: str) -> str:
        base = table[0].lower()
        alias, compteur = base, 2
        while alias in self._alias_pris:
            alias = f"{base}{compteur}"
            compteur += 1
        self._alias_pris.add(alias)
        return alias

    def _from_join(self, tables: list[str], portee: _Portee) -> str:
        try:
            arbre = arbre_de_jointure(self.mld, tables)
        except JointureError as exc:  # déjà bloqué par semantic_check.py
            raise CodegenError(str(exc)) from exc

        alias = portee.alias_tables
        morceaux = [f"{tables[0].lower()} {alias[tables[0].upper()]}"]
        for nouvelle, arete in arbre:
            if nouvelle.upper() not in alias:  # table intermédiaire
                alias[nouvelle.upper()] = self._nouvel_alias(nouvelle)
            enfant, parent = alias[arete.enfant.upper()], alias[arete.parent.upper()]
            conditions = " AND ".join(
                f"{enfant}.{c.lower()} = {parent}.{rc.lower()}"
                for c, rc in zip(arete.fk.columns, arete.fk.references_columns)
            )
            morceaux.append(f"JOIN {nouvelle.lower()} {alias[nouvelle.upper()]} ON {conditions}")
        return " ".join(morceaux)

    # -- Agrégations et calculs --------------------------------------------------

    def _agregats(self, item: dict[str, Any], portee: _Portee):
        """Renvoie (clé de colonne, nom de résultat, SQL) pour un élément d'AFFICHER."""
        alias, noeud = item["alias"], item["agregation"]
        if noeud["type"] == "agregation":
            argument = noeud["expression"]
            if isinstance(argument, dict) and argument["type"] == "colonne_ref" \
                    and len(argument["colonnes"]) > 1:
                # Règle n°7 : un résultat par colonne, nommé {alias}_{colonne}.
                for c in argument["colonnes"]:
                    une = {**noeud, "expression": {**argument, "colonnes": [c]}}
                    yield c.upper(), f"{alias}_{c.lower()}", self._expression_agregee(une, portee)
                return
        yield None, alias, self._expression_agregee(noeud, portee)

    def _expression_agregee(self, noeud: Any, portee: _Portee) -> str:
        if isinstance(noeud, (int, float)):
            return str(noeud)
        if noeud["type"] == "agregation":
            distinct = "DISTINCT " if noeud["distinct"] else ""
            argument = self._arithmetique(noeud["expression"], portee)
            return f"{_SQL_FONCTIONS[noeud['fonction']]}({distinct}{argument})"
        if noeud["type"] == "sous_requete":
            return f"({self._requete(noeud, externe=portee)})"

        gauche = self._expression_agregee(noeud["gauche"], portee)
        droite = self._expression_agregee(noeud["droite"], portee)
        if noeud["operateur"] == "/":
            # "* 1.0" : un ratio de deux comptes ne doit pas être tronqué à 0.
            return f"({gauche} * 1.0 / {self._diviseur(noeud['droite'], droite)})"
        return f"({gauche} {noeud['operateur']} {droite})"

    def _arithmetique(self, noeud: Any, portee: _Portee) -> str:
        if isinstance(noeud, str):
            echappe = noeud.replace("'", "''")
            return f"'{echappe}'"
        if isinstance(noeud, (int, float)):
            return str(noeud)
        if noeud["type"] == "colonne_ref":
            return portee.colonne(noeud["table"], noeud["colonnes"][0])
        gauche = self._arithmetique(noeud["gauche"], portee)
        droite = self._arithmetique(noeud["droite"], portee)
        operateur = noeud["operateur"]
        if operateur in ("/", "%"):
            droite = self._diviseur(noeud["droite"], droite)
        if operateur == "%" and self.dialecte == Dialect.ORACLE:
            return f"MOD({gauche}, {droite})"
        return f"({gauche} {operateur} {droite})"

    @staticmethod
    def _diviseur(noeud: Any, sql: str) -> str:
        """Un diviseur nul à l'exécution donne NULL au lieu de faire échouer la requête."""
        return sql if isinstance(noeud, (int, float)) else f"NULLIF({sql}, 0)"

    # -- WHERE (SI et PERIODE) ------------------------------------------------

    def _where(self, requete: dict[str, Any], portee: _Portee) -> list[str]:
        """Liste de conditions, reliées ensuite par AND."""
        conditions = []
        if "si" in requete:
            conditions.append(self._expr_logique(requete["si"]["condition"], portee))
        if "periode" in requete:
            conditions += self._periode(requete["periode"], portee)
        return conditions

    def _periode(self, periode: dict[str, Any], portee: _Portee) -> list[str]:
        ref = periode["colonne"]
        col = portee.colonne(ref["table"], ref["colonnes"][0])
        # Bornes "début inclus, lendemain de la fin exclu" : correct aussi pour
        # une colonne DATETIME (toute la dernière journée est incluse).
        if periode["operateur"] == "ENTRE":
            debut = periode["debut"]
            lendemain = date.fromisoformat(periode["fin"]) + timedelta(days=1)
            return [f"{col} >= DATE '{debut}'", f"{col} < DATE '{lendemain.isoformat()}'"]

        unite = periode["unite"]  # fenêtre glissante se terminant aujourd'hui
        if self.dialecte == Dialect.ORACLE:
            jour = "TRUNC(CURRENT_DATE)"
            debut = {"JOUR": f"{jour} - 1", "MOIS": f"ADD_MONTHS({jour}, -1)",
                     "ANNEE": f"ADD_MONTHS({jour}, -12)"}[unite]
            return [f"{col} >= {debut}", f"{col} < {jour} + 1"]
        nom = {"JOUR": "DAY", "MOIS": "MONTH", "ANNEE": "YEAR"}[unite]
        if self.dialecte == Dialect.MYSQL:
            un, un_jour = f"INTERVAL 1 {nom}", "INTERVAL 1 DAY"
        else:
            un, un_jour = f"INTERVAL '1 {nom.lower()}'", "INTERVAL '1 day'"
        return [f"{col} >= CURRENT_DATE - {un}", f"{col} < CURRENT_DATE + {un_jour}"]

    # -- Expressions logiques (WHERE et HAVING) -----------------------------------

    def _expr_logique(self, noeud: dict[str, Any], portee: _Portee) -> str:
        type_noeud = noeud["type"]
        if type_noeud == "logique":
            op = "AND" if noeud["operateur"] == "&&" else "OR"
            return (f"({self._expr_logique(noeud['gauche'], portee)} {op} "
                    f"{self._expr_logique(noeud['droite'], portee)})")
        if type_noeud == "negation":
            return f"NOT ({self._expr_logique(noeud['expression'], portee)})"
        if type_noeud == "condition":
            gauche = self._operande(noeud["gauche"], portee)
            droite = self._operande(noeud["droite"], portee)
            if noeud.get("au_moins_un"):
                droite = f"ANY {droite}"
            return f"{gauche} {_SQL_COMPARATEURS[noeud['comparateur']]} {droite}"
        raise CodegenError(f"Nœud d'expression inattendu : {type_noeud!r}")

    def _operande(self, operande: Any, portee: _Portee) -> str:
        if isinstance(operande, dict) and operande["type"] == "resultat_ref":
            # SQL n'accepte pas un alias dans HAVING : on répète l'agrégation.
            colonne = operande["colonne"].upper() if operande["colonne"] else None
            return portee.resultats[(operande["alias"].upper(), colonne)]
        if isinstance(operande, dict) and operande["type"] == "sous_requete":
            return f"({self._requete(operande, externe=portee)})"
        return self._arithmetique(operande, portee)

    # -- ORDER BY et TOP --------------------------------------------------------

    @staticmethod
    def _order_by(trie_par: dict[str, Any]) -> str:
        sens = "DESC" if trie_par["sens"] == "DECROISSANT" else "ASC"
        nom = trie_par["alias"]
        if "colonne" in trie_par:
            nom = f"{nom}_{trie_par['colonne'].lower()}"
        # L'alias est déjà le nom de colonne du résultat SQL (AS alias dans le SELECT).
        return f"{nom} {sens}"

    def _limite(self, valeur: int) -> str:
        if self.dialecte == Dialect.ORACLE:
            return f"FETCH FIRST {valeur} ROWS ONLY"
        return f"LIMIT {valeur}"


def generate_sql(ast: dict[str, Any], sem: SemanticModel) -> str:
    """Point d'entrée pratique : AST validé + SemanticModel -> requête SQL."""
    return CodeGenerator(ast, sem).generer()
