"""Vérification sémantique du DSL — modules/compiler/semantic_check.py

Phase 3 du compilateur (après lexer et parser) : vérifie que l'AST produit
par parser.py est cohérent avec le schéma réel de la base de données
(SemanticModel / SchemaMetadata, définis dans contracts/).

Règles appliquées : docs/dsl_grammar.md, section 8 (numéros cités dans le code).

Produit une liste de CompileMessage (contracts/compile.py), jamais d'exception :
la détection d'une erreur sémantique n'arrête pas l'analyse, elle est juste
collectée pour être rapportée à l'utilisateur.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterator

from contracts.compile import CompileMessage, CompilePhase, Severity
from contracts.schema import NUMERIC_TYPES, Column, NormalizedType, SchemaMetadata, Table
from contracts.semantic import ColumnRole, SemanticModel

from modules.compiler.jointures import JointureError, arbre_de_jointure

# Fonctions d'agrégation qui exigent une colonne numérique.
FONCTIONS_NUMERIQUES = {"TOTAL", "MOYENNE", "MINIMUM", "MAXIMUM"}
# NOMBRE (COUNT) accepte n'importe quel type de colonne.

PROFONDEUR_MAX = 3  # règle n°17


# ---------------------------------------------------------------------------
# Helpers partagés avec codegen.py
# ---------------------------------------------------------------------------

def colonnes_referencees(noeud: Any) -> Iterator[dict[str, Any]]:
    """Toutes les colonne_ref d'un nœud, SANS descendre dans les sous-requêtes."""
    if isinstance(noeud, list):
        for element in noeud:
            yield from colonnes_referencees(element)
    elif isinstance(noeud, dict):
        if noeud.get("type") == "colonne_ref":
            yield noeud
        elif noeud.get("type") != "sous_requete":
            for valeur in noeud.values():
                yield from colonnes_referencees(valeur)


def tables_de(requete: dict[str, Any], mld: SchemaMetadata) -> list[str]:
    """Noms exacts (ceux du schéma) des tables d'une requête, triés."""
    noms = set()
    # .values() : la requête elle-même peut être une sous-requête, qu'il faut ouvrir.
    for ref in colonnes_referencees(list(requete.values())):
        table = mld.get_table(ref["table"])
        if table is not None:
            noms.add(table.name)
    return sorted(noms)


def colonnes_de_regroupement(requete: dict[str, Any]) -> list[tuple[str, str]]:
    """(table, colonne) en MAJUSCULES pour chaque colonne de REGROUPE_PAR."""
    regroupe = requete.get("regroupe_par")
    if regroupe is None:
        return []
    return [(ref["table"].upper(), c.upper())
            for ref in regroupe["colonnes"] for c in ref["colonnes"]]


def groupes_communs(interne: dict[str, Any], externe: dict[str, Any]) -> bool:
    """Règle n°11 : chaque groupe interne correspond à un groupe externe."""
    groupes = colonnes_de_regroupement(interne)
    return bool(groupes) and set(groupes) <= set(colonnes_de_regroupement(externe))


