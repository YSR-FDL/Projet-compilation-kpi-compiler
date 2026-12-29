import type { CompilePhase, Dialect } from "../types/ui";

export const DIALECT_LABELS: Record<Dialect, string> = {
  postgresql: "PostgreSQL",
  oracle: "Oracle",
  mysql: "MySQL",
};

export const PHASE_LABELS: Record<CompilePhase, string> = {
  lexical: "Lexical",
  syntax: "Syntaxe",
  semantic: "Sémantique",
  codegen: "SQL",
};
