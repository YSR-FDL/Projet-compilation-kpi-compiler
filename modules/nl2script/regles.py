"""Mode secours de nl2script, sans LLM — modules/nl2script/regles.py

Traduction par RÈGLES / MOTS-CLÉS, utilisée quand Ollama est indisponible
(voir __init__.py). En cas de doute, on refuse : un KPI faux est pire que
pas de KPI.

Principe : on cherche dans la question des indices qui pointent vers
  - une FONCTION d'agrégation (masse salariale/total -> TOTAL, moyenne ->
    MOYENNE, nombre/combien -> NOMBRE, minimum -> MINIMUM, maximum -> MAXIMUM)
  - une COLONNE numérique à agréger (via SemanticModel : role=MEASURE)
  - une COLONNE de regroupement (via SemanticModel : role=DIMENSION,
    introduite par "par X")
en s'appuyant sur les synonymes/significations que semantic.py a déjà
associés à chaque colonne (ColumnSemantics.meaning, .synonyms), pas sur des
noms de colonnes SQL bruts que l'utilisateur ne connaît pas.
"""
from __future__ import annotations

import re
import unicodedata

from contracts.answer import QuestionNotUnderstoodError
from contracts.semantic import ColumnRole, ColumnSemantics, SemanticModel, TableSemantics


class UnrecognizedQuestionError(QuestionNotUnderstoodError):
    """La question ne correspond à aucun motif DSL reconnu par cette version."""


# Mots déclencheurs -> fonction d'agrégation DSL.
_MOTS_FONCTION = {
    "TOTAL": ["masse", "total", "somme", "cumul"],
    "MOYENNE": ["moyenne", "moyen", "moyens"],
    "NOMBRE": ["combien", "nombre", "nb"],
    "MINIMUM": ["minimum", "min", "plus petit", "plus faible"],
    "MAXIMUM": ["maximum", "max", "plus grand", "plus élevé", "plus haut"],
}

# Mots déclencheurs du regroupement (REGROUPE_PAR) : "par X", "chaque X".
_MOTS_REGROUPEMENT = ("par", "chaque")


def _sans_accents(texte: str) -> str:
    """Retire les accents pour matcher "departement" et "département" pareil."""
    nfkd = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _normaliser(texte: str) -> str:
    texte = _sans_accents(texte.lower())
    texte = re.sub(r"[^\w\s]", " ", texte)  # retire ponctuation (? , . etc.)
    return re.sub(r"\s+", " ", texte).strip()


def _detecter_fonction(question_normalisee: str) -> str | None:
    """Cherche le premier mot-déclencheur de fonction trouvé dans la question."""
    for fonction, mots in _MOTS_FONCTION.items():
        for mot in mots:
            # Début de mot : "max" ne doit pas être trouvé dans "climax".
            if re.search(rf"\b{re.escape(_normaliser(mot))}", question_normalisee):
                return fonction
    return None


def _toutes_colonnes(sem: SemanticModel):
    """Itère (table_sem, colonne_sem) pour toutes les colonnes connues."""
    for table in sem.tables:
        for colonne in table.columns:
            yield table, colonne


def _mots_cles_colonne(colonne: ColumnSemantics) -> list[str]:
    """Le "meaning" et les synonymes, normalisés, servent d'indices de recherche."""
    mots = [colonne.meaning, colonne.column, *colonne.synonyms]
    return [_normaliser(m) for m in mots if m]


def _trouver_colonne_mesure(question_normalisee: str, sem: SemanticModel):
    """Cherche une colonne MEASURE (numérique) dont le sens apparaît dans la question."""
    meilleure = None
    meilleure_longueur = 0
    for table, colonne in _toutes_colonnes(sem):
        if colonne.role != ColumnRole.MEASURE:
            continue
        for mot_cle in _mots_cles_colonne(colonne):
            if mot_cle and mot_cle in question_normalisee and len(mot_cle) > meilleure_longueur:
                meilleure = (table, colonne)
                meilleure_longueur = len(mot_cle)
    return meilleure


def _couper_au_regroupement(question_normalisee: str) -> tuple[str, str | None]:
    """"nombre d employes par metier" -> ("nombre d employes", "metier")."""
    # On découpe sur la LISTE DE MOTS : "departement" contient lui-même "par".
    mots = question_normalisee.split()
    positions = [i for i, mot in enumerate(mots) if mot in _MOTS_REGROUPEMENT]
    if not positions:
        return question_normalisee, None
    return " ".join(mots[:positions[-1]]), " ".join(mots[positions[-1] + 1:])


