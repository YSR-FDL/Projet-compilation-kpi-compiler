"""Parser LL(1) du DSL — modules/compiler/parser.py

Analyseur syntaxique à PILE EXPLICITE (méthode LL(1) avec table d'analyse),
conformément à la méthode enseignée en cours (Compilation — Analyseur
Syntaxique Descendant, grammaire prédictive LL(1) : ensembles First/Follow,
table d'analyse, simulation de pile).

Contrairement à un analyseur récursif descendant (où la pile est implicite,
cachée dans les appels de fonctions Python), ici la pile est une vraie
structure de données (une list Python) qu'on manipule à la main : on y
empile des symboles (terminaux ou non-terminaux), et à chaque étape on
regarde son sommet + le token courant pour décider quoi faire — exactement
comme le tableau "Pile / Entrée / Action" du cours.

Grammaire traitée (docs/dsl_grammar.md) : version centrée sur le cœur du
DSL (AFFICHER/REGROUPE_PAR/SI/SI_RESULTAT/TRIE_PAR/TOP), qui couvre tous
les exemples de orchestrator/mocks.py. Les extensions avancées (UNION,
sous-requêtes, arithmétique, PERIODE) suivront le même principe une fois
cette base validée.

Production d'un AST conforme à ce qu'attend ui/src/components/AstTree.tsx :
chaque nœud est soit une feuille (str/int/float), soit un dict avec une clé
"type" (nom du nœud) et ses autres clés = ses enfants, soit une liste.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from modules.compiler.lexer import Token, TokenType, tokenize


# ---------------------------------------------------------------------------
# Symboles de la grammaire (terminaux = TokenType ou mot-clé exact ;
# non-terminaux = chaînes entre chevrons, comme en EBNF/BNF)
# ---------------------------------------------------------------------------

# Non-terminaux utilisés dans la pile.
NT_SCRIPT = "<script>"
NT_AFFICHE_CLAUSE = "<affiche_clause>"
NT_AFFICHE_SUITE = "<affiche_suite>"          # { "," agregation_expr APPELÉ identifiant }
NT_AGREGATION_EXPR = "<agregation_expr>"
NT_AGREGATION = "<agregation>"
NT_FONCTION = "<fonction>"
NT_COLONNE_REF = "<colonne_ref>"
NT_COLONNES_SUITE = "<colonnes_suite>"        # { "," nom_colonne }
NT_REGROUPE_PAR_OPT = "<regroupe_par_opt>"
NT_REGROUPE_SUITE = "<regroupe_suite>"
NT_SI_OPT = "<si_opt>"
NT_SI_RESULTAT_OPT = "<si_resultat_opt>"
NT_TRIE_PAR_OPT = "<trie_par_opt>"
NT_TRIE_SENS_OPT = "<trie_sens_opt>"
NT_TOP_OPT = "<top_opt>"
NT_EXPR_LOGIQUE = "<expr_logique>"
NT_EXPR_LOGIQUE_SUITE = "<expr_logique_suite>"
NT_TERME_LOGIQUE = "<terme_logique>"
NT_TERME_LOGIQUE_SUITE = "<terme_logique_suite>"
NT_FACTEUR_LOGIQUE = "<facteur_logique>"
NT_CONDITION = "<condition>"
NT_OPERANDE = "<operande>"

# Terminaux spéciaux (catégories de tokens du lexer, pas des mots-clés fixes).
T_IDENTIFIANT = "IDENTIFIANT"
T_NOMBRE = "NOMBRE"
T_CHAINE = "CHAINE"
T_COMPARATEUR = "COMPARATEUR"      # valeur exacte vérifiée séparément
T_FIN = "FIN"


class ParserError(Exception):
    """Erreur syntaxique : séquence de tokens qui ne respecte pas la grammaire."""

    def __init__(self, message: str, line: int, column: int):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"[ligne {line}, colonne {column}] {message}")


@dataclass
class ParseResult:
    ast: dict[str, Any]
    tokens_consommes: int = 0


# ---------------------------------------------------------------------------
# L'analyseur à pile explicite
# ---------------------------------------------------------------------------

class Parser:
    """Analyseur LL(1) piloté par une pile explicite de symboles.

    Chaque élément de la pile est soit :
      - un TUPLE ("TERMINAL", valeur_attendue_ou_None) : à faire correspondre
        directement au token courant (valeur_attendue_ou_None=None signifie
        "n'importe quel token de ce type", ex. n'importe quel IDENTIFIANT) ;
      - une chaîne "<non_terminal>" : à développer selon la table d'analyse ;
      - un tuple ("ACTION", fonction) : une action sémantique à exécuter
        immédiatement (construction de l'AST) sans consommer de token.
    """

    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        # Pile de construction de l'AST : chaque action empile/dépile ici
        # les morceaux d'arbre déjà reconnus, dans l'ordre de reconnaissance.
        self.ast_pile: list[Any] = []

    # -- Lecture du flux de tokens (pas la pile de symboles) ----------------

    def _courant(self) -> Token:
        return self.tokens[self.pos]

    def _avancer(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.type != TokenType.FIN:
            self.pos += 1
        return tok

    # -- Point d'entrée -------------------------------------------------------

    def parser_script(self) -> dict[str, Any]:
        """Lance la simulation de pile pour reconnaître <script>, retourne l'AST."""
        pile: list[Any] = [("ACTION", self._action_finaliser_script), NT_SCRIPT]

        while pile:
            sommet = pile.pop()

            if isinstance(sommet, tuple) and sommet[0] == "ACTION":
                sommet[1]()
                continue

            if isinstance(sommet, tuple) and sommet[0] == "TERMINAL":
                self._matcher_terminal(sommet)
                continue

            # Sinon : c'est un non-terminal, on consulte la table d'analyse.
            production = self._table_analyse(sommet, self._courant())
            # On empile la production en ORDRE INVERSE (le premier symbole
            # de la règle doit être au sommet, donc dépilé en premier).
            for symbole in reversed(production):
                pile.append(symbole)

        if len(self.ast_pile) != 1:
            raise ParserError(
                f"Erreur interne du parser : pile AST incohérente ({self.ast_pile!r})",
                self._courant().line, self._courant().column,
            )
        return self.ast_pile[0]

    # -- Correspondance d'un terminal ------------------------------------------

    def _matcher_terminal(self, attendu: tuple[str, str | None]) -> None:
        # attendu est ("TERMINAL", (type_token, valeur_ou_None)) : il faut
        # déstructurer DEUX niveaux, pas un seul, pour récupérer la valeur
        # réellement attendue (ex. "AFFICHER"), pas le sous-tuple entier.
        _, (type_attendu, valeur_attendue) = attendu
        tok = self._courant()

        ok = False
        if valeur_attendue is None:
            ok = True  # n'importe quelle valeur, seul le TYPE du token compte déjà été vérifié en amont
        elif tok.type == TokenType.MOT_CLE and tok.value == valeur_attendue:
            ok = True
        elif tok.type == TokenType.COMPARATEUR and tok.value == valeur_attendue:
            ok = True
        elif tok.type == TokenType.LOGIQUE and tok.value == valeur_attendue:
            ok = True
        elif tok.type in (
            TokenType.CROCHET_OUVRANT, TokenType.CROCHET_FERMANT,
            TokenType.PARENTHESE_OUVRANTE, TokenType.PARENTHESE_FERMANTE,
            TokenType.VIRGULE, TokenType.POINT,
        ) and tok.value == valeur_attendue:
            ok = True
        elif tok.type in (TokenType.IDENTIFIANT, TokenType.NOMBRE, TokenType.CHAINE):
            ok = True  # catégories "ouvertes" : la valeur exacte n'est pas fixée par la grammaire

        if not ok:
            raise ParserError(
                f"Attendu {valeur_attendue!r}, trouvé {tok.value!r} ({tok.type.value})",
                tok.line, tok.column,
            )
        self.ast_pile.append(self._avancer())

    # -- Table d'analyse LL(1) --------------------------------------------------
    #
    # Pour chaque non-terminal, on regarde le token courant (son "First")
    # pour décider quelle production appliquer — exactement la logique du
    # cours (ex. First(FONCTION) = {TOTAL, MOYENNE, NOMBRE, MINIMUM, MAXIMUM}).

    def _table_analyse(self, non_terminal: str, tok: Token) -> list[Any]:
        t, v = tok.type, tok.value

        if non_terminal == NT_SCRIPT:
            # script = affiche_clause [regroupe_par_opt] [si_opt] [si_resultat_opt]
            #          [trie_par_opt] [top_opt]
            return [
                NT_AFFICHE_CLAUSE, NT_REGROUPE_PAR_OPT, NT_SI_OPT,
                NT_SI_RESULTAT_OPT, NT_TRIE_PAR_OPT, NT_TOP_OPT,
            ]

        if non_terminal == NT_AFFICHE_CLAUSE:
            # affiche_clause = "AFFICHER" agregation_expr "APPELÉ" IDENTIFIANT affiche_suite
            if t == TokenType.MOT_CLE and v == "AFFICHER":
                return [
                    ("TERMINAL", ("MOT_CLE", "AFFICHER")),
                    NT_AGREGATION_EXPR,
                    ("TERMINAL", ("MOT_CLE", "APPELÉ")),
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    NT_AFFICHE_SUITE,
                    ("ACTION", self._action_construire_affiche),
                ]
            raise ParserError("Un script doit commencer par AFFICHER", tok.line, tok.column)

        if non_terminal == NT_AFFICHE_SUITE:
            # { "," agregation_expr "APPELÉ" IDENTIFIANT }
            if t == TokenType.VIRGULE:
                return [
                    ("TERMINAL", ("VIRGULE", ",")),
                    NT_AGREGATION_EXPR,
                    ("TERMINAL", ("MOT_CLE", "APPELÉ")),
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    NT_AFFICHE_SUITE,
                ]
            return []  # epsilon : rien d'autre à reconnaître ici

        if non_terminal == NT_AGREGATION_EXPR:
            # agregation_expr = agregation   (forme simplifiée : sans +-*/  pour l'instant)
            return [NT_AGREGATION]

        if non_terminal == NT_AGREGATION:
            # agregation = FONCTION "(" colonne_ref ")"
            return [
                NT_FONCTION,
                ("TERMINAL", ("PARENTHESE_OUVRANTE", "(")),
                NT_COLONNE_REF,
                ("TERMINAL", ("PARENTHESE_FERMANTE", ")")),
                ("ACTION", self._action_construire_agregation),
            ]

        if non_terminal == NT_FONCTION:
            if t == TokenType.MOT_CLE and v in {"TOTAL", "MOYENNE", "NOMBRE", "MINIMUM", "MAXIMUM"}:
                return [("TERMINAL", ("MOT_CLE", v))]
            raise ParserError(
                "Une fonction d'agrégation était attendue (TOTAL, MOYENNE, NOMBRE, MINIMUM ou MAXIMUM)",
                tok.line, tok.column,
            )

        if non_terminal == NT_COLONNE_REF:
            # colonne_ref = IDENTIFIANT "[" IDENTIFIANT colonnes_suite "]"
            if t == TokenType.IDENTIFIANT:
                return [
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    ("TERMINAL", ("CROCHET_OUVRANT", "[")),
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    NT_COLONNES_SUITE,
                    ("TERMINAL", ("CROCHET_FERMANT", "]")),
                    ("ACTION", self._action_construire_colonne_ref),
                ]
            raise ParserError("Un nom de table était attendu (ex: EMP)", tok.line, tok.column)

        if non_terminal == NT_COLONNES_SUITE:
            if t == TokenType.VIRGULE:
                return [
                    ("TERMINAL", ("VIRGULE", ",")),
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    NT_COLONNES_SUITE,
                ]
            return []

        if non_terminal == NT_REGROUPE_PAR_OPT:
            if t == TokenType.MOT_CLE and v == "REGROUPE_PAR":
                return [
                    ("TERMINAL", ("MOT_CLE", "REGROUPE_PAR")),
                    NT_COLONNE_REF,
                    NT_REGROUPE_SUITE,
                    ("ACTION", self._action_construire_regroupe_par),
                ]
            return [("ACTION", self._action_regroupe_par_absent)]

        if non_terminal == NT_REGROUPE_SUITE:
            if t == TokenType.VIRGULE:
                return [
                    ("TERMINAL", ("VIRGULE", ",")),
                    NT_COLONNE_REF,
                    NT_REGROUPE_SUITE,
                ]
            return []

        if non_terminal == NT_SI_OPT:
            if t == TokenType.MOT_CLE and v == "SI":
                return [
                    ("TERMINAL", ("MOT_CLE", "SI")),
                    NT_EXPR_LOGIQUE,
                    ("ACTION", self._action_construire_si),
                ]
            return [("ACTION", self._action_si_absent)]

        if non_terminal == NT_SI_RESULTAT_OPT:
            # Non traité dans cette version centrée sur le cœur du DSL : simple epsilon.
            if t == TokenType.MOT_CLE and v == "SI_RESULTAT":
                raise ParserError(
                    "SI_RESULTAT n'est pas encore géré par cette version du parser",
                    tok.line, tok.column,
                )
            return [("ACTION", self._action_si_resultat_absent)]

        if non_terminal == NT_TRIE_PAR_OPT:
            if t == TokenType.MOT_CLE and v == "TRIE_PAR":
                return [
                    ("TERMINAL", ("MOT_CLE", "TRIE_PAR")),
                    ("TERMINAL", ("IDENTIFIANT", None)),
                    NT_TRIE_SENS_OPT,
                    ("ACTION", self._action_construire_trie_par),
                ]
            return [("ACTION", self._action_trie_par_absent)]

        if non_terminal == NT_TRIE_SENS_OPT:
            if t == TokenType.MOT_CLE and v in {"CROISSANT", "DECROISSANT"}:
                return [("TERMINAL", ("MOT_CLE", v))]
            return [("ACTION", self._action_sens_absent)]

        if non_terminal == NT_TOP_OPT:
            if t == TokenType.MOT_CLE and v == "TOP":
                return [
                    ("TERMINAL", ("MOT_CLE", "TOP")),
                    ("TERMINAL", ("NOMBRE", None)),
                    ("ACTION", self._action_construire_top),
                ]
            return [("ACTION", self._action_top_absent)]

        # -- expr_logique = terme_logique { "||" terme_logique } ---------------
        if non_terminal == NT_EXPR_LOGIQUE:
            return [NT_TERME_LOGIQUE, NT_EXPR_LOGIQUE_SUITE]

        if non_terminal == NT_EXPR_LOGIQUE_SUITE:
            if t == TokenType.LOGIQUE and v == "||":
                return [
                    ("TERMINAL", ("LOGIQUE", "||")),
                    NT_TERME_LOGIQUE,
                    ("ACTION", lambda: self._action_combiner_logique("||")),
                    NT_EXPR_LOGIQUE_SUITE,
                ]
            return []

        # -- terme_logique = facteur_logique { "&&" facteur_logique } ----------
        if non_terminal == NT_TERME_LOGIQUE:
            return [NT_FACTEUR_LOGIQUE, NT_TERME_LOGIQUE_SUITE]

        if non_terminal == NT_TERME_LOGIQUE_SUITE:
            if t == TokenType.LOGIQUE and v == "&&":
                return [
                    ("TERMINAL", ("LOGIQUE", "&&")),
                    NT_FACTEUR_LOGIQUE,
                    ("ACTION", lambda: self._action_combiner_logique("&&")),
                    NT_TERME_LOGIQUE_SUITE,
                ]
            return []

        # -- facteur_logique = "!" "(" expr_logique ")" | condition | "(" expr_logique ")"
        if non_terminal == NT_FACTEUR_LOGIQUE:
            if t == TokenType.LOGIQUE and v == "!":
                return [
                    ("TERMINAL", ("LOGIQUE", "!")),
                    ("TERMINAL", ("PARENTHESE_OUVRANTE", "(")),
                    NT_EXPR_LOGIQUE,
                    ("TERMINAL", ("PARENTHESE_FERMANTE", ")")),
                    ("ACTION", self._action_construire_negation),
                ]
            if t == TokenType.PARENTHESE_OUVRANTE:
                return [
                    ("TERMINAL", ("PARENTHESE_OUVRANTE", "(")),
                    NT_EXPR_LOGIQUE,
                    ("TERMINAL", ("PARENTHESE_FERMANTE", ")")),
                ]
            if t == TokenType.IDENTIFIANT:
                return [NT_CONDITION]
            raise ParserError(
                "Une condition, '!' ou '(' était attendu dans l'expression logique",
                tok.line, tok.column,
            )

        # -- condition = operande comparateur operande --------------------------
        if non_terminal == NT_CONDITION:
            return [
                NT_OPERANDE,
                ("TERMINAL", ("COMPARATEUR", None)),
                NT_OPERANDE,
                ("ACTION", self._action_construire_condition),
            ]

        # -- operande = colonne_ref | valeur (NOMBRE/CHAINE) ----------------------
        if non_terminal == NT_OPERANDE:
            if t == TokenType.IDENTIFIANT:
                return [NT_COLONNE_REF]
            if t == TokenType.NOMBRE:
                return [("TERMINAL", ("NOMBRE", None))]
            if t == TokenType.CHAINE:
                return [("TERMINAL", ("CHAINE", None))]
            raise ParserError(
                "Une colonne (TABLE[col]), un nombre ou une chaîne était attendu",
                tok.line, tok.column,
            )

        raise ParserError(f"Non-terminal inconnu du parser : {non_terminal}", tok.line, tok.column)

    # -- Actions sémantiques : construction de l'AST --------------------------
    #
    # Chaque action dépile les morceaux déjà reconnus dans self.ast_pile et
    # empile le nœud d'AST qu'ils forment ensemble. Conçu pour produire la
    # forme générique attendue par ui/src/components/AstTree.tsx :
    # {"type": "...", "champ1": ..., "champ2": [...]}.

    def _action_construire_colonne_ref(self) -> None:
        # Pile (du bas vers le haut) : [... , "]" , colonnes_suite(liste) , IDENTIFIANT, "[", IDENTIFIANT(table)]
        # On a empilé : table_tok, "[", premiere_colonne_tok, *autres_colonnes_tok..., "]"
        # Les colonnes supplémentaires ont été accumulées comme tokens simples.
        fermant = self.ast_pile.pop()  # "]"
        colonnes: list[str] = []
        # On dépile jusqu'à retrouver le "[" correspondant.
        while True:
            item = self.ast_pile.pop()
            if isinstance(item, Token) and item.type == TokenType.CROCHET_OUVRANT:
                break
            if isinstance(item, Token) and item.type == TokenType.IDENTIFIANT:
                colonnes.append(item.value)
            # les virgules intermédiaires ne sont pas des Token ici (elles
            # sont consommées directement par _matcher_terminal et
            # apparaissent dans la pile ; on les ignore silencieusement)
            elif isinstance(item, Token) and item.type == TokenType.VIRGULE:
                continue
        table_tok = self.ast_pile.pop()
        colonnes.reverse()
        self.ast_pile.append({
            "type": "colonne_ref",
            "table": table_tok.value,
            "colonnes": sorted(colonnes),  # ensemble : ordre normalisé (règle sémantique n°6)
        })

    def _action_construire_agregation(self) -> None:
        paren_fermante = self.ast_pile.pop()  # ")"
        colonne_ref = self.ast_pile.pop()      # dict colonne_ref
        paren_ouvrante = self.ast_pile.pop()   # "("
        fonction_tok = self.ast_pile.pop()     # MOT_CLE TOTAL/MOYENNE/...
        self.ast_pile.append({
            "type": "agregation",
            "fonction": fonction_tok.value,
            "colonne": colonne_ref,
        })

    def _action_construire_affiche(self) -> None:
        # Version simplifiée : une seule agrégation (pas de affiche_suite empilée
        # si elle est vide — l'action epsilon ne pousse rien).
        alias_tok = self.ast_pile.pop()        # IDENTIFIANT (alias)
        appele_tok = self.ast_pile.pop()       # "APPELÉ"
        agregation = self.ast_pile.pop()       # dict agregation
        afficher_tok = self.ast_pile.pop()     # "AFFICHER"
        self.ast_pile.append({
            "type": "affiche_clause",
            "agregations": [{"agregation": agregation, "alias": alias_tok.value}],
        })

    def _action_regroupe_par_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_construire_regroupe_par(self) -> None:
        # Dépile toutes les colonne_ref empilées (une ou plus) jusqu'au mot-clé REGROUPE_PAR.
        colonnes: list[dict] = []
        while self.ast_pile and isinstance(self.ast_pile[-1], dict) and self.ast_pile[-1].get("type") == "colonne_ref":
            colonnes.append(self.ast_pile.pop())
        mot_cle = self.ast_pile.pop()  # "REGROUPE_PAR"
        colonnes.reverse()
        self.ast_pile.append({"type": "regroupe_par", "colonnes": colonnes})

    def _action_si_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_construire_si(self) -> None:
        expr = self.ast_pile.pop()
        mot_cle = self.ast_pile.pop()  # "SI"
        self.ast_pile.append({"type": "si", "condition": expr})

    def _action_si_resultat_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_trie_par_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_sens_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_construire_trie_par(self) -> None:
        sens = self.ast_pile.pop()          # Token CROISSANT/DECROISSANT ou None
        alias_tok = self.ast_pile.pop()     # IDENTIFIANT
        mot_cle = self.ast_pile.pop()       # "TRIE_PAR"
        self.ast_pile.append({
            "type": "trie_par",
            "alias": alias_tok.value,
            "sens": sens.value if isinstance(sens, Token) else "CROISSANT",
        })

    def _action_top_absent(self) -> None:
        self.ast_pile.append(None)

    def _action_construire_top(self) -> None:
        nombre_tok = self.ast_pile.pop()
        mot_cle = self.ast_pile.pop()  # "TOP"
        self.ast_pile.append({"type": "top", "valeur": int(nombre_tok.value)})

    def _action_combiner_logique(self, operateur: str) -> None:
        droite = self.ast_pile.pop()
        gauche = self.ast_pile.pop()
        self.ast_pile.append({"type": "logique", "operateur": operateur, "gauche": gauche, "droite": droite})

    def _action_construire_negation(self) -> None:
        paren_fermante = self.ast_pile.pop()
        expr = self.ast_pile.pop()
        paren_ouvrante = self.ast_pile.pop()
        negation_tok = self.ast_pile.pop()  # "!"
        self.ast_pile.append({"type": "negation", "expression": expr})

    def _action_construire_condition(self) -> None:
        droite = self.ast_pile.pop()
        comparateur_tok = self.ast_pile.pop()
        gauche = self.ast_pile.pop()
        self.ast_pile.append({
            "type": "condition",
            "gauche": self._valeur_operande(gauche),
            "comparateur": comparateur_tok.value,
            "droite": self._valeur_operande(droite),
        })

    @staticmethod
    def _valeur_operande(item: Any) -> Any:
        if isinstance(item, Token):
            if item.type == TokenType.NOMBRE:
                return float(item.value) if "." in item.value else int(item.value)
            return item.value
        return item  # déjà un dict colonne_ref

    def _action_finaliser_script(self) -> None:
        top = self.ast_pile.pop()
        trie_par = self.ast_pile.pop()
        si_resultat = self.ast_pile.pop()
        si = self.ast_pile.pop()
        regroupe_par = self.ast_pile.pop()
        affiche = self.ast_pile.pop()

        noeud: dict[str, Any] = {"type": "script", "affiche": affiche}
        if regroupe_par is not None:
            noeud["regroupe_par"] = regroupe_par
        if si is not None:
            noeud["si"] = si
        if si_resultat is not None:
            noeud["si_resultat"] = si_resultat
        if trie_par is not None:
            noeud["trie_par"] = trie_par
        if top is not None:
            noeud["top"] = top
        self.ast_pile.append(noeud)


def parse(script_source: str) -> dict[str, Any]:
    """Point d'entrée pratique : texte DSL -> AST (dict)."""
    tokens = tokenize(script_source)
    return Parser(tokens).parser_script()
