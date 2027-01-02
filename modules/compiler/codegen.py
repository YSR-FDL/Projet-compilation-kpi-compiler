"""Génération de code SQL — modules/compiler/codegen.py

Phase 4 (dernière) du compilateur : transforme l'AST validé (après lexer,
parser, vérification sémantique) en une requête SQL exécutable par
modules/executor/.

Couvre le sous-ensemble du DSL traité par parser.py : AFFICHER (une ou
plusieurs agrégations), REGROUPE_PAR, SI (WHERE), TRIE_PAR (ORDER BY),
TOP (LIMIT). Les jointures sont déduites automatiquement des clés
étrangères du schéma (SchemaMetadata), jamais écrites dans le DSL
(cohérent avec le README du projet).
"""
from __future__ import annotations

from typing import Any

from contracts.schema import SchemaMetadata, Table
from contracts.semantic import SemanticModel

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


class CodeGenerator:
    """Construit une requête SQL à partir de l'AST validé du DSL."""

    def __init__(self, ast: dict[str, Any], sem: SemanticModel):
        self.ast = ast
        self.sem = sem
        self.mld: SchemaMetadata = sem.mld
        # Alias SQL courts, un par table utilisée (première lettre en minuscule,
        # ex. EMP -> e, DEPT -> d), pour générer un SQL lisible.
        self._alias: dict[str, str] = {}

    # -- Point d'entrée ---------------------------------------------------

    def generer(self) -> str:
        tables = self._tables_utilisees()
        self._construire_alias(tables)

        select_sql = self._generer_select()
        from_sql = self._generer_from_join(tables)
        where_sql = self._generer_where()
        group_by_sql = self._generer_group_by()
        order_by_sql = self._generer_order_by()
        limit_sql = self._generer_limit()

        morceaux = [f"SELECT {select_sql}", f"FROM {from_sql}"]
        if where_sql:
            morceaux.append(f"WHERE {where_sql}")
        if group_by_sql:
            morceaux.append(f"GROUP BY {group_by_sql}")
        if order_by_sql:
            morceaux.append(f"ORDER BY {order_by_sql}")
        if limit_sql:
            morceaux.append(f"LIMIT {limit_sql}")
        return " ".join(morceaux)

    # -- Collecte des tables utilisées dans tout le script ---------------------

    def _tables_utilisees(self) -> list[str]:
        noms: set[str] = set()
        for item in self.ast["affiche"]["agregations"]:
            noms.add(item["agregation"]["colonne"]["table"])
        if self.ast.get("regroupe_par") is not None:
            for colonne_ref in self.ast["regroupe_par"]["colonnes"]:
                noms.add(colonne_ref["table"])
        if self.ast.get("si") is not None:
            self._collecter_tables_expr(self.ast["si"]["condition"], noms)
        return sorted(noms)

    def _collecter_tables_expr(self, noeud: dict[str, Any], noms: set[str]) -> None:
        type_noeud = noeud.get("type")
        if type_noeud == "logique":
            self._collecter_tables_expr(noeud["gauche"], noms)
            self._collecter_tables_expr(noeud["droite"], noms)
        elif type_noeud == "negation":
            self._collecter_tables_expr(noeud["expression"], noms)
        elif type_noeud == "condition":
            for cote in (noeud["gauche"], noeud["droite"]):
                if isinstance(cote, dict) and cote.get("type") == "colonne_ref":
                    noms.add(cote["table"])

    def _construire_alias(self, tables: list[str]) -> None:
        utilises: set[str] = set()
        for nom in tables:
            base = nom[0].lower()
            alias = base
            compteur = 2
            while alias in utilises:
                alias = f"{base}{compteur}"
                compteur += 1
            self._alias[nom] = alias
            utilises.add(alias)

    def _col_sql(self, table: str, colonne: str) -> str:
        return f"{self._alias[table]}.{colonne.lower()}"

    # -- SELECT -----------------------------------------------------------

    def _generer_select(self) -> str:
        colonnes_select: list[str] = []

        # Colonnes de regroupement d'abord (cohérent avec l'ordre du SQL généré
        # dans orchestrator/mocks.py : dname puis masse_salariale).
        if self.ast.get("regroupe_par") is not None:
            for colonne_ref in self.ast["regroupe_par"]["colonnes"]:
                table = colonne_ref["table"]
                for nom_colonne in colonne_ref["colonnes"]:
                    colonnes_select.append(
                        f"{self._col_sql(table, nom_colonne)} AS {nom_colonne.lower()}"
                    )

        for item in self.ast["affiche"]["agregations"]:
            agregation = item["agregation"]
            alias = item["alias"]
            fonction_sql = _SQL_FONCTIONS[agregation["fonction"]]
            colonne_ref = agregation["colonne"]
            table = colonne_ref["table"]
            noms_colonnes = colonne_ref["colonnes"]

            if len(noms_colonnes) == 1:
                col_sql = self._col_sql(table, noms_colonnes[0])
                colonnes_select.append(f"{fonction_sql}({col_sql}) AS {alias}")
            else:
                # Agrégation multi-colonnes (règle n°7) : un résultat par colonne,
                # nommé {alias}_{colonne} (règle n°7 / décision utilisateur).
                for nom_colonne in noms_colonnes:
                    col_sql = self._col_sql(table, nom_colonne)
                    nom_resultat = f"{alias}_{nom_colonne.lower()}"
                    colonnes_select.append(f"{fonction_sql}({col_sql}) AS {nom_resultat}")

        return ", ".join(colonnes_select)

    # -- FROM + JOIN (déduits des clés étrangères) -----------------------------

    def _generer_from_join(self, tables: list[str]) -> str:
        if not tables:
            raise CodegenError("Aucune table référencée dans le script.")

        premiere = tables[0]
        morceaux = [f"{premiere.lower()} {self._alias[premiere]}"]

        dejas_jointes = {premiere}
        restantes = list(tables[1:])

        # Jointure itérative simple : relie chaque nouvelle table à une table
        # déjà jointe via une clé étrangère (graphe à 2 tables traité par
        # semantic_check.py ; ici on suppose déjà l'existence d'une relation).
        while restantes:
            progres = False
            for nom in list(restantes):
                cible = self._trouver_relation(nom, dejas_jointes)
                if cible is not None:
                    autre, on_gauche, fk = cible
                    morceaux.append(self._jointure_sql(nom, autre, on_gauche, fk))
                    dejas_jointes.add(nom)
                    restantes.remove(nom)
                    progres = True
            if not progres:
                # Ne devrait pas arriver : semantic_check.py a déjà bloqué ce cas.
                raise CodegenError(
                    f"Impossible de déduire les jointures pour les tables : {restantes}"
                )
        return " ".join(morceaux)

    def _trouver_relation(self, nom: str, dejas_jointes: set[str]):
        table = self.mld.get_table(nom)
        for autre in dejas_jointes:
            table_autre = self.mld.get_table(autre)
            for fk in table.foreign_keys:
                if fk.references_table.upper() == autre.upper():
                    return (autre, True, fk)   # nom (gauche, referme vers autre)
            for fk in table_autre.foreign_keys:
                if fk.references_table.upper() == nom.upper():
                    return (autre, False, fk)  # autre référence nom
        return None

    def _jointure_sql(self, nom: str, autre: str, on_gauche: bool, fk) -> str:
        alias_nom = self._alias[nom]
        alias_autre = self._alias[autre]
        if on_gauche:
            # nom.fk.columns -> autre.fk.references_columns
            conditions = " AND ".join(
                f"{alias_nom}.{c.lower()} = {alias_autre}.{rc.lower()}"
                for c, rc in zip(fk.columns, fk.references_columns)
            )
        else:
            conditions = " AND ".join(
                f"{alias_autre}.{c.lower()} = {alias_nom}.{rc.lower()}"
                for c, rc in zip(fk.columns, fk.references_columns)
            )
        return f"JOIN {nom.lower()} {alias_nom} ON {conditions}"

    # -- WHERE (clause SI) ---------------------------------------------------

    def _generer_where(self) -> str | None:
        if self.ast.get("si") is None:
            return None
        return self._expr_sql(self.ast["si"]["condition"])

    def _expr_sql(self, noeud: dict[str, Any]) -> str:
        type_noeud = noeud.get("type")
        if type_noeud == "logique":
            op = "AND" if noeud["operateur"] == "&&" else "OR"
            return f"({self._expr_sql(noeud['gauche'])} {op} {self._expr_sql(noeud['droite'])})"
        if type_noeud == "negation":
            return f"NOT ({self._expr_sql(noeud['expression'])})"
        if type_noeud == "condition":
            gauche = self._operande_sql(noeud["gauche"])
            droite = self._operande_sql(noeud["droite"])
            comparateur = _SQL_COMPARATEURS[noeud["comparateur"]]
            return f"{gauche} {comparateur} {droite}"
        raise CodegenError(f"Nœud d'expression inattendu : {type_noeud!r}")

    def _operande_sql(self, operande: Any) -> str:
        if isinstance(operande, dict) and operande.get("type") == "colonne_ref":
            return self._col_sql(operande["table"], operande["colonnes"][0])
        if isinstance(operande, str):
            echappe = operande.replace("'", "''")
            return f"'{echappe}'"
        return str(operande)  # int/float

    # -- GROUP BY -----------------------------------------------------------

    def _generer_group_by(self) -> str | None:
        if self.ast.get("regroupe_par") is None:
            return None
        colonnes = []
        for colonne_ref in self.ast["regroupe_par"]["colonnes"]:
            table = colonne_ref["table"]
            for nom_colonne in colonne_ref["colonnes"]:
                colonnes.append(self._col_sql(table, nom_colonne))
        return ", ".join(colonnes)

    # -- ORDER BY (clause TRIE_PAR) ---------------------------------------------

    def _generer_order_by(self) -> str | None:
        trie_par = self.ast.get("trie_par")
        if trie_par is None:
            return None
        sens = "DESC" if trie_par["sens"] == "DECROISSANT" else "ASC"
        # L'alias est déjà le nom de colonne du résultat SQL (AS alias dans le SELECT).
        return f"{trie_par['alias']} {sens}"

    # -- LIMIT (clause TOP) -----------------------------------------------------

    def _generer_limit(self) -> str | None:
        top = self.ast.get("top")
        if top is None:
            return None
        return str(top["valeur"])


def generate_sql(ast: dict[str, Any], sem: SemanticModel) -> str:
    """Point d'entrée pratique : AST validé + SemanticModel -> requête SQL."""
    return CodeGenerator(ast, sem).generer()
