import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { AskResult, CompileMessage, CompilePhase } from "../types/ui";
import "./CoreViews.css";

export type CompilationViewProps = {
  result: AskResult | null;
  open: boolean;
  onClose: () => void;
};

type StageId = "dsl" | CompilePhase;
type StageStatus = "done" | "error" | "warning" | "skipped";
type DrawerTab = "code" | "tokens" | "ast";

const COMPILER_PHASES: readonly CompilePhase[] = [
  "lexical",
  "syntax",
  "semantic",
  "codegen",
];

const PHASE_LABELS: Record<CompilePhase, string> = {
  lexical: "Lexical",
  syntax: "Syntaxe",
  semantic: "Sémantique",
  codegen: "SQL",
};

const SQL_KEYWORDS = new Set([
  "SELECT",
  "FROM",
  "WHERE",
  "JOIN",
  "INNER",
  "LEFT",
  "RIGHT",
  "FULL",
  "OUTER",
  "CROSS",
  "ON",
  "AS",
  "AND",
  "OR",
  "NOT",
  "IN",
  "IS",
  "NULL",
  "BETWEEN",
  "LIKE",
  "ILIKE",
  "GROUP",
  "BY",
  "HAVING",
  "ORDER",
  "ASC",
  "DESC",
  "LIMIT",
  "OFFSET",
  "DISTINCT",
  "CASE",
  "WHEN",
  "THEN",
  "ELSE",
  "END",
  "UNION",
  "ALL",
  "WITH",
  "OVER",
  "PARTITION",
  "CAST",
  "TRUE",
  "FALSE",
]);

const SQL_FUNCTIONS = new Set([
  "SUM",
  "COUNT",
  "AVG",
  "MIN",
  "MAX",
  "ROUND",
  "COALESCE",
  "NULLIF",
  "LOWER",
  "UPPER",
  "TRIM",
  "DATE_TRUNC",
  "EXTRACT",
  "YEAR",
  "MONTH",
  "DAY",
  "TO_CHAR",
]);

const DSL_KEYWORDS = new Set([
  "KPI",
  "METRIC",
  "SELECT",
  "FROM",
  "BY",
  "GROUP",
  "WHERE",
  "FILTER",
  "ORDER",
  "SORT",
  "LIMIT",
  "TOP",
  "AS",
  "CHART",
  "TITLE",
  "JOIN",
  "ON",
  "AND",
  "OR",
  "NOT",
  "IN",
  "ASC",
  "DESC",
  "HAVING",
  "DISPLAY",
  "TYPE",
  "TABLE",
  "BAR",
  "LINE",
  "NUMBER",
]);

const DSL_FUNCTIONS = new Set([
  "SUM",
  "COUNT",
  "AVG",
  "MIN",
  "MAX",
  "DISTINCT",
  "ROUND",
  "RATIO",
]);

const CODE_TOKEN_RE =
  /(--[^\n]*|#[^\n]*|'(?:''|[^'])*'|"(?:""|[^"])*"|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b|[(),;=<>/*+-])/g;

function highlightLine(line: string, mode: "sql" | "dsl"): ReactNode[] {
  if (line.length === 0) return [" "];

  const keywords = mode === "sql" ? SQL_KEYWORDS : DSL_KEYWORDS;
  const functions = mode === "sql" ? SQL_FUNCTIONS : DSL_FUNCTIONS;

  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let partIdx = 0;

  CODE_TOKEN_RE.lastIndex = 0;
  while ((match = CODE_TOKEN_RE.exec(line)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(line.slice(lastIndex, match.index));
    }

    const token = match[0];
    let className: string | null = null;

    if (token.startsWith("--") || token.startsWith("#")) {
      className = "tok-comment";
    } else if (token.startsWith("'") || token.startsWith('"')) {
      className = "tok-str";
    } else if (/^\d/.test(token)) {
      className = "tok-num";
    } else if (/^[A-Za-z_]/.test(token)) {
      const upper = token.toUpperCase();
      if (keywords.has(upper)) {
        className = "tok-kw";
      } else if (functions.has(upper)) {
        className = "tok-fn";
      }
    } else {
      className = "tok-punct";
    }

    if (className) {
      nodes.push(
        <span key={partIdx++} className={className}>
          {token}
        </span>,
      );
    } else {
      nodes.push(token);
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < line.length) {
    nodes.push(line.slice(lastIndex));
  }

  return nodes;
}

async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback below
    }
  }
  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

