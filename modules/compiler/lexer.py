"""Lexer (analyse lexicale) du DSL — modules/compiler/lexer.py

Découpe un script DSL en une liste de tokens, selon la grammaire décrite
dans docs/dsl_grammar.md.

Catégories de tokens produites :
 1. MOT_CLE          AFFICHER, TOTAL, APPELÉ, REGROUPE_PAR, SI, TRIE_PAR, TOP, UNION, ...
 2. IDENTIFIANT       EMP, DEPT, SAL, DNAME, masse_salariale, ...
 3. NOMBRE            2000, 10000, 0.7
 4. CHAINE            "SALES", "2026-11-01"
 5. COMPARATEUR       == != < <= > >=
 6. LOGIQUE           && || !
 7. ARITHMETIQUE      + - * / %
 8. CROCHET_OUVRANT / CROCHET_FERMANT      [ ]
 9. PARENTHESE_OUVRANTE / PARENTHESE_FERMANTE   ( )
10. VIRGULE / POINT   , .
11. (commentaires "# ..." : ignorés, ne produisent aucun token)

Les mots-clés sont insensibles à la casse (règle sémantique n°1 de la
grammaire) : le lexer normalise chaque mot en majuscules avant de le
comparer à la liste des mots réservés.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TokenType(str, Enum):
    MOT_CLE = "MOT_CLE"
    IDENTIFIANT = "IDENTIFIANT"
    NOMBRE = "NOMBRE"
    CHAINE = "CHAINE"
    COMPARATEUR = "COMPARATEUR"
    LOGIQUE = "LOGIQUE"
    ARITHMETIQUE = "ARITHMETIQUE"
    CROCHET_OUVRANT = "CROCHET_OUVRANT"
    CROCHET_FERMANT = "CROCHET_FERMANT"
    PARENTHESE_OUVRANTE = "PARENTHESE_OUVRANTE"
    PARENTHESE_FERMANTE = "PARENTHESE_FERMANTE"
    VIRGULE = "VIRGULE"
    POINT = "POINT"
    FIN = "FIN"                # marqueur de fin de script


# Mots-clés reconnus par la grammaire (docs/dsl_grammar.md, section 3).
# Comparaison toujours faite en MAJUSCULES : le DSL est insensible à la casse.
MOTS_CLES = {
    "AFFICHER", "DISTINCT", "TOTAL", "MOYENNE", "NOMBRE", "MINIMUM", "MAXIMUM",
    "APPELÉ", "REGROUPE_PAR", "SI", "SI_RESULTAT", "AU_MOINS_UN", "PERIODE",
    "DERNIER", "ENTRE", "ET", "JOUR", "MOIS", "ANNEE", "TRIE_PAR",
    "CROISSANT", "DECROISSANT", "TOP", "UNION",
}

# Longueur maximale d'un identifiant (règle sémantique n°19).
LONGUEUR_MAX_IDENTIFIANT = 64


class LexerError(Exception):
    """Erreur lexicale : caractère ou séquence invalide dans le script."""

    def __init__(self, message: str, line: int, column: int):
        self.message = message
        self.line = line
        self.column = column
        super().__init__(f"[ligne {line}, colonne {column}] {message}")


@dataclass
class Token:
    type: TokenType
    value: str
    line: int
    column: int

    def __repr__(self) -> str:  # pragma: no cover - confort de debug
        return f"Token({self.type.value}, {self.value!r}, L{self.line}:C{self.column})"


def _est_lettre(ch: str) -> bool:
    """Lettre ASCII ou lettre accentuée française (règle sémantique n°19)."""
    if ch.isalpha():
        return True
    return ch in "àâäéèêëîïôöùûüçÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ"


def _est_lettre_ou_chiffre(ch: str) -> bool:
    return _est_lettre(ch) or ch.isdigit() or ch == "_"


class Lexer:
    """Transforme un script DSL (texte) en liste de Token."""

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1

    # -- Aides bas niveau -------------------------------------------------

    def _caractere_courant(self) -> str | None:
        if self.pos >= len(self.source):
            return None
        return self.source[self.pos]

    def _caractere_suivant(self) -> str | None:
        if self.pos + 1 >= len(self.source):
            return None
        return self.source[self.pos + 1]

    def _avancer(self) -> str:
        """Consomme le caractère courant et met à jour ligne/colonne."""
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    # -- Point d'entrée ----------------------------------------------------

    def tokeniser(self) -> list[Token]:
        tokens: list[Token] = []
        while True:
            self._ignorer_espaces_et_commentaires()
            ch = self._caractere_courant()
            if ch is None:
                tokens.append(Token(TokenType.FIN, "", self.line, self.column))
                self._verifier_alias(tokens)
                return tokens

            ligne_debut, col_debut = self.line, self.column

            if _est_lettre(ch):
                tokens.append(self._lire_mot(ligne_debut, col_debut))
            elif ch.isdigit():
                tokens.append(self._lire_nombre(ligne_debut, col_debut))
            elif ch == '"':
                tokens.append(self._lire_chaine(ligne_debut, col_debut))
            elif ch in "=!<>":
                tokens.append(self._lire_comparateur_ou_logique(ligne_debut, col_debut))
            elif ch == "&":
                tokens.append(self._lire_double("&", TokenType.LOGIQUE, ligne_debut, col_debut))
            elif ch == "|":
                tokens.append(self._lire_double("|", TokenType.LOGIQUE, ligne_debut, col_debut))
            elif ch in "+-*/%":
                self._avancer()
                tokens.append(Token(TokenType.ARITHMETIQUE, ch, ligne_debut, col_debut))
            elif ch == "[":
                self._avancer()
                tokens.append(Token(TokenType.CROCHET_OUVRANT, ch, ligne_debut, col_debut))
            elif ch == "]":
                self._avancer()
                tokens.append(Token(TokenType.CROCHET_FERMANT, ch, ligne_debut, col_debut))
            elif ch == "(":
                self._avancer()
                tokens.append(Token(TokenType.PARENTHESE_OUVRANTE, ch, ligne_debut, col_debut))
            elif ch == ")":
                self._avancer()
                tokens.append(Token(TokenType.PARENTHESE_FERMANTE, ch, ligne_debut, col_debut))
            elif ch == ",":
                self._avancer()
                tokens.append(Token(TokenType.VIRGULE, ch, ligne_debut, col_debut))
            elif ch == ".":
                self._avancer()
                tokens.append(Token(TokenType.POINT, ch, ligne_debut, col_debut))
            else:
                raise LexerError(f"Caractère inattendu : {ch!r}", ligne_debut, col_debut)

    # -- Ignorer espaces et commentaires -----------------------------------

    def _ignorer_espaces_et_commentaires(self) -> None:
        while True:
            ch = self._caractere_courant()
            if ch is not None and ch.isspace():
                self._avancer()
                continue
            if ch == "#":
                while self._caractere_courant() is not None and self._caractere_courant() != "\n":
                    self._avancer()
                continue
            break

    # -- Lecture d'un mot (mot-clé ou identifiant) -------------------------

    def _lire_mot(self, ligne: int, col: int) -> Token:
        debut = self.pos
        while self._caractere_courant() is not None and _est_lettre_ou_chiffre(self._caractere_courant()):
            self._avancer()
        mot = self.source[debut:self.pos]

        if len(mot) > LONGUEUR_MAX_IDENTIFIANT:
            raise LexerError(
                f"Identifiant trop long ({len(mot)} caractères, max {LONGUEUR_MAX_IDENTIFIANT}) : {mot!r}",
                ligne, col,
            )

        if mot.upper() in MOTS_CLES:
            return Token(TokenType.MOT_CLE, mot.upper(), ligne, col)
        return Token(TokenType.IDENTIFIANT, mot, ligne, col)

    # -- Lecture d'un nombre ------------------------------------------------

    def _lire_nombre(self, ligne: int, col: int) -> Token:
        debut = self.pos
        while self._caractere_courant() is not None and self._caractere_courant().isdigit():
            self._avancer()
        if self._caractere_courant() == "." and (self._caractere_suivant() or "").isdigit():
            self._avancer()  # consomme le point décimal
            while self._caractere_courant() is not None and self._caractere_courant().isdigit():
                self._avancer()
        return Token(TokenType.NOMBRE, self.source[debut:self.pos], ligne, col)

    # -- Lecture d'une chaîne "..." -----------------------------------------

    def _lire_chaine(self, ligne: int, col: int) -> Token:
        self._avancer()  # consomme le guillemet ouvrant
        debut = self.pos
        while True:
            ch = self._caractere_courant()
            if ch is None or ch == "\n":
                raise LexerError("Chaîne non terminée (guillemet fermant manquant)", ligne, col)
            if ch == '"':
                valeur = self.source[debut:self.pos]
                self._avancer()  # consomme le guillemet fermant
                return Token(TokenType.CHAINE, valeur, ligne, col)
            self._avancer()

    # -- Opérateurs == != < <= > >= et négation ! ----------------------------

    def _lire_comparateur_ou_logique(self, ligne: int, col: int) -> Token:
        ch = self._avancer()
        suivant = self._caractere_courant()

        if ch == "=" :
            if suivant == "=":
                self._avancer()
                return Token(TokenType.COMPARATEUR, "==", ligne, col)
            raise LexerError(
                "'=' seul n'est pas un opérateur valide — utilisez '==' pour comparer",
                ligne, col,
            )
        if ch == "!":
            if suivant == "=":
                self._avancer()
                return Token(TokenType.COMPARATEUR, "!=", ligne, col)
            return Token(TokenType.LOGIQUE, "!", ligne, col)
        if ch == "<":
            if suivant == "=":
                self._avancer()
                return Token(TokenType.COMPARATEUR, "<=", ligne, col)
            return Token(TokenType.COMPARATEUR, "<", ligne, col)
        if ch == ">":
            if suivant == "=":
                self._avancer()
                return Token(TokenType.COMPARATEUR, ">=", ligne, col)
            return Token(TokenType.COMPARATEUR, ">", ligne, col)
        raise LexerError(f"Opérateur inattendu : {ch!r}", ligne, col)  # pragma: no cover

    # -- Opérateurs && et || (doublés uniquement) ----------------------------

    def _lire_double(self, attendu: str, type_token: TokenType, ligne: int, col: int) -> Token:
        ch = self._avancer()
        suivant = self._caractere_courant()
        if suivant == attendu:
            self._avancer()
            return Token(type_token, ch + attendu, ligne, col)
        nom = "&&" if attendu == "&" else "||"
        raise LexerError(f"'{ch}' seul n'est pas valide — utilisez '{nom}'", ligne, col)

    # -- Vérification : un alias (après APPELÉ) ne doit pas être un mot réservé

    def _verifier_alias(self, tokens: list[Token]) -> None:
        """Parcourt les tokens et rejette tout alias qui est un mot-clé.

        Un alias est l'IDENTIFIANT qui suit immédiatement le mot-clé APPELÉ,
        ex. : AFFICHER TOTAL(EMP[SAL]) APPELÉ total — ici "total" tombe sur
        le mot réservé TOTAL et serait tokenisé comme MOT_CLE, pas comme
        IDENTIFIANT. On détecte ce cas précis : un APPELÉ suivi d'un MOT_CLE
        (qui aurait dû être l'alias) plutôt que d'un IDENTIFIANT.
        """
        for i, tok in enumerate(tokens):
            if tok.type == TokenType.MOT_CLE and tok.value == "APPELÉ":
                suivant = tokens[i + 1] if i + 1 < len(tokens) else None
                if suivant is not None and suivant.type == TokenType.MOT_CLE:
                    raise LexerError(
                        f"'{suivant.value}' est un mot réservé du DSL — "
                        "impossible de l'utiliser comme alias après APPELÉ. "
                        "Choisissez un autre nom.",
                        suivant.line, suivant.column,
                    )


def tokenize(source: str) -> list[Token]:
    """Point d'entrée pratique : source DSL -> liste de tokens."""
    return Lexer(source).tokeniser()
