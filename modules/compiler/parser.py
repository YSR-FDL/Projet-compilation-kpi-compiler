"""Parser LL(1) du DSL — modules/compiler/parser.py

Analyseur syntaxique à PILE EXPLICITE (méthode LL(1) avec table d'analyse),
conformément à la méthode enseignée en cours (Compilation — Analyseur
Syntaxique Descendant, grammaire prédictive LL(1) : ensembles First/Follow,
table d'analyse, simulation de pile).

Contrairement à un analyseur récursif descendant (où la pile est implicite,
cachée dans les appels de fonctions Python), ici la pile est une vraie
structure de données (une list Python) qu'on manipule à la main. Les
sous-requêtes imbriquées ne demandent donc aucune récursion : elles
s'empilent comme n'importe quel autre non-terminal.

Grammaire traitée : docs/dsl_grammar.md, section 2.

Deux écarts assumés avec un LL(1) pur (le reste se décide avec 1 ou 2 tokens) :
  - une "(" en début de condition peut ouvrir une expression logique OU une
    expression arithmétique : on regarde le token qui suit la ")" associée ;
  - à l'intérieur d'une sous-requête, "APPELÉ identifiant" est facultatif
    (la section 6 de la grammaire l'omet, la section 2 l'exige).

Production d'un AST conforme à ce qu'attend ui/src/components/AstTree.tsx :
chaque nœud est soit une feuille (str/int/float), soit un dict avec une clé
"type" (nom du nœud) et ses autres clés = ses enfants, soit une liste.
"""
from __future__ import annotations

from typing import Any

from modules.compiler.lexer import Token, TokenType, tokenize

# ---------------------------------------------------------------------------
# Non-terminaux
# ---------------------------------------------------------------------------

NT_SCRIPT = "<script>"
NT_UNION_SUITE = "<union_suite>"
NT_DISTINCT_OPT = "<distinct_opt>"
NT_ELEMENT = "<element_affiche>"               # agregation_expr APPELÉ identifiant
NT_ELEMENT_SOUS_REQUETE = "<element_sous_requete>"   # idem, APPELÉ facultatif
NT_ALIAS_OPT = "<alias_opt>"
NT_AFFICHE_SUITE = "<affiche_suite>"
NT_AFFICHE_SUITE_SR = "<affiche_suite_sous_requete>"
NT_AGREGATION_EXPR = "<agregation_expr>"
NT_OPERATION_OPT = "<operation_opt>"
NT_TERME_AGREGE = "<terme_agrege>"
NT_AGREGATION = "<agregation>"
NT_EXPR_ARITH = "<expr_arith>"
NT_EXPR_ARITH_SUITE = "<expr_arith_suite>"
NT_TERME_ARITH = "<terme_arith>"
NT_TERME_ARITH_SUITE = "<terme_arith_suite>"
NT_FACTEUR_ARITH = "<facteur_arith>"
NT_COLONNE_REF = "<colonne_ref>"
NT_COLONNES_SUITE = "<colonnes_suite>"
NT_REGROUPE_PAR_OPT = "<regroupe_par_opt>"
NT_REGROUPE_SUITE = "<regroupe_suite>"
NT_SI_OPT = "<si_opt>"
NT_SI_RESULTAT_OPT = "<si_resultat_opt>"
NT_PERIODE_OPT = "<periode_opt>"
NT_OPERATEUR_PERIODE = "<operateur_periode>"
NT_VALEUR = "<valeur>"
NT_TRIE_PAR_OPT = "<trie_par_opt>"
NT_CLE_OPT = "<cle_resultat_opt>"
NT_TRIE_SENS_OPT = "<trie_sens_opt>"
NT_TOP_OPT = "<top_opt>"
NT_SOUS_REQUETE = "<sous_requete>"
# Les expressions logiques servent à SI et à SI_RESULTAT : mêmes règles, seul
# l'opérande change (d'où deux symboles d'opérande et de condition).
NT_EXPR_LOGIQUE = "<expr_logique>"
NT_EXPR_LOGIQUE_SUITE = "<expr_logique_suite>"
NT_TERME_LOGIQUE = "<terme_logique>"
NT_TERME_LOGIQUE_SUITE = "<terme_logique_suite>"
NT_FACTEUR_LOGIQUE = "<facteur_logique>"
NT_CONDITION = "<condition>"
NT_OPERANDE = "<operande>"
NT_AU_MOINS_UN_OPT = "<au_moins_un_opt>"