type CopyButtonProps = {
  text: string;
};

function CopyButton({ text }: CopyButtonProps) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  async function handleCopy() {
    if (!text) return;
    const ok = await copyText(text);
    if (!ok) return;
    setCopied(true);
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }
    timerRef.current = window.setTimeout(() => {
      setCopied(false);
      timerRef.current = null;
    }, 1600);
  }

  return (
    <button
      type="button"
      className={
        copied
          ? "text-btn core-copy-btn-compact is-copied"
          : "text-btn core-copy-btn-compact"
      }
      onClick={handleCopy}
      aria-live="polite"
    >
      {copied ? "Copié" : "Copier"}
    </button>
  );
}

function formatLocation(msg: CompileMessage): string | null {
  if (msg.line == null) return null;
  if (msg.column != null) {
    return `L.${msg.line}:${msg.column}`;
  }
  return `L.${msg.line}`;
}

export default function CompilationView({
  result,
  open,
  onClose,
}: CompilationViewProps) {
  const bodyScrollRef = useRef<HTMLDivElement>(null);

  const resultSignature = result
    ? `${result.question}::${result.script}::${result.compilation.sql ?? ""}`
    : "";

  const [tabState, setTabState] = useState<{
    key: string;
    tab: DrawerTab;
  }>({ key: "", tab: "code" });

  const [focusedLineState, setFocusedLineState] = useState<{
    key: string;
    line: number | null;
  }>({ key: "", line: null });

  const activeTab: DrawerTab =
    tabState.key === resultSignature ? tabState.tab : "code";

  const focusedLine =
    focusedLineState.key === resultSignature ? focusedLineState.line : null;

  const compilation = result?.compilation ?? null;
  const messages = useMemo(
    () => compilation?.messages ?? [],
    [compilation],
  );
  const dslSource = result?.script || compilation?.script || "";
  const sqlSource = compilation?.sql ?? null;
  const tokens = compilation?.tokens ?? null;
  const ast = compilation?.ast ?? null;

  const hasTokens = Array.isArray(tokens) && tokens.length > 0;
  const hasAst = ast !== null && ast !== undefined;

  const errorCount = useMemo(
    () => messages.filter((m) => (m.severity ?? "error") === "error").length,
    [messages],
  );

  const stages = useMemo(() => {
    const firstErrorPhaseIndex = COMPILER_PHASES.findIndex((phase) =>
      messages.some(
        (m) => m.phase === phase && (m.severity ?? "error") === "error",
      ),
    );

    const hasDsl = dslSource.trim().length > 0;
    const hasSql = Boolean(sqlSource && sqlSource.trim().length > 0);

    const items: Array<{
      id: StageId;
      label: string;
      status: StageStatus;
    }> = [
      {
        id: "dsl",
        label: "DSL",
        status: hasDsl ? "done" : "error",
      },
    ];

    COMPILER_PHASES.forEach((phase, index) => {
      const phaseMsgs = messages.filter((m) => m.phase === phase);
      const phaseErrors = phaseMsgs.filter(
        (m) => (m.severity ?? "error") === "error",
      ).length;
      const phaseWarnings = phaseMsgs.filter(
        (m) => m.severity === "warning",
      ).length;

      let status: StageStatus = "done";
      if (phaseErrors > 0) {
        status = "error";
      } else if (
        firstErrorPhaseIndex !== -1 &&
        index > firstErrorPhaseIndex &&
        !hasSql
      ) {
        status = "skipped";
      } else if (phase === "codegen" && !hasSql) {
        status = "error";
      } else if (phaseWarnings > 0) {
        status = "warning";
      }

      items.push({
        id: phase,
        label: PHASE_LABELS[phase],
        status,
      });
    });

    return items;
  }, [dslSource, messages, sqlSource]);

  const lineSeverityMap = useMemo(() => {
    const map = new Map<number, "error" | "warning">();
    for (const msg of messages) {
      if (msg.line == null) continue;
      const sev = msg.severity === "warning" ? "warning" : "error";
      const existing = map.get(msg.line);
      if (!existing || sev === "error") {
        map.set(msg.line, sev);
      }
    }
    return map;
  }, [messages]);

  const dslLines = useMemo(() => dslSource.split(/\r?\n/), [dslSource]);
  const sqlLines = useMemo(
    () => (sqlSource ? sqlSource.split(/\r?\n/) : []),
    [sqlSource],
  );
  const formattedAst = useMemo(
    () => (hasAst ? JSON.stringify(ast, null, 2) : ""),
    [ast, hasAst],
  );

  useEffect(() => {
    if (!open || activeTab !== "code" || focusedLine == null) return;
    const container = bodyScrollRef.current;
    if (!container) return;
    const target = container.querySelector<HTMLElement>(
      `[data-dsl-line="${focusedLine}"]`,
    );
    if (!target) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({
      behavior: prefersReduced ? "auto" : "smooth",
      block: "nearest",
    });
  }, [activeTab, focusedLine, open]);

  if (!open) {
    return null;
  }

  const compilationSucceeded =
    Boolean(compilation) &&
    errorCount === 0 &&
    Boolean(sqlSource && sqlSource.trim().length > 0);

  function selectTab(tab: DrawerTab) {
    setTabState({ key: resultSignature, tab });
  }

  function handleDiagnosticClick(line: number | null | undefined) {
    if (line == null) return;
    setTabState({ key: resultSignature, tab: "code" });
    setFocusedLineState({ key: resultSignature, line });
  }

  return (
    <aside
      className="compilation-drawer pane-card comp-drawer"
      aria-label="Compilation"
    >
      <header className="compilation-drawer-header comp-header">
        <div className="comp-header-left">
          <h2 className="comp-drawer-title">Compilation</h2>
          {result && compilation && (
            <span
              className={
                compilationSucceeded
                  ? "badge badge-success"
                  : "badge badge-danger"
              }
            >
              {compilationSucceeded ? "Compilé" : "Erreur"}
            </span>
          )}
        </div>

        <button type="button" className="text-btn" onClick={onClose}>
          Fermer
        </button>
      </header>

      {!result || !compilation ? (
        <div className="comp-empty" role="status">
          Aucune compilation
        </div>
      ) : (
        <>
          <div
            className="comp-strip"
            role="list"
            aria-label="Étapes de compilation"
          >
            {stages.map((stage) => (
              <div
                key={stage.id}
                role="listitem"
                className={`comp-step is-${stage.status}`}
              >
                <span className="comp-step-dot" aria-hidden="true" />
                <span className="comp-step-label truncate">{stage.label}</span>
              </div>
            ))}
          </div>

          {messages.length > 0 && (
            <div className="comp-diag-wrap" aria-label="Diagnostics">
              <ul className="diagnostic-list comp-diag-list">
                {messages.map((msg, idx) => {
                  const isWarning = msg.severity === "warning";
                  const loc = formatLocation(msg);
                  const isClickable = msg.line != null;
                  const phaseLabel = PHASE_LABELS[msg.phase] ?? msg.phase;
                  const isActiveLine =
                    msg.line != null && focusedLine === msg.line;

                  const inner = (
                    <div className="comp-diag-body">
                      <div className="comp-diag-meta">
                        <span
                          className={
                            isWarning
                              ? "badge badge-warning"
                              : "badge badge-danger"
                          }
                        >
                          {phaseLabel}
                        </span>
                        {loc && <span className="comp-diag-loc">{loc}</span>}
                      </div>
                      <span className="comp-diag-msg">{msg.message}</span>
                    </div>
                  );

                  return (
                    <li key={`${msg.phase}-${msg.line ?? "x"}-${idx}`}>
                      {isClickable ? (
                        <button
                          type="button"
                          className={[
                            "diagnostic-item comp-diag-item comp-diag-clickable",
                            isWarning ? "is-warning" : "is-error",
                            isActiveLine ? "is-focused" : "",
                          ]
                            .filter(Boolean)
                            .join(" ")}
                          onClick={() => handleDiagnosticClick(msg.line)}
                        >
                          {inner}
                        </button>
                      ) : (
                        <div
                          className={[
                            "diagnostic-item comp-diag-item",
                            isWarning ? "is-warning" : "is-error",
                          ].join(" ")}
                        >
                          {inner}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          <div className="comp-tabs-bar">
            <div
              className="segmented comp-tabs"
              role="tablist"
              aria-label="Artefacts de compilation"
            >
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "code"}
                className={
                  activeTab === "code"
                    ? "segmented-item is-active"
                    : "segmented-item"
                }
                onClick={() => selectTab("code")}
              >
                SQL &amp; DSL
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "tokens"}
                className={
                  activeTab === "tokens"
                    ? "segmented-item is-active"
                    : "segmented-item"
                }
                onClick={() => selectTab("tokens")}
              >
                Tokens
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "ast"}
                className={
                  activeTab === "ast"
                    ? "segmented-item is-active"
                    : "segmented-item"
                }
                onClick={() => selectTab("ast")}
              >
                AST
              </button>
            </div>
          </div>

          <div ref={bodyScrollRef} className="pane-scroll comp-body">
            {activeTab === "code" ? (
              <div className="comp-code-stack">
                <section className="code-panel" aria-label="Script DSL">
                  <div className="code-panel-header">
                    <span className="code-panel-title">DSL</span>
                    {dslSource && <CopyButton text={dslSource} />}
                  </div>

                  {dslSource ? (
                    <div
                      className="comp-code-scroll"
                      role="region"
                      aria-label="Code DSL"
                    >
                      {dslLines.map((line, idx) => {
                        const lineNumber = idx + 1;
                        const severity = lineSeverityMap.get(lineNumber);
                        const isFocused = focusedLine === lineNumber;

                        return (
                          <div
                            key={lineNumber}
                            data-dsl-line={lineNumber}
                            className={[
                              "comp-code-line",
                              severity === "error" ? "is-error-line" : "",
                              severity === "warning" ? "is-warning-line" : "",
                              isFocused ? "is-focused-line" : "",
                            ]
                              .filter(Boolean)
                              .join(" ")}
                          >
                            <span className="comp-code-ln" aria-hidden="true">
                              {lineNumber}
                            </span>
                            <span className="comp-code-text">
                              {highlightLine(line, "dsl")}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="comp-empty-inline">Aucun script DSL</div>
                  )}
                </section>

                <section className="code-panel" aria-label="Requête SQL">
                  <div className="code-panel-header">
                    <span className="code-panel-title">SQL</span>
                    {sqlSource && <CopyButton text={sqlSource} />}
                  </div>

                  {sqlSource ? (
                    <div
                      className="comp-code-scroll"
                      role="region"
                      aria-label="Code SQL"
                    >
                      {sqlLines.map((line, idx) => (
                        <div key={idx + 1} className="comp-code-line">
                          <span className="comp-code-ln" aria-hidden="true">
                            {idx + 1}
                          </span>
                          <span className="comp-code-text">
                            {highlightLine(line, "sql")}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="comp-empty-inline">Aucun SQL généré</div>
                  )}
                </section>
              </div>
            ) : activeTab === "tokens" ? (
              hasTokens ? (
                <div className="token-list">
                  {tokens.map((token, idx) => (
                    <span key={`${token}-${idx}`} className="token-chip">
                      {token}
                    </span>
                  ))}
                </div>
              ) : (
                <div className="comp-empty-inline" role="status">
                  Aucun token retourné
                </div>
              )
            ) : hasAst ? (
              <section className="code-panel" aria-label="AST JSON">
                <div className="code-panel-header">
                  <span className="code-panel-title">AST</span>
                  <CopyButton text={formattedAst} />
                </div>
                <pre className="comp-ast-pre">
                  <code>{formattedAst}</code>
                </pre>
              </section>
            ) : (
              <div className="comp-empty-inline" role="status">
                Aucun AST retourné
              </div>
            )}
          </div>
        </>
      )}
    </aside>
  );
}
