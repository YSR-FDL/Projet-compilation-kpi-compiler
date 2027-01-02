"""Point d'entrée public du module compiler — modules/compiler/__init__.py

Expose UNIQUEMENT compile_script(script, sem) -> CompileResult, conformément
au contrat attendu par orchestrator/pipeline.py (voir README.md, section 3).

Enchaîne les 4 phases classiques d'un compilateur :
  1. Lexicale   (lexer.py)          -> liste de tokens
  2. Syntaxique (parser.py)         -> AST
  3. Sémantique (semantic_check.py) -> messages d'erreurs/avertissements
  4. Génération (codegen.py)        -> requête SQL

À la moindre erreur bloquante (LEXICAL, SYNTAX ou SEMANTIC), on arrête et on
renvoie un CompileResult sans SQL, avec les messages collectés — cohérent
avec l'invariant de contracts/compile.py (SQL ssi aucune erreur).
"""
from __future__ import annotations

from contracts.compile import CompileMessage, CompilePhase, CompileResult, Severity
from contracts.semantic import SemanticModel

from modules.compiler.codegen import CodegenError, generate_sql
from modules.compiler.lexer import LexerError, tokenize
from modules.compiler.parser import Parser, ParserError
from modules.compiler.semantic_check import check_semantics


def compile_script(script: str, sem: SemanticModel) -> CompileResult:
    """Compile un script DSL en requête SQL, ou renvoie les erreurs rencontrées."""

    # -- Phase 1 : lexicale --------------------------------------------------
    try:
        tokens = tokenize(script)
    except LexerError as exc:
        return CompileResult(script=script, messages=[
            CompileMessage(phase=CompilePhase.LEXICAL, severity=Severity.ERROR,
                          message=exc.message, line=exc.line, column=exc.column),
        ])

    tokens_affichage = [t.value for t in tokens if t.type.value != "FIN"]

    # -- Phase 2 : syntaxique -------------------------------------------------
    try:
        ast = Parser(tokens).parser_programme()
    except ParserError as exc:
        return CompileResult(script=script, tokens=tokens_affichage, messages=[
            CompileMessage(phase=CompilePhase.SYNTAX, severity=Severity.ERROR,
                          message=exc.message, line=exc.line, column=exc.column),
        ])

    # -- Phase 3 : sémantique -------------------------------------------------
    resultat_semantique = check_semantics(ast, sem)
    if resultat_semantique.a_des_erreurs:
        return CompileResult(
            script=script, tokens=tokens_affichage, ast=ast,
            messages=resultat_semantique.messages,
        )

    # -- Phase 4 : génération de code -----------------------------------------
    try:
        sql = generate_sql(ast, sem)
    except CodegenError as exc:
        messages = list(resultat_semantique.messages)
        messages.append(CompileMessage(
            phase=CompilePhase.CODEGEN, severity=Severity.ERROR, message=str(exc),
        ))
        return CompileResult(script=script, tokens=tokens_affichage, ast=ast, messages=messages)

    return CompileResult(
        script=script, sql=sql, tokens=tokens_affichage, ast=ast,
        messages=resultat_semantique.messages,  # avertissements éventuels (non bloquants)
    )