FONCTIONS = {"TOTAL", "MOYENNE", "NOMBRE", "MINIMUM", "MAXIMUM"}
UNITES_TEMPS = {"JOUR", "MOIS", "ANNEE"}


class ParserError(Exception):
    """Erreur syntaxique : séquence de tokens qui ne respecte pas la grammaire."""

    def __init__(self, message: str, line: int, column: int):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"[ligne {line}, colonne {column}] {message}")


# ---------------------------------------------------------------------------
# Fabriques de symboles de pile
# ---------------------------------------------------------------------------

def _mot(mot_cle: str) -> tuple:
    """Terminal à reconnaître puis jeter : mot-clé."""
    return ("TERMINAL", TokenType.MOT_CLE, mot_cle)


def _signe(type_token: TokenType, valeur: str) -> tuple:
    """Terminal à reconnaître puis jeter : ponctuation ou opérateur."""
    return ("TERMINAL", type_token, valeur)


def _capture(type_token: TokenType) -> tuple:
    """Terminal dont la valeur est conservée sur la pile de l'AST."""
    return ("CAPTURE", type_token)


_PAREN_O = _signe(TokenType.PARENTHESE_OUVRANTE, "(")
_PAREN_F = _signe(TokenType.PARENTHESE_FERMANTE, ")")
_CROCHET_O = _signe(TokenType.CROCHET_OUVRANT, "[")
_CROCHET_F = _signe(TokenType.CROCHET_FERMANT, "]")
_VIRGULE = _signe(TokenType.VIRGULE, ",")

_NOMS_TERMINAUX = {
    TokenType.IDENTIFIANT: "un identifiant",
    TokenType.NOMBRE: "un nombre",
    TokenType.CHAINE: "une chaîne entre guillemets",
    TokenType.COMPARATEUR: "un comparateur (== != < <= > >=)",
}


