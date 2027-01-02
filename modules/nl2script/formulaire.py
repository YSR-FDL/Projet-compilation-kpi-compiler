"""Interprétation de la question par le LLM.

Le LLM n'écrit PAS le script : il remplit un formulaire JSON dont les choix
sont limités aux colonnes qui existent. C'est notre code qui écrit le DSL.
Un petit modèle local ne peut donc ni inventer une colonne, ni se tromper
de syntaxe ; il peut seulement mal choisir.
"""
import json
import logging
import re
import unicodedata
from calendar import monthrange
from datetime import date, timedelta

from contracts.answer import QuestionNotUnderstoodError
from contracts.schema import NormalizedType
from contracts.semantic import ColumnRole, SemanticModel
from modules.ollama import LLMError, chat_json

log = logging.getLogger(__name__)

FUNCTIONS = ["TOTAL", "MOYENNE", "NOMBRE", "MINIMUM", "MAXIMUM"]
COMPARATORS = ["==", "!=", "<", "<=", ">", ">="]
SORTS = ["AUCUN", "CROISSANT", "DECROISSANT"]
DATE_TYPES = {NormalizedType.DATE, NormalizedType.DATETIME}
PREFIX = {"TOTAL": "total_", "MOYENNE": "moyenne_", "NOMBRE": "nombre_",
          "MINIMUM": "minimum_", "MAXIMUM": "maximum_"}


# -- 1. Demander au LLM -------------------------------------------------------

def _columns(sem: SemanticModel) -> dict:
    """"emp.sal" → la colonne du MLD."""
    return {f"{t.name}.{c.name}": c for t in sem.mld.tables for c in t.columns}


def _groupable(sem: SemanticModel) -> list[str]:
    """Colonnes proposées pour regrouper : pas de numéro s'il existe un nom lisible.

    dept.deptno et emp.deptno (qui pointe vers dept) sont retirés, car dept a dname.
    """
    def has_label(table_name: str) -> bool:
        table, table_sem = sem.mld.get_table(table_name), sem.get_table(table_name)
        return bool(table and table_sem) and any(
            table.get_column(c.column) is not None
            and table.get_column(c.column).normalized_type == NormalizedType.STRING
            and c.role == ColumnRole.DIMENSION for c in table_sem.columns)

    names = []
    for table in sem.mld.tables:
        targets = {c: fk.references_table for fk in table.foreign_keys for c in fk.columns}
        keys = {c.name for c in table.columns if c.primary_key} | set(table.primary_key)
        for col in table.columns:
            target = targets.get(col.name) or (table.name if col.name in keys else None)
            if target is None or not has_label(target):
                names.append(f"{table.name}.{col.name}")
    return names


def build_schema(sem: SemanticModel) -> dict:
    """Le formulaire : chaque colonne est choisie dans une liste fermée."""
    column = {"type": "string", "enum": list(_columns(sem))}

    def form(**properties) -> dict:
        return {"type": "object", "properties": properties, "required": list(properties)}

    return form(
        calculs={"type": "array", "minItems": 1, "maxItems": 3, "items": form(
            fonction={"type": "string", "enum": FUNCTIONS}, colonne=column)},
        regrouper_par={"type": "array", "maxItems": 2,
                       "items": {"type": "string", "enum": _groupable(sem)}},
        filtres={"type": "array", "maxItems": 4, "items": form(
            colonne=column, comparateur={"type": "string", "enum": COMPARATORS},
            valeur={"type": "string"})},
        tri={"type": "string", "enum": SORTS},
        limite={"type": "integer"},
    )