@dataclass
class SemanticCheckResult:
    """Résultat de la vérification : messages collectés + tables utilisées."""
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
        if self.ast["type"] == "union":
            self._verifier_union(self.ast["scripts"])
        else:
            self._verifier_requete(self.ast, profondeur=0)
        return self.resultat

    # -- Helpers de collecte d'erreurs -------------------------------------

    def _message(self, severite: Severity, message: str) -> None:
        nouveau = CompileMessage(phase=CompilePhase.SEMANTIC, severity=severite, message=message)
        if nouveau not in self.resultat.messages:
            self.resultat.messages.append(nouveau)

    def _erreur(self, message: str) -> None:
        self._message(Severity.ERROR, message)

    def _avertissement(self, message: str) -> None:
        self._message(Severity.WARNING, message)

    # -- UNION (règle n°13) -------------------------------------------------

    def _verifier_union(self, scripts: list[dict[str, Any]]) -> None:
        colonnes = [self._verifier_requete(s, profondeur=0) for s in scripts]
        premiere = colonnes[0]
        for numero, autre in enumerate(colonnes[1:], start=2):
            if len(autre) != len(premiere):
                self._erreur(
                    f"UNION : le script 1 produit {len(premiere)} colonne(s), le script "
                    f"{numero} en produit {len(autre)} (les colonnes de REGROUPE_PAR comptent)."
                )
                continue
            for position, ((nom1, type1), (nom2, type2)) in enumerate(zip(premiere, autre), start=1):
                if type1 and type2 and not self._types_compatibles(type1, type2):
                    self._erreur(
                        f"UNION : la colonne {position} n'a pas des types compatibles "
                        f"({nom1} est {type1.value}, {nom2} est {type2.value})."
                    )

    # -- Une requête (script ou sous-requête) --------------------------------

    def _verifier_requete(
        self, requete: dict[str, Any], profondeur: int,
    ) -> list[tuple[str, NormalizedType | None]]:
        """Vérifie une requête et renvoie ses colonnes de résultat (nom, type)."""
        resultats: list[tuple[str, NormalizedType | None]] = []

        if "regroupe_par" in requete:
            for ref in requete["regroupe_par"]["colonnes"]:
                for col in self._verifier_colonne_ref(ref):
                    resultats.append((col.name.lower(), col.normalized_type))

        # alias -> {colonne d'origine (ou None) : type du résultat}
        alias: dict[str, dict[str | None, NormalizedType]] = {}
        for item in requete["affiche"]["agregations"]:
            nom = item["alias"]
            expression = item["agregation"]
            multiples = self._colonnes_multiples(expression)
            if multiples:
                for col in self._verifier_agregation(expression, multiple=True):
                    resultats.append((f"{nom}_{col.name}".lower(), NormalizedType.DECIMAL))
                alias[nom.upper()] = {c.upper(): NormalizedType.DECIMAL for c in multiples}
            else:
                type_resultat = self._verifier_expression_agregee(expression, requete, profondeur)
                resultats.append((nom.lower(), type_resultat))
                alias[nom.upper()] = {None: type_resultat}

        noms = [nom for nom, _ in resultats]
        for nom in sorted({n for n in noms if noms.count(n) > 1}):
            self._erreur(f"Deux colonnes de résultat portent le même nom : {nom!r}.")

        if "si" in requete:
            self._verifier_expr_logique(requete["si"]["condition"], self._verifier_condition)
        if "si_resultat" in requete:
            self._verifier_expr_logique(
                requete["si_resultat"]["condition"],
                lambda c: self._verifier_condition_resultat(c, requete, alias, profondeur),
            )
        if "periode" in requete:
            self._verifier_periode(requete["periode"])
        if "trie_par" in requete:
            self._verifier_trie_par(requete["trie_par"], noms)
        if "top" in requete and requete["top"]["valeur"] < 1:
            self._erreur("TOP attend un entier supérieur ou égal à 1.")

        self._verifier_jointures(requete)
        return resultats

    def _verifier_jointures(self, requete: dict[str, Any]) -> None:
        """Règles n°3 et n°4, sur toutes les tables de la requête."""
        tables = tables_de(requete, self.mld)
        if not tables:
            if not self.resultat.a_des_erreurs:
                self._erreur("La requête ne référence aucune table.")
            return
        try:
            arbre_de_jointure(self.mld, tables)
        except JointureError as exc:
            self._erreur(str(exc))

    # -- Résolution table/colonne dans le schéma réel ------------------------

    def _table(self, nom: str) -> Table | None:
        table = self.mld.get_table(nom)
        if table is None:
            self._erreur(f"La table {nom!r} n'existe pas dans la base de données.")
        else:
            self.resultat.tables_utilisees.add(table.name)
        return table

    def _verifier_colonne_ref(self, colonne_ref: dict[str, Any]) -> list[Column]:
        """Vérifie une référence TABLE[col1, col2, ...] ; renvoie les Column trouvées."""
        table = self._table(colonne_ref["table"])
        if table is None:
            return []
        colonnes: list[Column] = []
        for nom_colonne in colonne_ref["colonnes"]:
            col = table.get_column(nom_colonne)
            if col is None:
                self._erreur(f"La colonne {nom_colonne!r} n'existe pas dans la table {table.name!r}.")
            else:
                colonnes.append(col)
        return colonnes

    def _colonne_unique(self, colonne_ref: dict[str, Any], contexte: str) -> Column | None:
        if len(colonne_ref["colonnes"]) != 1:
            self._erreur(
                f"{contexte} n'accepte qu'une seule colonne à la fois "
                f"({colonne_ref['table']}[{', '.join(colonne_ref['colonnes'])}])."
            )
            return None
        colonnes = self._verifier_colonne_ref(colonne_ref)
        return colonnes[0] if colonnes else None

    # -- Expressions arithmétiques (règles n°14 et n°15) ---------------------

    def _verifier_arithmetique(self, noeud: Any) -> NormalizedType | None:
        """Renvoie le type de l'expression (None si une erreur a déjà été signalée)."""
        if isinstance(noeud, str):
            return NormalizedType.STRING
        if isinstance(noeud, int):
            return NormalizedType.INTEGER
        if isinstance(noeud, float):
            return NormalizedType.DECIMAL
        if noeud["type"] == "colonne_ref":
            col = self._colonne_unique(noeud, "Une expression")
            return col.normalized_type if col else None

        types = [self._verifier_arithmetique(noeud["gauche"]),
                 self._verifier_arithmetique(noeud["droite"])]
        for cote, type_cote in zip((noeud["gauche"], noeud["droite"]), types):
            if type_cote is not None and type_cote not in NUMERIC_TYPES:
                nom = (f"{cote['table']}[{cote['colonnes'][0]}]"
                       if isinstance(cote, dict) else repr(cote))
                self._erreur(
                    f"Calcul impossible : {nom} n'est pas numérique (type {type_cote.value})."
                )
        self._verifier_division_par_zero(noeud)
        if NormalizedType.FLOAT in types:
            return NormalizedType.FLOAT
        if NormalizedType.DECIMAL in types:
            return NormalizedType.DECIMAL
        return NormalizedType.INTEGER

    def _verifier_division_par_zero(self, noeud: dict[str, Any]) -> None:
        if noeud["operateur"] in ("/", "%") and noeud["droite"] == 0:
            self._erreur("Division par zéro dans une expression arithmétique.")

    # -- AFFICHER -----------------------------------------------------------

    @staticmethod
    def _colonnes_multiples(expression: dict[str, Any]) -> list[str]:
        """Colonnes d'une agrégation multi-colonnes (règle n°7), sinon liste vide."""
        if expression["type"] == "agregation":
            argument = expression["expression"]
            if isinstance(argument, dict) and argument["type"] == "colonne_ref" \
                    and len(argument["colonnes"]) > 1:
                return argument["colonnes"]
        return []

    def _verifier_agregation(self, agregation: dict[str, Any], multiple: bool = False) -> list[Column]:
        """Vérifie FONCTION(argument) ; renvoie les Column d'un argument colonne simple."""
        fonction = agregation["fonction"]
        argument = agregation["expression"]
        if isinstance(argument, dict) and argument["type"] == "colonne_ref" \
                and (multiple or len(argument["colonnes"]) == 1):
            colonnes = self._verifier_colonne_ref(argument)
            if fonction in FONCTIONS_NUMERIQUES:
                for col in colonnes:
                    if not col.is_numeric:
                        self._erreur(
                            f"{fonction}({argument['table']}[{col.name}]) est impossible : la "
                            f"colonne {col.name!r} n'est pas numérique (type {col.normalized_type.value})."
                        )
            if fonction in ("TOTAL", "MOYENNE"):
                self._avertir_si_pas_mesure(fonction, argument["table"], colonnes)
            return colonnes

        type_argument = self._verifier_arithmetique(argument)
        if fonction in FONCTIONS_NUMERIQUES and type_argument and type_argument not in NUMERIC_TYPES:
            self._erreur(f"{fonction} exige une expression numérique.")
        return []

    def _avertir_si_pas_mesure(self, fonction: str, table: str, colonnes: list[Column]) -> None:
        """Additionner des numéros est possible en SQL, mais n'a pas de sens métier."""
        table_sem = self.sem.get_table(table)
        for col in colonnes:
            col_sem = table_sem.get_column(col.name) if table_sem else None
            if col.is_numeric and col_sem and col_sem.role in (ColumnRole.IDENTIFIER,
                                                               ColumnRole.DIMENSION):
                self._avertissement(
                    f"{fonction}({table}[{col.name}]) : cette colonne est un code ou un "
                    f"identifiant, pas une mesure. Le résultat n'a sans doute pas de sens."
                )

    def _verifier_expression_agregee(
        self, noeud: Any, requete: dict[str, Any], profondeur: int,
    ) -> NormalizedType:
        """agregation [ op (agregation | sous_requete | nombre) ]"""
        if isinstance(noeud, (int, float)):
            return NormalizedType.DECIMAL
        if noeud["type"] == "agregation":
            self._verifier_agregation(noeud)
            return NormalizedType.INTEGER if noeud["fonction"] == "NOMBRE" else NormalizedType.DECIMAL
        if noeud["type"] == "sous_requete":
            type_resultat, multi_lignes = self._verifier_sous_requete(noeud, profondeur + 1)
            if multi_lignes and not groupes_communs(noeud, requete):
                self._erreur(
                    "Dans un calcul, une sous-requête avec REGROUPE_PAR doit partager son "
                    "regroupement avec la requête principale."
                )
            return type_resultat or NormalizedType.DECIMAL

        for cote in (noeud["gauche"], noeud["droite"]):
            if isinstance(cote, dict) and self._colonnes_multiples(cote):
                self._erreur("Un calcul ne peut pas porter sur une agrégation multi-colonnes.")
                continue
            type_cote = self._verifier_expression_agregee(cote, requete, profondeur)
            if type_cote not in NUMERIC_TYPES:
                self._erreur("Un calcul entre résultats exige des valeurs numériques.")
        self._verifier_division_par_zero(noeud)
        return NormalizedType.DECIMAL

    # -- Sous-requêtes (règles n°11 et n°17) ----------------------------------

    def _verifier_sous_requete(
        self, requete: dict[str, Any], profondeur: int,
    ) -> tuple[NormalizedType | None, bool]:
        """Renvoie (type de la valeur, la sous-requête est-elle multi-lignes ?)."""
        multi_lignes = "regroupe_par" in requete
        if profondeur > PROFONDEUR_MAX:
            self._erreur(f"Trop de sous-requêtes imbriquées (maximum {PROFONDEUR_MAX} niveaux).")
            return None, multi_lignes
        colonnes = self._verifier_requete(requete, profondeur)
        agregations = requete["affiche"]["agregations"]
        if len(agregations) != 1 or self._colonnes_multiples(agregations[0]["agregation"]):
            self._erreur("Une sous-requête comparée à une valeur doit produire un seul résultat.")
        return (colonnes[-1][1] if colonnes else None), multi_lignes

    # -- SI / SI_RESULTAT : parcours de l'expression logique --------------------

    def _verifier_expr_logique(self, noeud: dict[str, Any], verifier_condition) -> None:
        if noeud["type"] == "logique":
            self._verifier_expr_logique(noeud["gauche"], verifier_condition)
            self._verifier_expr_logique(noeud["droite"], verifier_condition)
        elif noeud["type"] == "negation":
            self._verifier_expr_logique(noeud["expression"], verifier_condition)
        else:
            verifier_condition(noeud)

    # -- SI ------------------------------------------------------------------

    def _verifier_condition(self, condition: dict[str, Any]) -> None:
        gauche, droite = condition["gauche"], condition["droite"]
        type_gauche = self._verifier_arithmetique(gauche)
        type_droite = self._verifier_arithmetique(droite)
        self._comparer(gauche, type_gauche, droite, type_droite)

    def _comparer(self, gauche, type_gauche, droite, type_droite) -> None:
        """Règles n°8 et n°9."""
        if type_gauche is None or type_droite is None:
            return
        if not self._types_compatibles(type_gauche, type_droite):
            self._erreur(
                f"Comparaison impossible : {self._decrire(gauche)} est {type_gauche.value}, "
                f"{self._decrire(droite)} est {type_droite.value}."
            )
            return
        refs = list(colonnes_referencees([gauche])), list(colonnes_referencees([droite]))
        if all(refs):
            self._avertissement(
                f"Les lignes avec des valeurs manquantes dans {self._decrire(gauche)} ou "
                f"{self._decrire(droite)} seront exclues de la comparaison."
            )

    @staticmethod
    def _decrire(operande: Any) -> str:
        if not isinstance(operande, dict):
            return f"la valeur {operande!r}"
        if operande["type"] == "colonne_ref":
            return f"{operande['table']}[{', '.join(operande['colonnes'])}]"
        if operande["type"] == "resultat_ref":
            return operande["alias"]
        if operande["type"] == "sous_requete":
            return "la sous-requête"
        return "le calcul"

    # -- SI_RESULTAT (règle n°10) ----------------------------------------------

    def _verifier_condition_resultat(self, condition, requete, alias, profondeur) -> None:
        au_moins_un = condition.get("au_moins_un", False)
        types = []
        for cote in ("gauche", "droite"):
            operande = condition[cote]
            genre = operande["type"] if isinstance(operande, dict) else None
            if genre == "resultat_ref":
                types.append(self._verifier_resultat_ref(operande, alias))
            elif genre == "sous_requete":
                type_sr, multi_lignes = self._verifier_sous_requete(operande, profondeur + 1)
                types.append(type_sr)
                quantifiee = cote == "droite" and au_moins_un
                if multi_lignes and not quantifiee and not groupes_communs(operande, requete):
                    self._erreur(
                        "Cette sous-requête renvoie plusieurs lignes sans groupe commun avec la "
                        "requête principale : placez-la à droite, précédée de AU_MOINS_UN."
                    )
            else:
                # Après agrégation, seules les colonnes regroupées existent encore.
                groupes = set(colonnes_de_regroupement(requete))
                for ref in colonnes_referencees([operande]):
                    for c in ref["colonnes"]:
                        if (ref["table"].upper(), c.upper()) not in groupes:
                            self._erreur(
                                f"SI_RESULTAT ne peut pas utiliser {ref['table']}[{c}] : utilisez "
                                "un alias défini dans AFFICHER ou une colonne de REGROUPE_PAR."
                            )
                types.append(self._verifier_arithmetique(operande))

        droite = condition["droite"]
        if au_moins_un and not (isinstance(droite, dict) and droite["type"] == "sous_requete"
                                and "regroupe_par" in droite):
            self._erreur("AU_MOINS_UN doit être suivi d'une sous-requête avec REGROUPE_PAR.")
        self._comparer(condition["gauche"], types[0], droite, types[1])

    def _verifier_resultat_ref(self, ref, alias) -> NormalizedType | None:
        nom, colonne = ref["alias"], ref["colonne"]
        cles = alias.get(nom.upper())
        if cles is None:
            self._erreur(f"{nom!r} n'est pas un alias défini dans AFFICHER.")
            return None
        if colonne is None and None not in cles:
            self._erreur(
                f"{nom!r} regroupe plusieurs colonnes : précisez laquelle, ex. "
                f"{nom}[{next(iter(cles))}]."
            )
            return None
        cle = colonne.upper() if colonne else None
        if cle not in cles:
            self._erreur(f"{nom}[{colonne}] n'existe pas parmi les résultats de {nom!r}.")
            return None
        return cles[cle]

    # -- PERIODE (règle n°16) ---------------------------------------------------

    def _verifier_periode(self, periode: dict[str, Any]) -> None:
        col = self._colonne_unique(periode["colonne"], "PERIODE")
        if col is not None and col.normalized_type not in (NormalizedType.DATE, NormalizedType.DATETIME):
            self._erreur(
                f"PERIODE exige une colonne DATE ou DATETIME : {col.name!r} est de type "
                f"{col.normalized_type.value}."
            )
        if periode["operateur"] != "ENTRE":
            return
        bornes = []
        for valeur in (periode["debut"], periode["fin"]):
            try:
                if not isinstance(valeur, str) or len(valeur) != 10:
                    raise ValueError
                bornes.append(date.fromisoformat(valeur))
            except ValueError:
                self._erreur(f"Date invalide dans PERIODE : {valeur!r} (format attendu \"AAAA-MM-JJ\").")
        if len(bornes) == 2 and bornes[0] > bornes[1]:
            self._erreur("PERIODE ENTRE : la date de début est après la date de fin.")

    # -- TRIE_PAR -----------------------------------------------------------------

    def _verifier_trie_par(self, trie_par: dict[str, Any], noms: list[str]) -> None:
        nom = trie_par["alias"]
        if "colonne" in trie_par:
            nom = f"{nom}_{trie_par['colonne']}"
        if nom.lower() not in noms:
            self._erreur(
                f"TRIE_PAR {nom!r} ne correspond à aucune colonne de résultat "
                f"({', '.join(noms)})."
            )

    @staticmethod
    def _types_compatibles(t1: NormalizedType, t2: NormalizedType) -> bool:
        if t1 == t2:
            return True
        if t1 in NUMERIC_TYPES and t2 in NUMERIC_TYPES:
            return True
        return False


def check_semantics(ast: dict[str, Any], sem: SemanticModel) -> SemanticCheckResult:
    """Point d'entrée pratique : AST + SemanticModel -> messages sémantiques."""
    return SemanticChecker(ast, sem).verifier()
