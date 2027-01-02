"""Tests du lexer DSL : modules/compiler/lexer.py — aucun besoin de base de données."""
import pytest

from modules.compiler.lexer import LexerError, Token, TokenType, tokenize


# -- Mots-clés et identifiants -------------------------------------------

def test_mot_cle_reconnu():
    tokens = tokenize("AFFICHER")
    assert tokens[0] == Token(TokenType.MOT_CLE, "AFFICHER", 1, 1)


@pytest.mark.parametrize("script", ["afficher", "Afficher", "AfFiChEr"])
def test_mot_cle_insensible_a_la_casse(script):
    tokens = tokenize(script)
    assert tokens[0].type is TokenType.MOT_CLE
    assert tokens[0].value == "AFFICHER"


def test_identifiant_reconnu():
    tokens = tokenize("masse_salariale")
    assert tokens[0] == Token(TokenType.IDENTIFIANT, "masse_salariale", 1, 1)


def test_identifiant_avec_accent():
    tokens = tokenize("salarié_moyen")
    assert tokens[0].type is TokenType.IDENTIFIANT
    assert tokens[0].value == "salarié_moyen"


def test_identifiant_trop_long_leve_une_erreur():
    mot_trop_long = "x" * 65
    with pytest.raises(LexerError, match="trop long"):
        tokenize(mot_trop_long)


# -- Nombres et chaînes ----------------------------------------------------

@pytest.mark.parametrize("texte, attendu", [
    ("2000", "2000"),
    ("0.7", "0.7"),
    ("14", "14"),
])
def test_nombre_reconnu(texte, attendu):
    tokens = tokenize(texte)
    assert tokens[0] == Token(TokenType.NOMBRE, attendu, 1, 1)


def test_chaine_reconnue():
    tokens = tokenize('"SALES"')
    assert tokens[0] == Token(TokenType.CHAINE, "SALES", 1, 1)


def test_chaine_non_terminee_leve_une_erreur():
    with pytest.raises(LexerError, match="non terminée"):
        tokenize('"SALES')


# -- Opérateurs de comparaison ---------------------------------------------

@pytest.mark.parametrize("op", ["==", "!=", "<", "<=", ">", ">="])
def test_comparateurs_reconnus(op):
    tokens = tokenize(f"EMP[SAL] {op} 2000")
    comparateur = next(t for t in tokens if t.type is TokenType.COMPARATEUR)
    assert comparateur.value == op


def test_egal_simple_est_refuse():
    """"=" seul (affectation) n'existe pas dans ce DSL, seul "==" compare."""
    with pytest.raises(LexerError, match="=="):
        tokenize("EMP[SAL] = 2000")


# -- Opérateurs logiques et arithmétiques -----------------------------------

@pytest.mark.parametrize("op", ["&&", "||"])
def test_logiques_doubles_reconnus(op):
    tokens = tokenize(f"EMP[SAL] > 0 {op} EMP[SAL] < 100")
    logique = next(t for t in tokens if t.type is TokenType.LOGIQUE and t.value == op)
    assert logique.value == op


@pytest.mark.parametrize("symbole, nom", [("&", "&&"), ("|", "||")])
def test_logique_simple_est_refuse(symbole, nom):
    with pytest.raises(LexerError, match=nom):
        tokenize(f"EMP[SAL] > 0 {symbole} EMP[SAL] < 100")


def test_negation_seule_est_un_token_logique():
    tokens = tokenize("!(EMP[SAL] > 2000)")
    assert tokens[0] == Token(TokenType.LOGIQUE, "!", 1, 1)


@pytest.mark.parametrize("op", ["+", "-", "*", "/", "%"])
def test_arithmetiques_reconnus(op):
    tokens = tokenize(f"EMP[SAL] {op} EMP[COMM]")
    arith = next(t for t in tokens if t.type is TokenType.ARITHMETIQUE)
    assert arith.value == op


# -- Délimiteurs -------------------------------------------------------------

def test_crochets_et_parentheses():
    tokens = tokenize("TOTAL(EMP[SAL])")
    types = [t.type for t in tokens if t.type != TokenType.FIN]
    assert types == [
        TokenType.MOT_CLE,               # TOTAL
        TokenType.PARENTHESE_OUVRANTE,
        TokenType.IDENTIFIANT,           # EMP
        TokenType.CROCHET_OUVRANT,
        TokenType.IDENTIFIANT,           # SAL
        TokenType.CROCHET_FERMANT,
        TokenType.PARENTHESE_FERMANTE,
    ]


def test_virgule_separe_les_colonnes():
    tokens = tokenize("EMP[SAL, COMM]")
    assert any(t.type == TokenType.VIRGULE for t in tokens)


# -- Commentaires --------------------------------------------------------------

def test_commentaire_est_ignore():
    tokens = tokenize("# ceci est ignoré\nAFFICHER")
    valeurs = [t.value for t in tokens if t.type != TokenType.FIN]
    assert valeurs == ["AFFICHER"]


def test_commentaire_en_fin_de_ligne():
    tokens = tokenize("AFFICHER # commentaire\nTOTAL")
    valeurs = [t.value for t in tokens if t.type != TokenType.FIN]
    assert valeurs == ["AFFICHER", "TOTAL"]


# -- Script complet -----------------------------------------------------------

def test_script_complet_produit_les_bons_tokens():
    script = (
        "AFFICHER MOYENNE(EMP[SAL]) APPELÉ salaire_moyen REGROUPE_PAR DEPT[DNAME]\n"
        'SI EMP[SAL] > 2000 && DEPT[DNAME] != "SALES"\n'
        "TRIE_PAR salaire_moyen DECROISSANT\n"
        "TOP 5"
    )
    tokens = tokenize(script)
    assert tokens[-1].type is TokenType.FIN
    # Le dernier token utile avant FIN doit être le nombre de TOP.
    assert tokens[-2] == Token(TokenType.NOMBRE, "5", 4, 5)


def test_position_ligne_colonne_est_correcte():
    tokens = tokenize("AFFICHER\nTOTAL")
    afficher, total = tokens[0], tokens[1]
    assert (afficher.line, afficher.column) == (1, 1)
    assert (total.line, total.column) == (2, 1)


# -- Règle : un alias ne peut pas être un mot réservé ------------------------

def test_alias_normal_est_accepte():
    tokens = tokenize("AFFICHER TOTAL(EMP[SAL]) APPELÉ masse_salariale")
    alias = tokens[-2]   # juste avant FIN
    assert alias == Token(TokenType.IDENTIFIANT, "masse_salariale", 1, 33)


@pytest.mark.parametrize("alias_interdit", ["total", "si", "top", "union"])
def test_alias_qui_est_un_mot_reserve_est_refuse(alias_interdit):
    script = f"AFFICHER TOTAL(EMP[SAL]) APPELÉ {alias_interdit}"
    with pytest.raises(LexerError, match="mot réservé"):
        tokenize(script)