def build_prompt(question: str, sem: SemanticModel) -> str:
    lines = []
    for table in sem.tables:
        lines.append(f"Table {table.table} : {table.meaning}"
                     + (f" ({', '.join(table.synonyms)})" if table.synonyms else ""))
        for col in table.columns:
            synonyms = f" ({', '.join(col.synonyms)})" if col.synonyms else ""
            lines.append(f"- {table.table}.{col.column} [{col.role.value}] : "
                         f"{col.meaning}{synonyms}")
    schema = "\n".join(lines)
    return f"""Tu traduis une question métier en calcul sur une base de données.

{schema}

Consignes :
- "calculs" : un seul, sauf si la question en demande plusieurs. TOTAL et MOYENNE sur une colonne [measure] ; NOMBRE sur la colonne [identifier] de la table à compter.
- "regrouper_par" : seulement si la question dit "par ..." ou "chaque ...". Préfère un nom lisible à un numéro. Sinon liste vide.
- "filtres" : conditions sur un texte, un nombre ou une date (format AAAA-MM-JJ). Une année entière : deux filtres, du 1er janvier au 31 décembre. Sinon liste vide.
- "limite" : le nombre de résultats demandés ("top 5" : 5), sinon 0. "tri" : AUCUN si rien n'est demandé.

Exemples, sur une AUTRE base (n'utilise pas ces colonnes) :
Question : Montant total des ventes par ville
{{"calculs":[{{"fonction":"TOTAL","colonne":"vente.montant"}}],"regrouper_par":["magasin.ville"],"filtres":[],"tri":"AUCUN","limite":0}}
Question : Combien de ventes dépassent 100 en 2020 ?
{{"calculs":[{{"fonction":"NOMBRE","colonne":"vente.id"}}],"regrouper_par":[],"filtres":[{{"colonne":"vente.montant","comparateur":">","valeur":"100"}},{{"colonne":"vente.jour","comparateur":">=","valeur":"2020-01-01"}},{{"colonne":"vente.jour","comparateur":"<=","valeur":"2020-12-31"}}],"tri":"AUCUN","limite":0}}
Question : Les 3 villes qui ont le plus de magasins
{{"calculs":[{{"fonction":"NOMBRE","colonne":"magasin.id"}}],"regrouper_par":["magasin.ville"],"filtres":[],"tri":"DECROISSANT","limite":3}}

Maintenant, avec les tables du début.
Question : {question}"""


# Mots trop généraux pour prouver que la question parle de la base.
_COMMON = {"quel", "quels", "quelle", "quelles", "sont", "dans", "avec", "pour", "plus",
           "moins", "chaque", "combien", "nombre", "total", "moyen", "moyenne", "table",
           "identifiant", "numero", "code", "date", "valeur", "liste"}


def _stems(text: str) -> set[str]:
    """Débuts de mots, pour rapprocher "salariale" et "salaire"."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w[:4] for w in re.findall(r"[a-z]{4,}", plain) if w not in _COMMON}


def check_topic(question: str, sem: SemanticModel) -> None:
    """Refuse une question sans aucun rapport avec la base.

    Ce contrôle est fait par du code : un petit modèle répond mal à « as-tu
    compris ? » (qwen2.5:3b refusait toutes les questions).
    """
    known = set()
    for table in sem.tables:
        for ann in [table, *table.columns]:
            known |= _stems(" ".join([ann.meaning, *ann.synonyms]))
    if not _stems(question) & known:
        raise QuestionNotUnderstoodError(
            "Cette question ne semble pas porter sur la base. Précisez le calcul voulu, "
            "par exemple « salaire moyen par département ».")


def check_nothing_lost(question: str, form: dict) -> None:
    """Un nombre ou un « par ... » oublié donnerait un KPI faux, sans avertissement."""
    answer = json.dumps(form)
    for number in re.findall(r"\d+", question):
        if number not in answer:
            raise QuestionNotUnderstoodError(
                f"Le LLM n'a pas tenu compte de « {number} ». Reformulez la question.")
    if re.search(r"\b(par|chaque)\b", question.lower()) and not form.get("regrouper_par"):
        raise QuestionNotUnderstoodError(
            "Le LLM n'a pas trouvé la colonne de regroupement. Ajoutez un synonyme dans "
            "la vue Validation, ou reformulez.")


def fill_form(question: str, sem: SemanticModel) -> dict:
    check_topic(question, sem)
    form = chat_json(build_prompt(question, sem), build_schema(sem), timeout=120)
    log.info("Formulaire du LLM : %s", json.dumps(form, ensure_ascii=False))
    check_nothing_lost(question, form)
    if not re.search(r"\bet\b|,", question.lower()):
        form["calculs"] = form["calculs"][:1]     # un seul calcul demandé
    return form


# -- 2. Écrire le script ------------------------------------------------------

def _identifier(text: str) -> str:
    """"Salaire mensuel" → "salaire_mensuel"."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9]+", "_", plain).strip("_")
    return re.sub(r"^(les?|la|l)_", "", name)[:40].strip("_") or "resultat"


def _ref(name: str) -> str:
    table, column = name.split(".", 1)
    return f"{table.upper()}[{column.upper()}]"


