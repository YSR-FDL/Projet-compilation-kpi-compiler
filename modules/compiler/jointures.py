"""Déduction des jointures à partir des clés étrangères — modules/compiler/jointures.py

Utilisé par semantic_check.py (pour refuser un script) et codegen.py (pour
écrire les JOIN) : les deux raisonnent ainsi sur le même arbre.

  - Règle n°3 : deux tables peuvent être reliées directement ou à travers
    des tables intermédiaires (transitivité).
  - Règle n°4 : s'il existe plusieurs chemins possibles, on refuse plutôt que
    d'en choisir un au hasard.
"""
from __future__ import annotations

from dataclasses import dataclass

from contracts.schema import ForeignKey, SchemaMetadata


class JointureError(Exception):
    """Tables impossibles à relier, ou reliables de plusieurs façons."""


@dataclass(frozen=True)
class Arete:
    enfant: str          # table qui porte la clé étrangère
    parent: str          # table référencée
    fk: ForeignKey
    rang: int            # distingue deux clés entre les mêmes tables

    def autre(self, table: str) -> str:
        return self.parent if table == self.enfant else self.enfant


def _aretes(mld: SchemaMetadata) -> list[Arete]:
    aretes = []
    for table in mld.tables:
        for rang, fk in enumerate(table.foreign_keys):
            parent = mld.get_table(fk.references_table)
            if parent is not None and parent.name != table.name:  # auto-référence ignorée
                aretes.append(Arete(table.name, parent.name, fk, rang))
    return aretes


def _chemin(aretes: list[Arete], departs: set[str], but: str, interdite: Arete | None = None):
    """Plus court chemin (parcours en largeur) d'une des tables `departs` vers `but`."""
    chemins: dict[str, list[tuple[str, Arete]]] = {d: [] for d in departs}
    file = sorted(departs)
    for courante in file:  # la liste grandit pendant le parcours
        if courante == but:
            return chemins[courante]
        for a in aretes:
            if a is not interdite and courante in (a.enfant, a.parent):
                voisine = a.autre(courante)
                if voisine not in chemins:
                    chemins[voisine] = chemins[courante] + [(voisine, a)]
                    file.append(voisine)
    return None


def arbre_de_jointure(mld: SchemaMetadata, tables: list[str]) -> list[tuple[str, Arete]]:
    """Renvoie la suite (nouvelle_table, arête) qui relie toutes les `tables`.

    `tables` contient les noms exacts du schéma ; la première est celle du FROM.
    """
    aretes = _aretes(mld)
    jointes = {tables[0]}
    arbre: list[tuple[str, Arete]] = []

    for table in tables[1:]:
        if table in jointes:
            continue
        chemin = _chemin(aretes, jointes, table)
        if chemin is None:
            raise JointureError(
                f"Impossible de relier {tables[0]} et {table} : aucune suite de clés "
                f"étrangères ne les relie."
            )
        for nouvelle, arete in chemin:
            # Une autre route entre les deux extrémités = plusieurs arbres possibles.
            ancienne = arete.autre(nouvelle)
            if _chemin(aretes, {ancienne}, nouvelle, interdite=arete) is not None:
                raise JointureError(
                    f"Jointure ambiguë entre {ancienne} et {nouvelle} : plusieurs chemins de "
                    f"clés étrangères sont possibles."
                )
            jointes.add(nouvelle)
            arbre.append((nouvelle, arete))
    return arbre