def _trouver_colonne_dimension(portion_apres_par: str, sem: SemanticModel):
    """Cherche la colonne DIMENSION (axe de regroupement) citée après "par"."""
    meilleure = None
    meilleure_longueur = 0
    for table, colonne in _toutes_colonnes(sem):
        if colonne.role != ColumnRole.DIMENSION:
            continue
        for mot_cle in _mots_cles_colonne(colonne):
            if mot_cle and mot_cle in portion_apres_par and len(mot_cle) > meilleure_longueur:
                meilleure = (table, colonne)
                meilleure_longueur = len(mot_cle)
    return meilleure


def _trouver_table_par_mot_cle(question_normalisee: str, sem: SemanticModel):
    """Renvoie la table citée dans la question, par son nom, son sens ou un synonyme."""
    mots = question_normalisee.split()
    for table in sem.tables:
        # "emp" est cherché au DÉBUT d'un mot : "employes".
        indices = [_normaliser(m) for m in (table.table, *table.synonyms)]
        if any(mot.startswith(i) for i in indices if i for mot in mots):
            return table
    return None


def _alias_depuis_meaning(meaning: str) -> str:
    """Construit un identifiant DSL valide à partir du "meaning" d'une colonne.

    Ex. "Masse salariale" -> "masse_salariale". On évite aussi de produire un
    alias qui serait un mot réservé du DSL (règle ajoutée dans le lexer) en
    ajoutant un suffixe si besoin.
    """
    base = _sans_accents(meaning.lower())
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")
    if not base:
        base = "resultat"

    mots_reserves = {
        "afficher", "distinct", "total", "moyenne", "nombre", "minimum", "maximum",
        "appele", "regroupe_par", "si", "si_resultat", "au_moins_un", "periode",
        "dernier", "entre", "et", "jour", "mois", "annee", "trie_par",
        "croissant", "decroissant", "top", "union",
    }
    if base in mots_reserves:
        base = f"{base}_resultat"
    return base


def nl_to_script(question: str, sem: SemanticModel) -> str:
    """Traduit une question en français en un script DSL (méthode par règles/mots-clés).

    Lève UnrecognizedQuestionError si aucun motif reconnu n'est trouvé, plutôt
    que de générer un script invalide qui échouerait plus tard au compilateur.
    """
    question_normalisee = _normaliser(question)
    if re.search(r"\d", question_normalisee):
        raise UnrecognizedQuestionError(
            "Les filtres, les dates et les classements demandent le LLM, qui est "
            "indisponible. Démarrez Ollama, puis réessayez.")

    fonction = _detecter_fonction(question_normalisee)
    if fonction is None:
        raise UnrecognizedQuestionError(
            "Je n'ai pas trouvé de calcul dans la question (total, moyenne, nombre...)."
        )

    mesure = _trouver_colonne_mesure(question_normalisee, sem)
    if mesure is None and fonction != "NOMBRE":
        raise UnrecognizedQuestionError(
            "Je ne sais pas sur quelle colonne faire ce calcul. Ajoutez un synonyme "
            "dans la vue Validation."
        )

    avant, apres = _couper_au_regroupement(question_normalisee)
    dimension = _trouver_colonne_dimension(apres, sem) if apres is not None else None
    if apres is not None and dimension is None:
        # Ignorer "par X" donnerait un total présenté comme une réponse juste.
        raise UnrecognizedQuestionError(
            f"Je ne sais pas à quelle colonne correspond « {apres} ». Ajoutez ce mot "
            "comme synonyme dans la vue Validation.")

    # -- Construction du script ------------------------------------------------

    if mesure is not None:
        table_mesure, colonne_mesure = mesure
        colonne_cible = colonne_mesure.column
        table_cible = table_mesure.table
        prefixe = {
            "TOTAL": "", "MOYENNE": "moyenne_", "NOMBRE": "nombre_",
            "MINIMUM": "minimum_", "MAXIMUM": "maximum_",
        }[fonction]
        base_alias = _alias_depuis_meaning(colonne_mesure.meaning)
        alias = f"{prefixe}{base_alias}" if prefixe and not base_alias.startswith(prefixe) else base_alias
    else:
        # NOMBRE sans mesure explicite : on compte la table citée AVANT "par".
        table_ref = _trouver_table_par_mot_cle(avant, sem)
        if table_ref is None:
            raise UnrecognizedQuestionError("Je ne sais pas quels éléments compter.")
        identifiant = next(
            (c for c in table_ref.columns if c.role == ColumnRole.IDENTIFIER),
            table_ref.columns[0] if table_ref.columns else None,
        )
        if identifiant is None:
            raise UnrecognizedQuestionError(f"La table {table_ref.table!r} n'a aucune colonne.")
        table_cible = table_ref.table
        colonne_cible = identifiant.column
        alias = "nombre_total"

    script = f"AFFICHER {fonction}({table_cible.upper()}[{colonne_cible.upper()}]) APPELÉ {alias}"

    if dimension is not None:
        table_dim, colonne_dim = dimension
        script += f" REGROUPE_PAR {table_dim.table.upper()}[{colonne_dim.column.upper()}]"

    return script
