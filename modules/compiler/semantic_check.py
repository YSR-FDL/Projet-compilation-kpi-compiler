"""Vérification sémantique du DSL — modules/compiler/semantic_check.py

Phase 3 du compilateur (après lexer et parser) : vérifie que l'AST produit
par parser.py est cohérent avec le schéma réel de la base de données
(SemanticModel / SchemaMetadata, définis dans contracts/).

Règles appliquées (docs/dsl_grammar.md, section 8) — version correspondant
au sous-ensemble du DSL couvert par parser.py (cœur : AFFICHER, REGROUPE_PAR,
SI, TRIE_PAR, TOP) :

  5. Existence des tables/colonnes référencées -> erreur bloquante si inconnue.
  3. Tables non reliées par une clé étrangère (directe) dans REGROUPE_PAR ou SI
     -> erreur bloquante.
  8. Comparaison colonne-à-colonne : types incompatibles -> erreur bloquante ;
     compatibles -> avertissement (non bloquant) sur les valeurs manquantes.
  9. Comparaison colonne-à-valeur : types incompatibles -> erreur bloquante.
 14. (préparé pour l'arithmétique future) toute colonne utilisée doit être
     numérique pour une agrégation SUM/AVG/MIN/MAX (NOMBRE accepte tout type).

Produit une liste de CompileMessage (contracts/compile.py), jamais d'exception :
la détection d'une erreur sémantique n'arrête pas l'analyse, elle est juste
collectée pour être rapportée à l'utilisateur.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from contracts.compile import CompileMessage, CompilePhase, Severity
from contracts.schema import NUMERIC_TYPES, Column, NormalizedType, SchemaMetadata, Table
from contracts.semantic import SemanticModel

# Fonctions d'agrégation qui exigent une colonne numérique (règle n°14).
FONCTIONS_NUMERIQUES = {"TOTAL", "MOYENNE", "MINIMUM", "MAXIMUM"}
# NOMBRE (COUNT) accepte n'importe quel type de colonne.


@dataclass
class SemanticCheckResult:
    """Résultat de la vérification : messages collectés + tables utilisées.

    `tables_utilisees` est renvoyé pour que codegen.py n'ait pas besoin de
    re-parcourir l'AST pour savoir quelles tables joindre.
    """
    messages: list[CompileMessage] = field(default_factory=list)
    tables_utilisees: set[str] = field(default_factory=set)

    @property
    def a_des_erreurs(self) -> bool:
        return any(m.severity == Severity.ERROR for m in self.messages)


class SemanticChecker:
    """Parcourt l'AST produit par le parser et vérifie sa cohérence avec le schéma."""

    def __init__(self, ast: dict[str, Any], sem: SemanticModel):
        self.ast = ast
        self.sem = sem
        self.mld: SchemaMetadata = sem.mld
        self.resultat = SemanticCheckResult()

    # -- Point d'entrée ---------------------------------------------------

    def verifier(self) -> SemanticCheckResult:
        self._verifier_affiche(self.ast["affiche"])
        if self.ast.get("regroupe_par") is not None:
            self._verifier_regroupe_par(self.ast["regroupe_par"])
        if self.ast.get("si") is not None:
            self._verifier_expr_logique(self.ast["si"]["condition"])
        return self.resultat

    # -- Helpers de collecte d'erreurs -------------------------------------

    def _erreur(self, message: str) -> None:
        self.resultat.messages.append(
            CompileMessage(phase=CompilePhase.SEMANTIC, severity=Severity.ERROR, message=message)
        )

    def _avertissement(self, message: str) -> None:
        self.resultat.messages.append(
            CompileMessage(phase=CompilePhase.SEMANTIC, severity=Severity.WARNING, message=message)
        )

    # -- Résolution table/colonne dans le schéma réel ------------------------

    def _table(self, nom: str) -> Table | None:
        table = self.mld.get_table(nom)
        if table is None:
            self._erreur(f"La table {nom!r} n'existe pas dans la base de données.")
        else:
            self.resultat.tables_utilisees.add(table.name)
        return table

    def _colonne(self, table: Table, nom_colonne: str) -> Column | None:
        col = table.get_column(nom_colonne)
        if col is None:
            self._erreur(f"La colonne {nom_colonne!r} n'existe pas dans la table {table.name!r}.")
        return col

    def _verifier_colonne_ref(self, colonne_ref: dict[str, Any]) -> list[Column]:
        """Vérifie une référence TABLE[col1, col2, ...] ; renvoie les Column trouvées."""
        table = self._table(colonne_ref["table"])
        if table is None:
            return []
        colonnes: list[Column] = []
        for nom_colonne in colonne_ref["colonnes"]:
            col = self._colonne(table, nom_colonne)
            if col is not None:
                colonnes.append(col)
        return colonnes

    # -- AFFICHER -----------------------------------------------------------

    def _verifier_affiche(self, affiche: dict[str, Any]) -> None:
        for item in affiche["agregations"]:
            self._verifier_agregation(item["agregation"])

    def _verifier_agregation(self, agregation: dict[str, Any]) -> None:
        fonction = agregation["fonction"]
        colonnes = self._verifier_colonne_ref(agregation["colonne"])

        if fonction in FONCTIONS_NUMERIQUES:
            for col in colonnes:
                if not col.is_numeric:
                    self._erreur(
                        f"{fonction}({agregation['colonne']['table']}[{col.name}]) est impossible : "
                        f"la colonne {col.name!r} n'est pas numérique (type {col.normalized_type.value})."
                    )

    # -- REGROUPE_PAR ---------------------------------------------------------

    def _verifier_regroupe_par(self, regroupe_par: dict[str, Any]) -> None:
        tables_du_regroupement: list[str] = []
        for colonne_ref in regroupe_par["colonnes"]:
            self._verifier_colonne_ref(colonne_ref)
            tables_du_regroupement.append(colonne_ref["table"])

        self._verifier_tables_reliees(tables_du_regroupement, contexte="REGROUPE_PAR")

    # -- SI (expr_logique / condition) -----------------------------------------

    def _verifier_expr_logique(self, noeud: dict[str, Any]) -> None:
        type_noeud = noeud.get("type")
        if type_noeud == "logique":
            self._verifier_expr_logique(noeud["gauche"])
            self._verifier_expr_logique(noeud["droite"])
        elif type_noeud == "negation":
            self._verifier_expr_logique(noeud["expression"])
        elif type_noeud == "condition":
            self._verifier_condition(noeud)
        else:
            self._erreur(f"Nœud logique inattendu dans l'AST : {type_noeud!r}")

    def _verifier_condition(self, condition: dict[str, Any]) -> None:
        gauche = condition["gauche"]
        droite = condition["droite"]

        col_gauche = self._resoudre_operande(gauche)
        col_droite = self._resoudre_operande(droite)

        # Cas 1 : colonne vs colonne (règle n°8 de la grammaire)
        if col_gauche is not None and col_droite is not None:
            self._verifier_comparaison_colonnes(gauche, col_gauche, droite, col_droite)
        # Cas 2 : colonne vs valeur littérale (règle n°9)
        elif col_gauche is not None and col_droite is None:
            self._verifier_comparaison_colonne_valeur(gauche, col_gauche, droite)
        elif col_droite is not None and col_gauche is None:
            self._verifier_comparaison_colonne_valeur(droite, col_droite, gauche)
        # Cas 3 : valeur vs valeur -> toujours valide syntaxiquement, rien à vérifier ici.

    def _resoudre_operande(self, operande: Any) -> Column | None:
        """Si l'opérande est une colonne_ref (dict), renvoie sa Column réelle (une seule
        colonne attendue dans une condition — docs/dsl_grammar.md ne permet qu'une
        colonne par côté d'une condition)."""
        if not isinstance(operande, dict) or operande.get("type") != "colonne_ref":
            return None
        table = self.mld.get_table(operande["table"])
        if table is None:
            self._erreur(f"La table {operande['table']!r} n'existe pas dans la base de données.")
            return None
        if len(operande["colonnes"]) != 1:
            self._erreur(
                f"Une condition ne peut comparer qu'une seule colonne à la fois "
                f"({operande['table']}[{', '.join(operande['colonnes'])}] en contient plusieurs)."
            )
            return None
        col = self._colonne(table, operande["colonnes"][0])
        return col

    def _verifier_comparaison_colonnes(
        self, ref_gauche: dict, col_gauche: Column, ref_droite: dict, col_droite: Column,
    ) -> None:
        if not self._types_compatibles(col_gauche.normalized_type, col_droite.normalized_type):
            self._erreur(
                f"Comparaison impossible : {ref_gauche['table']}[{col_gauche.name}] est "
                f"{col_gauche.normalized_type.value}, {ref_droite['table']}[{col_droite.name}] "
                f"est {col_droite.normalized_type.value}."
            )
            return
        # Types compatibles : avertissement non bloquant sur les valeurs manquantes
        # (règle sémantique : on ne connaît les données réelles qu'à l'exécution).
        self._avertissement(
            f"Les lignes avec des valeurs manquantes dans {ref_gauche['table']}[{col_gauche.name}] "
            f"ou {ref_droite['table']}[{col_droite.name}] seront exclues de la comparaison."
        )
        # Vérification des tables reliées par FK (cohérent avec REGROUPE_PAR).
        self._verifier_tables_reliees([ref_gauche["table"], ref_droite["table"]], contexte="SI")

    def _verifier_comparaison_colonne_valeur(self, ref: dict, col: Column, valeur: Any) -> None:
        if isinstance(valeur, str):
            type_valeur = NormalizedType.STRING
        elif isinstance(valeur, (int, float)):
            type_valeur = NormalizedType.DECIMAL if isinstance(valeur, float) else NormalizedType.INTEGER
        else:
            return  # valeur déjà signalée ailleurs si anormale

        if not self._types_compatibles(col.normalized_type, type_valeur):
            self._erreur(
                f"Comparaison impossible : {ref['table']}[{col.name}] est "
                f"{col.normalized_type.value}, la valeur {valeur!r} est {type_valeur.value.lower()}."
            )

    @staticmethod
    def _types_compatibles(t1: NormalizedType, t2: NormalizedType) -> bool:
        if t1 == t2:
            return True
        if t1 in NUMERIC_TYPES and t2 in NUMERIC_TYPES:
            return True
        return False

    # -- Jointures : tables reliées par clé étrangère --------------------------

    def _verifier_tables_reliees(self, noms_tables: list[str], contexte: str) -> None:
        """Règle n°3/n°4 simplifiée : toutes les tables citées doivent être reliées
        entre elles par une clé étrangère DIRECTE (une seule arête suffit par paire
        dans cette version ; le graphe complet à n tables n'est pas traité ici)."""
        tables_distinctes = sorted(set(noms_tables))
        if len(tables_distinctes) <= 1:
            return  # une seule table : rien à joindre

        for i in range(len(tables_distinctes)):
            for j in range(i + 1, len(tables_distinctes)):
                a, b = tables_distinctes[i], tables_distinctes[j]
                if not self._relation_existe(a, b):
                    self._erreur(
                        f"Impossible de relier {a} et {b} dans {contexte} : "
                        f"aucune clé étrangère ne les relie directement."
                    )

    def _relation_existe(self, nom_a: str, nom_b: str) -> bool:
        table_a = self.mld.get_table(nom_a)
        table_b = self.mld.get_table(nom_b)
        if table_a is None or table_b is None:
            return True  # déjà signalé comme table inconnue ailleurs, on évite un doublon d'erreur
        for fk in table_a.foreign_keys:
            if fk.references_table.upper() == table_b.name.upper():
                return True
        for fk in table_b.foreign_keys:
            if fk.references_table.upper() == table_a.name.upper():
                return True
        return False


def check_semantics(ast: dict[str, Any], sem: SemanticModel) -> SemanticCheckResult:
    """Point d'entrée pratique : AST + SemanticModel -> messages sémantiques."""
    return SemanticChecker(ast, sem).verifier()