def _value(raw: str, numeric: bool) -> str:
    raw = str(raw).strip()
    if numeric:
        number = raw.replace(" ", "").replace(",", ".")
        if not re.fullmatch(r"\d+(\.\d+)?", number):
            raise QuestionNotUnderstoodError(f"« {raw} » n'est pas un nombre utilisable.")
        return number
    if '"' in raw or "\n" in raw:
        raise QuestionNotUnderstoodError("Une valeur ne peut pas contenir de guillemets.")
    return f'"{raw}"'


def _bounds(raw: str) -> tuple[date, date]:
    """Premier et dernier jour de "1981", "1981-06" ou "1981-06-15"."""
    try:
        parts = [int(p) for p in str(raw).strip()[:10].split("-")]
        if len(parts) == 1:
            return date(parts[0], 1, 1), date(parts[0], 12, 31)
        if len(parts) == 2:
            return date(*parts, 1), date(*parts, monthrange(*parts)[1])
        return date(*parts), date(*parts)
    except (ValueError, TypeError) as exc:
        raise QuestionNotUnderstoodError(f"« {raw} » n'est pas une date utilisable.") from exc


def _period(filters: list[dict]) -> str:
    """Traduit les filtres de date en clause PERIODE, seule façon de dater en DSL."""
    if len({f["colonne"] for f in filters}) > 1:
        raise QuestionNotUnderstoodError("Une seule colonne de date à la fois.")
    start, end = date(1900, 1, 1), date(2999, 12, 31)
    for f in filters:
        first, last = _bounds(f["valeur"])
        operator = f["comparateur"]
        if operator == "!=":
            raise QuestionNotUnderstoodError("Exclure une date n'est pas possible.")
        if operator in (">=", "=="):
            start = max(start, first)
        if operator in ("<=", "=="):
            end = min(end, last)
        if operator == ">":
            start = max(start, last + timedelta(days=1))
        if operator == "<":
            end = min(end, first - timedelta(days=1))
    return f' PERIODE {_ref(filters[0]["colonne"])} ENTRE "{start}" ET "{end}"'


def write_script(form: dict, sem: SemanticModel) -> str:
    """Transforme le formulaire rempli en script DSL."""
    if not form.get("calculs"):
        raise QuestionNotUnderstoodError("Le LLM n'a trouvé aucun calcul dans la question.")
    try:
        return _write(form, sem)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise LLMError(f"Formulaire du LLM inutilisable : {exc!r}") from exc


def _write(form: dict, sem: SemanticModel) -> str:
    columns = _columns(sem)
    aliases, parts = [], []
    for item in form["calculs"]:
        function, name = item["fonction"], item["colonne"]
        columns[name], PREFIX[function]                   # KeyError si inventé
        table, column = name.split(".", 1)
        table_sem = sem.get_table(table)
        col_sem = table_sem.get_column(column) if table_sem else None
        label = (table_sem if function == "NOMBRE" else col_sem)
        alias = PREFIX[function] + _identifier(label.meaning if label else column)
        if alias in aliases:
            alias = f"{alias}_{len(aliases) + 1}"
        aliases.append(alias)
        parts.append(f"{function}({_ref(name)}) APPELÉ {alias}")
    script = "AFFICHER " + ", ".join(parts)

    groups = list(dict.fromkeys(form.get("regrouper_par") or []))
    if groups:
        for name in groups:
            columns[name]
        script += " REGROUPE_PAR " + ", ".join(map(_ref, groups))

    conditions, dates = [], []
    for f in form.get("filtres") or []:
        if f["comparateur"] not in COMPARATORS:
            raise ValueError(f["comparateur"])
        if columns[f["colonne"]].normalized_type in DATE_TYPES:
            dates.append(f)
            continue
        value = _value(f["valeur"], columns[f["colonne"]].is_numeric)
        conditions.append(f"{_ref(f['colonne'])} {f['comparateur']} {value}")
    if conditions:
        script += " SI " + " && ".join(conditions)

    if dates:
        script += _period(dates)

    limit, sort = int(form.get("limite") or 0), form.get("tri", "AUCUN")
    if groups and (sort != "AUCUN" or limit > 0):
        script += f" TRIE_PAR {aliases[0]} {'CROISSANT' if sort == 'CROISSANT' else 'DECROISSANT'}"
        if limit > 0:
            script += f" TOP {limit}"
    return script
