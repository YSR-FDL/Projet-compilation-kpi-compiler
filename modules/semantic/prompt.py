"""Construit le prompt d'annotation d'une table."""
from contracts.schema import Table


def _describe_columns(table: Table) -> str:
    pk = {name.upper() for name in table.primary_key}
    refs = {}
    for fk in table.foreign_keys:
        for col, target in zip(fk.columns, fk.references_columns):
            refs[col.upper()] = f"{fk.references_table}.{target}"

    lines = []
    for col in table.columns:
        parts = [f"- {col.name} : {col.original_type}"]
        if col.primary_key or col.name.upper() in pk:
            parts.append("clé primaire")
        if col.name.upper() in refs:
            parts.append(f"clé étrangère vers {refs[col.name.upper()]}")
        if col.comment:
            parts.append(f"commentaire : {col.comment}")
        lines.append(", ".join(parts))
    return "\n".join(lines)


def build_prompt(table: Table) -> str:
    comment = f"Commentaire : {table.comment}\n" if table.comment else ""
    checks = "".join(f"Contrainte : {c.expression}\n" for c in table.check_constraints)
    return f"""Tu annotes une base de données pour des utilisateurs métier. Réponds en français.

Table {table.name}
{comment}{checks}Colonnes :
{_describe_columns(table)}

Consignes :
- "meaning" de la table : ce que représente une ligne (ex. "Départements de l'entreprise"), jamais "Table X".
- "synonyms" : mots qu'un utilisateur emploierait dans une question, sans nom technique ni abréviation.
- Annote toutes les colonnes, avec leur nom exact, et n'en invente aucune.

Rôles :
- IDENTIFIER : identifie une ligne, on la compte.
- MEASURE : valeur chiffrée qu'on additionne ou dont on fait la moyenne.
- DIMENSION : sert à regrouper ou filtrer (catégorie, statut, clé étrangère, nom d'un département ou d'une catégorie).
- TEMPORAL : date ou heure.
- DESCRIPTIVE : texte propre à un individu, seulement affiché (nom d'une personne, commentaire libre)."""