class Parser:
    """Analyseur LL(1) piloté par une pile explicite de symboles.

    Chaque élément de la pile est soit :
      - ("TERMINAL", type, valeur) : à faire correspondre au token courant ;
      - ("CAPTURE", type) : idem, mais la valeur est empilée dans l'AST ;
      - ("ACTION", fonction) : construction de l'AST, sans consommer de token ;
      - une chaîne "<non_terminal>" : à développer selon la table d'analyse.
    """

    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.ast_pile: list[Any] = []
        # True quand on analyse une expression SI_RESULTAT. Pile, car une
        # sous-requête peut contenir son propre SI au milieu d'un SI_RESULTAT.
        self._contextes: list[bool] = []

    # -- Lecture du flux de tokens -------------------------------------------

    def _courant(self) -> Token:
        return self.tokens[self.pos]

    def _suivant(self, decalage: int = 1) -> Token:
        return self.tokens[min(self.pos + decalage, len(self.tokens) - 1)]

    def _avancer(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.type != TokenType.FIN:
            self.pos += 1
        return tok

    def _erreur(self, message: str, tok: Token | None = None) -> ParserError:
        tok = tok or self._courant()
        trouve = "la fin du script" if tok.type == TokenType.FIN else repr(tok.value)
        return ParserError(f"{message} (trouvé {trouve})", tok.line, tok.column)

    # -- Points d'entrée ------------------------------------------------------

    def parser_programme(self) -> dict[str, Any]:
        """programme = script { "UNION" script }

        Renvoie l'AST du script seul, ou {"type": "union", "scripts": [...]}.
        """
        pile: list[Any] = [NT_UNION_SUITE, NT_SCRIPT]

        while pile:
            sommet = pile.pop()
            if isinstance(sommet, str):
                # La production est empilée en ORDRE INVERSE : son premier
                # symbole doit se retrouver au sommet.
                pile.extend(reversed(self._table_analyse(sommet, self._courant())))
            elif sommet[0] == "ACTION":
                sommet[1]()
            else:
                self._matcher_terminal(sommet)

        if self._courant().type != TokenType.FIN:
            raise self._erreur(
                "Fin du script attendue ; vérifiez l'ordre des clauses : REGROUPE_PAR, "
                "SI, SI_RESULTAT, PERIODE, TRIE_PAR, TOP"
            )
        if len(self.ast_pile) == 1:
            return self.ast_pile[0]
        return {"type": "union", "scripts": self.ast_pile}

    # -- Correspondance d'un terminal ------------------------------------------

    def _matcher_terminal(self, attendu: tuple) -> None:
        tok = self._courant()
        if attendu[0] == "CAPTURE":
            if tok.type != attendu[1]:
                raise self._erreur(f"Attendu : {_NOMS_TERMINAUX.get(attendu[1], attendu[1].value)}")
            self.ast_pile.append(self._avancer().value)
            return
        _, type_attendu, valeur = attendu
        if tok.type != type_attendu or tok.value != valeur:
            raise self._erreur(f"Attendu {valeur!r}")
        self._avancer()

    # -- Table d'analyse LL(1) --------------------------------------------------

    def _table_analyse(self, non_terminal: str, tok: Token) -> list[Any]:
        t, v = tok.type, tok.value

        def est_mot(*mots: str) -> bool:
            return t == TokenType.MOT_CLE and v in mots

        # -- programme et script ---------------------------------------------
        if non_terminal == NT_SCRIPT:
            if not est_mot("AFFICHER"):
                raise self._erreur("Un script doit commencer par AFFICHER")
            return [
                ("ACTION", lambda: self._ouvrir_requete("script")),
                _mot("AFFICHER"), NT_DISTINCT_OPT,
                ("ACTION", self._ouvrir_affiche),
                NT_ELEMENT, NT_AFFICHE_SUITE,
                ("ACTION", lambda: self._rattacher("affiche")),
                NT_REGROUPE_PAR_OPT, NT_SI_OPT, NT_SI_RESULTAT_OPT,
                NT_PERIODE_OPT, NT_TRIE_PAR_OPT, NT_TOP_OPT,
                ("ACTION", self._resoudre_references),
            ]

        if non_terminal == NT_UNION_SUITE:
            if est_mot("UNION"):
                return [_mot("UNION"), NT_SCRIPT, NT_UNION_SUITE]
            return []

        if non_terminal == NT_SOUS_REQUETE:
            return [
                _PAREN_O,
                ("ACTION", lambda: self._ouvrir_requete("sous_requete")),
                _mot("AFFICHER"),
                ("ACTION", lambda: self.ast_pile.append(False)),  # jamais DISTINCT
                ("ACTION", self._ouvrir_affiche),
                NT_ELEMENT_SOUS_REQUETE, NT_AFFICHE_SUITE_SR,
                ("ACTION", lambda: self._rattacher("affiche")),
                NT_REGROUPE_PAR_OPT, NT_SI_OPT, NT_SI_RESULTAT_OPT,
                ("ACTION", self._resoudre_references),
                _PAREN_F,
            ]

        # -- AFFICHER ----------------------------------------------------------
        if non_terminal == NT_DISTINCT_OPT:
            present = est_mot("DISTINCT")
            action = ("ACTION", lambda: self.ast_pile.append(present))
            return [_mot("DISTINCT"), action] if present else [action]

        if non_terminal == NT_ELEMENT:
            return [
                NT_AGREGATION_EXPR, _mot("APPELÉ"), _capture(TokenType.IDENTIFIANT),
                ("ACTION", self._action_element),
            ]

        if non_terminal == NT_ELEMENT_SOUS_REQUETE:
            return [NT_AGREGATION_EXPR, NT_ALIAS_OPT, ("ACTION", self._action_element)]

        if non_terminal == NT_ALIAS_OPT:
            if est_mot("APPELÉ"):
                return [_mot("APPELÉ"), _capture(TokenType.IDENTIFIANT)]
            return [("ACTION", lambda: self.ast_pile.append("sous_resultat"))]

        if non_terminal in (NT_AFFICHE_SUITE, NT_AFFICHE_SUITE_SR):
            if t == TokenType.VIRGULE:
                element = NT_ELEMENT if non_terminal == NT_AFFICHE_SUITE else NT_ELEMENT_SOUS_REQUETE
                return [_VIRGULE, element, non_terminal]
            return []

        # -- agregation_expr = agregation [ op (agregation|sous_requete|nombre) ]
        if non_terminal == NT_AGREGATION_EXPR:
            return [NT_AGREGATION, NT_OPERATION_OPT]

        if non_terminal == NT_OPERATION_OPT:
            if t == TokenType.ARITHMETIQUE and v in {"+", "-", "*", "/"}:
                return [
                    _capture(TokenType.ARITHMETIQUE), NT_TERME_AGREGE,
                    ("ACTION", lambda: self._action_binaire("operation")),
                ]
            return []

        if non_terminal == NT_TERME_AGREGE:
            if est_mot(*FONCTIONS):
                return [NT_AGREGATION]
            if t == TokenType.NOMBRE:
                return [_capture(TokenType.NOMBRE), ("ACTION", self._action_convertir_nombre)]
            if t == TokenType.PARENTHESE_OUVRANTE:
                return [NT_SOUS_REQUETE]
            raise self._erreur("Une agrégation, une sous-requête ou un nombre était attendu")

        if non_terminal == NT_AGREGATION:
            if not est_mot(*FONCTIONS):
                raise self._erreur(
                    "Une fonction d'agrégation était attendue (TOTAL, MOYENNE, NOMBRE, "
                    "MINIMUM ou MAXIMUM)"
                )
            return [
                _capture(TokenType.MOT_CLE), _PAREN_O, NT_DISTINCT_OPT, NT_EXPR_ARITH, _PAREN_F,
                ("ACTION", self._action_agregation),
            ]

        # -- expr_arith = terme_arith { ("+"|"-") terme_arith } -----------------
        if non_terminal == NT_EXPR_ARITH:
            return [NT_TERME_ARITH, NT_EXPR_ARITH_SUITE]

        if non_terminal == NT_TERME_ARITH:
            return [NT_FACTEUR_ARITH, NT_TERME_ARITH_SUITE]

        if non_terminal in (NT_EXPR_ARITH_SUITE, NT_TERME_ARITH_SUITE):
            additif = non_terminal == NT_EXPR_ARITH_SUITE
            operateurs = {"+", "-"} if additif else {"*", "/", "%"}
            if t == TokenType.ARITHMETIQUE and v in operateurs:
                return [
                    _capture(TokenType.ARITHMETIQUE),
                    NT_TERME_ARITH if additif else NT_FACTEUR_ARITH,
                    # L'action précède la suite : associativité à gauche.
                    ("ACTION", lambda: self._action_binaire("arithmetique")),
                    non_terminal,
                ]
            return []

        if non_terminal == NT_FACTEUR_ARITH:
            if t == TokenType.IDENTIFIANT:
                return [NT_COLONNE_REF]
            if t == TokenType.NOMBRE:
                return [_capture(TokenType.NOMBRE), ("ACTION", self._action_convertir_nombre)]
            if t == TokenType.PARENTHESE_OUVRANTE:
                return [_PAREN_O, NT_EXPR_ARITH, _PAREN_F]
            raise self._erreur("Une colonne (TABLE[col]), un nombre ou '(' était attendu")

        # -- colonne_ref = IDENTIFIANT "[" IDENTIFIANT { "," IDENTIFIANT } "]" ---
        if non_terminal == NT_COLONNE_REF:
            if t != TokenType.IDENTIFIANT:
                raise self._erreur("Un nom de table était attendu (ex: EMP)")
            return [
                _capture(TokenType.IDENTIFIANT), _CROCHET_O,
                ("ACTION", lambda: self.ast_pile.append([])),
                _capture(TokenType.IDENTIFIANT), ("ACTION", self._action_ajouter),
                NT_COLONNES_SUITE, _CROCHET_F,
                ("ACTION", self._action_colonne_ref),
            ]

        if non_terminal == NT_COLONNES_SUITE:
            if t == TokenType.VIRGULE:
                return [
                    _VIRGULE, _capture(TokenType.IDENTIFIANT),
                    ("ACTION", self._action_ajouter), NT_COLONNES_SUITE,
                ]
            return []

        # -- REGROUPE_PAR --------------------------------------------------------
        if non_terminal == NT_REGROUPE_PAR_OPT:
            if est_mot("REGROUPE_PAR"):
                return [
                    _mot("REGROUPE_PAR"),
                    ("ACTION", lambda: self.ast_pile.append({"type": "regroupe_par", "colonnes": []})),
                    NT_COLONNE_REF, ("ACTION", self._action_ajouter_regroupement),
                    NT_REGROUPE_SUITE,
                    ("ACTION", lambda: self._rattacher("regroupe_par")),
                ]
            return []

        if non_terminal == NT_REGROUPE_SUITE:
            if t == TokenType.VIRGULE:
                return [
                    _VIRGULE, NT_COLONNE_REF,
                    ("ACTION", self._action_ajouter_regroupement), NT_REGROUPE_SUITE,
                ]
            return []

        # -- SI / SI_RESULTAT -------------------------------------------------------
        if non_terminal in (NT_SI_OPT, NT_SI_RESULTAT_OPT):
            mot_cle, cle = ("SI", "si") if non_terminal == NT_SI_OPT else ("SI_RESULTAT", "si_resultat")
            if est_mot(mot_cle):
                return [
                    _mot(mot_cle), *self._logique(NT_EXPR_LOGIQUE, mot_cle == "SI_RESULTAT"),
                    ("ACTION", lambda: self._action_clause_logique(cle)),
                ]
            return []

        # -- PERIODE ------------------------------------------------------------
        if non_terminal == NT_PERIODE_OPT:
            if est_mot("PERIODE"):
                return [
                    _mot("PERIODE"), NT_COLONNE_REF, NT_OPERATEUR_PERIODE,
                    ("ACTION", lambda: self._rattacher("periode")),
                ]
            return []

        if non_terminal == NT_OPERATEUR_PERIODE:
            if est_mot("DERNIER"):
                if not (self._suivant().type == TokenType.MOT_CLE and self._suivant().value in UNITES_TEMPS):
                    raise self._erreur("DERNIER doit être suivi de JOUR, MOIS ou ANNEE", self._suivant())
                return [_mot("DERNIER"), _capture(TokenType.MOT_CLE), ("ACTION", self._action_dernier)]
            if est_mot("ENTRE"):
                return [_mot("ENTRE"), NT_VALEUR, _mot("ET"), NT_VALEUR, ("ACTION", self._action_entre)]
            raise self._erreur("PERIODE attend DERNIER ou ENTRE")

        if non_terminal == NT_VALEUR:
            if t == TokenType.CHAINE:
                return [_capture(TokenType.CHAINE)]
            if t == TokenType.NOMBRE:
                return [_capture(TokenType.NOMBRE), ("ACTION", self._action_convertir_nombre)]
            raise self._erreur("Une valeur (nombre ou chaîne) était attendue")

        # -- TRIE_PAR / TOP -----------------------------------------------------------
        if non_terminal == NT_TRIE_PAR_OPT:
            if est_mot("TRIE_PAR"):
                return [
                    _mot("TRIE_PAR"), _capture(TokenType.IDENTIFIANT), NT_CLE_OPT, NT_TRIE_SENS_OPT,
                    ("ACTION", self._action_trie_par),
                ]
            return []

        if non_terminal == NT_CLE_OPT:
            if t == TokenType.CROCHET_OUVRANT:
                return [_CROCHET_O, _capture(TokenType.IDENTIFIANT), _CROCHET_F]
            return [("ACTION", lambda: self.ast_pile.append(None))]

        if non_terminal == NT_TRIE_SENS_OPT:
            if est_mot("CROISSANT", "DECROISSANT"):
                return [_capture(TokenType.MOT_CLE)]
            return [("ACTION", lambda: self.ast_pile.append("CROISSANT"))]

        if non_terminal == NT_TOP_OPT:
            if est_mot("TOP"):
                if self._suivant().type != TokenType.NOMBRE or "." in self._suivant().value:
                    raise self._erreur("TOP attend un nombre entier", self._suivant())
                return [_mot("TOP"), _capture(TokenType.NOMBRE), ("ACTION", self._action_top)]
            return []

        production = self._production_logique(non_terminal, tok)
        if production is not None:
            return production
        raise self._erreur(f"Non-terminal inconnu du parser : {non_terminal}")

    # -- Expressions logiques (communes à SI et SI_RESULTAT) ----------------------
    #
    # Le contexte (SI ou SI_RESULTAT) est conservé dans self._contextes,
    # positionné par des actions placées autour de l'expression.

    def _logique(self, racine: str, resultat: bool) -> list[Any]:
        return [
            ("ACTION", lambda: self._contextes.append(resultat)),
            racine,
            ("ACTION", lambda: self._contextes.pop()),
        ]

    def _production_logique(self, non_terminal: str, tok: Token) -> list[Any] | None:
        t, v = tok.type, tok.value
        resultat = bool(self._contextes and self._contextes[-1])

        if non_terminal == NT_EXPR_LOGIQUE:
            return [NT_TERME_LOGIQUE, NT_EXPR_LOGIQUE_SUITE]
        if non_terminal == NT_TERME_LOGIQUE:
            return [NT_FACTEUR_LOGIQUE, NT_TERME_LOGIQUE_SUITE]

        if non_terminal in (NT_EXPR_LOGIQUE_SUITE, NT_TERME_LOGIQUE_SUITE):
            ou = non_terminal == NT_EXPR_LOGIQUE_SUITE
            operateur = "||" if ou else "&&"
            if t == TokenType.LOGIQUE and v == operateur:
                return [
                    _signe(TokenType.LOGIQUE, operateur),
                    NT_TERME_LOGIQUE if ou else NT_FACTEUR_LOGIQUE,
                    ("ACTION", lambda: self._action_combiner_logique(operateur)),
                    non_terminal,
                ]
            return []

        # facteur_logique = "!" "(" expr_logique ")" | condition | "(" expr_logique ")"
        if non_terminal == NT_FACTEUR_LOGIQUE:
            if t == TokenType.LOGIQUE and v == "!":
                return [
                    _signe(TokenType.LOGIQUE, "!"), _PAREN_O, NT_EXPR_LOGIQUE, _PAREN_F,
                    ("ACTION", self._action_negation),
                ]
            if t == TokenType.PARENTHESE_OUVRANTE and not self._parenthese_est_operande():
                return [_PAREN_O, NT_EXPR_LOGIQUE, _PAREN_F]
            return [NT_CONDITION]

        if non_terminal == NT_CONDITION:
            au_moins_un = [NT_AU_MOINS_UN_OPT] if resultat else [
                ("ACTION", lambda: self.ast_pile.append(False))]
            return [
                NT_OPERANDE, _capture(TokenType.COMPARATEUR), *au_moins_un, NT_OPERANDE,
                ("ACTION", self._action_condition),
            ]

        if non_terminal == NT_AU_MOINS_UN_OPT:
            present = t == TokenType.MOT_CLE and v == "AU_MOINS_UN"
            action = ("ACTION", lambda: self.ast_pile.append(present))
            return [_mot("AU_MOINS_UN"), action] if present else [action]

        # operande = expr_arith | valeur  (+ resultat_ref | sous_requete après SI_RESULTAT)
        if non_terminal == NT_OPERANDE:
            if t == TokenType.CHAINE:
                return [_capture(TokenType.CHAINE)]
            if t == TokenType.PARENTHESE_OUVRANTE and self._suivant().value == "AFFICHER":
                if not resultat:
                    raise self._erreur("Une sous-requête n'est permise que dans SI_RESULTAT ou AFFICHER")
                return [NT_SOUS_REQUETE]
            if resultat and t == TokenType.IDENTIFIANT and self._suivant().type != TokenType.CROCHET_OUVRANT:
                return [_capture(TokenType.IDENTIFIANT), ("ACTION", self._action_resultat_ref)]
            if t in (TokenType.IDENTIFIANT, TokenType.NOMBRE, TokenType.PARENTHESE_OUVRANTE):
                return [NT_EXPR_ARITH]
            raise self._erreur("Une colonne (TABLE[col]), un nombre ou une chaîne était attendu")

        return None

    def _parenthese_est_operande(self) -> bool:
        """La "(" courante ouvre-t-elle un opérande (et non une expression logique) ?"""
        if self._suivant().value == "AFFICHER":
            return True
        profondeur = 0
        for i in range(self.pos, len(self.tokens)):
            if self.tokens[i].type == TokenType.PARENTHESE_OUVRANTE:
                profondeur += 1
            elif self.tokens[i].type == TokenType.PARENTHESE_FERMANTE:
                profondeur -= 1
                if profondeur == 0:
                    apres = self.tokens[i + 1]
                    return apres.type in (TokenType.COMPARATEUR, TokenType.ARITHMETIQUE)
        return False

    # -- Actions sémantiques : construction de l'AST --------------------------

    def _ouvrir_requete(self, type_noeud: str) -> None:
        self.ast_pile.append({"type": type_noeud})

    def _ouvrir_affiche(self) -> None:
        distinct = self.ast_pile.pop()
        self.ast_pile.append({"type": "affiche_clause", "distinct": distinct, "agregations": []})

    def _rattacher(self, cle: str) -> None:
        """Accroche le dernier nœud construit à la requête située juste dessous."""
        noeud = self.ast_pile.pop()
        self.ast_pile[-1][cle] = noeud

    def _action_element(self) -> None:
        alias = self.ast_pile.pop()
        agregation = self.ast_pile.pop()
        self.ast_pile[-1]["agregations"].append({"agregation": agregation, "alias": alias})

    def _action_convertir_nombre(self) -> None:
        texte = self.ast_pile.pop()
        self.ast_pile.append(float(texte) if "." in texte else int(texte))

    def _action_binaire(self, type_noeud: str) -> None:
        droite = self.ast_pile.pop()
        operateur = self.ast_pile.pop()
        gauche = self.ast_pile.pop()
        self.ast_pile.append({
            "type": type_noeud, "operateur": operateur, "gauche": gauche, "droite": droite,
        })

    def _action_agregation(self) -> None:
        expression = self.ast_pile.pop()
        distinct = self.ast_pile.pop()
        fonction = self.ast_pile.pop()
        self.ast_pile.append({
            "type": "agregation", "fonction": fonction,
            "distinct": distinct, "expression": expression,
        })

    def _action_ajouter(self) -> None:
        valeur = self.ast_pile.pop()
        self.ast_pile[-1].append(valeur)

    def _action_ajouter_regroupement(self) -> None:
        colonne_ref = self.ast_pile.pop()
        self.ast_pile[-1]["colonnes"].append(colonne_ref)

    def _action_colonne_ref(self) -> None:
        colonnes = self.ast_pile.pop()
        table = self.ast_pile.pop()
        # Ensemble (règle n°6) : sans doublons ni ordre significatif.
        uniques = {c.upper(): c for c in colonnes}
        self.ast_pile.append({
            "type": "colonne_ref", "table": table,
            "colonnes": sorted(uniques.values(), key=str.upper),
        })

    def _action_clause_logique(self, cle: str) -> None:
        condition = self.ast_pile.pop()
        self.ast_pile[-1][cle] = {"type": cle, "condition": condition}

    def _action_combiner_logique(self, operateur: str) -> None:
        droite = self.ast_pile.pop()
        gauche = self.ast_pile.pop()
        self.ast_pile.append({"type": "logique", "operateur": operateur, "gauche": gauche, "droite": droite})

    def _action_negation(self) -> None:
        self.ast_pile.append({"type": "negation", "expression": self.ast_pile.pop()})

    def _action_resultat_ref(self) -> None:
        self.ast_pile.append({"type": "resultat_ref", "alias": self.ast_pile.pop(), "colonne": None})

    def _action_condition(self) -> None:
        droite = self.ast_pile.pop()
        au_moins_un = self.ast_pile.pop()
        comparateur = self.ast_pile.pop()
        gauche = self.ast_pile.pop()
        noeud = {"type": "condition", "gauche": gauche, "comparateur": comparateur, "droite": droite}
        if au_moins_un:
            noeud["au_moins_un"] = True
        self.ast_pile.append(noeud)

    def _action_dernier(self) -> None:
        unite = self.ast_pile.pop()
        colonne = self.ast_pile.pop()
        self.ast_pile.append({"type": "periode", "colonne": colonne, "operateur": "DERNIER", "unite": unite})

    def _action_entre(self) -> None:
        fin = self.ast_pile.pop()
        debut = self.ast_pile.pop()
        colonne = self.ast_pile.pop()
        self.ast_pile.append({
            "type": "periode", "colonne": colonne, "operateur": "ENTRE", "debut": debut, "fin": fin,
        })

    def _action_trie_par(self) -> None:
        sens = self.ast_pile.pop()
        colonne = self.ast_pile.pop()
        alias = self.ast_pile.pop()
        noeud = {"type": "trie_par", "alias": alias, "sens": sens}
        if colonne is not None:
            noeud["colonne"] = colonne
        self.ast_pile[-1]["trie_par"] = noeud

    def _action_top(self) -> None:
        self.ast_pile[-1]["top"] = {"type": "top", "valeur": int(self.ast_pile.pop())}

    def _resoudre_references(self) -> None:
        """Dans SI_RESULTAT, "x[col]" désigne un résultat si x est un alias."""
        requete = self.ast_pile[-1]
        if "si_resultat" not in requete:
            return
        alias = {item["alias"].upper() for item in requete["affiche"]["agregations"]}
        a_visiter = [requete["si_resultat"]["condition"]]
        while a_visiter:
            noeud = a_visiter.pop()
            if noeud["type"] == "logique":
                a_visiter += [noeud["gauche"], noeud["droite"]]
            elif noeud["type"] == "negation":
                a_visiter.append(noeud["expression"])
            else:
                for cote in ("gauche", "droite"):
                    operande = noeud[cote]
                    if (isinstance(operande, dict) and operande["type"] == "colonne_ref"
                            and operande["table"].upper() in alias and len(operande["colonnes"]) == 1):
                        noeud[cote] = {
                            "type": "resultat_ref", "alias": operande["table"],
                            "colonne": operande["colonnes"][0],
                        }


def parse(script_source: str) -> dict[str, Any]:
    """Point d'entrée pratique : texte DSL -> AST (dict)."""
    return Parser(tokenize(script_source)).parser_programme()
