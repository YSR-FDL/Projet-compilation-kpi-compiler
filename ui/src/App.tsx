import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ask,
  getHealth,
  getValidations,
  resetAllValidations,
  resetValidation,
  saveValidation,
  type ValidationState,
} from "./api/client";
import type { ApiConnectionStatus } from "./components/AppShell";
import AlertCard from "./components/AlertCard";
import AppShell from "./components/AppShell";
import CompilationView from "./components/CompilationView";
import HistoryView from "./components/HistoryView";
import KpiView from "./components/KpiView";
import QuestionForm from "./components/QuestionForm";
import SchemaView from "./components/SchemaView";
import SkeletonLoader from "./components/SkeletonLoader";
import SplitResizer from "./components/SplitResizer";
import ValidationView from "./components/ValidationView";
import "./components/UiverseElements.css";
import { useLocalStorage } from "./hooks/useLocalStorage";
import { useTheme } from "./hooks/useTheme";
import { useUrlParam } from "./hooks/useUrlParam";
import type {
  AskResult,
  HealthStatus,
  HistoryEntry,
  SemanticModel,
  ValidationMap,
  ValidationOverride,
  ValidationStatus,
  ViewId,
} from "./types/ui";
import { DIALECT_LABELS, PHASE_LABELS } from "./utils/labels";

const VALID_VIEWS = new Set<string>(["ask", "schema", "validation", "history"]);
function isViewId(raw: string): raw is ViewId {
  return VALID_VIEWS.has(raw);
}

const HISTORY_STORAGE_KEY = "kpi-compiler.history.v1";
const BG_PAUSED_STORAGE_KEY = "kpi-compiler.bg-paused.v1";
const MAX_HISTORY_ENTRIES = 50;

function isHistoryEntryArray(value: unknown): value is HistoryEntry[] {
  return (
    Array.isArray(value) &&
    value.every(
      (item) =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as HistoryEntry).id === "string" &&
        typeof (item as HistoryEntry).question === "string" &&
        typeof (item as HistoryEntry).timestamp === "string" &&
        typeof (item as HistoryEntry).result === "object" &&
        (item as HistoryEntry).result !== null,
    )
  );
}

/** Indexe les décisions du serveur par cible ("emp" ou "emp.sal"). */
function toValidationMap(
  decisions: ValidationState["decisions"],
): ValidationMap {
  return Object.fromEntries(
    decisions.map((d) => [
      d.target,
      {
        meaning: d.meaning,
        role: d.role ?? undefined,
        synonyms: d.synonyms,
        status: d.status === "corrected" ? "corrected" : "validated",
        updatedAt: d.updated_at,
      },
    ]),
  );
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

const API_UNREACHABLE_MESSAGE =
  "L'API est injoignable. Vérifiez que le serveur est démarré, puis réessayez.";
const API_INTERNAL_ERROR_MESSAGE =
  "L'API a rencontré une erreur interne en traitant la demande. Consultez les journaux du serveur, puis réessayez.";

/** fetch() rejette avec un TypeError quand aucune réponse lisible n'est reçue. */
function isNetworkError(err: unknown): boolean {
  return err instanceof TypeError;
}

function describeError(err: unknown, fallback: string): string {
  if (isNetworkError(err)) {
    return API_UNREACHABLE_MESSAGE;
  }
  return err instanceof Error ? err.message : fallback;
}

function createEntryId(): string {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function getEffectiveValidationStatus(
  key: string,
  itemStatus: ValidationStatus | null | undefined,
  confidence: number,
  threshold: number,
  validations: ValidationMap,
): ValidationStatus {
  const override = validations[key];
  if (override) {
    return override.status;
  }
  if (itemStatus) {
    return itemStatus;
  }
  return confidence < threshold ? "pending" : "auto";
}

function countPendingValidations(
  semantic: SemanticModel | null,
  validations: ValidationMap,
): number {
  if (!semantic) {
    return 0;
  }
  let pending = 0;
  const threshold = semantic.threshold;

  for (const table of semantic.tables) {
    if (
      getEffectiveValidationStatus(
        table.table,
        table.status,
        table.confidence,
        threshold,
        validations,
      ) === "pending"
    ) {
      pending += 1;
    }

    for (const col of table.columns) {
      const key = `${table.table}.${col.column}`;
      if (
        getEffectiveValidationStatus(
          key,
          col.status,
          col.confidence,
          threshold,
          validations,
        ) === "pending"
      ) {
        pending += 1;
      }
    }
  }

  return pending;
}

export default function App() {
  const { theme, toggleTheme } = useTheme();
  const [bgPaused, setBgPaused] = useLocalStorage<boolean>(
    BG_PAUSED_STORAGE_KEY,
    false,
    isBoolean,
  );
  const [history, setHistory] = useLocalStorage<HistoryEntry[]>(
    HISTORY_STORAGE_KEY,
    [],
    isHistoryEntryArray,
  );
  const [validations, setValidations] = useState<ValidationMap>({});
  const [validationError, setValidationError] = useState<string | null>(null);

  const [activeView, setActiveView] = useUrlParam<ViewId>("view", "ask", {
    validate: isViewId,
    historyMode: "push",
  });
  const [question, setQuestion] = useState<string>("");
  const [askLoading, setAskLoading] = useState<boolean>(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [activeResult, setActiveResult] = useState<AskResult | null>(null);
  const [activeEntryId, setActiveEntryId] = useState<string | null>(null);
  const [compilationOpen, setCompilationOpen] = useState<boolean>(false);
  const [drawerWidth, setDrawerWidth] = useState<number>(420);
  const [kpiMaximized, setKpiMaximized] = useState<boolean>(false);

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthChecking, setHealthChecking] = useState<boolean>(true);
  const [healthFailed, setHealthFailed] = useState<boolean>(false);

  const [semantic, setSemantic] = useState<SemanticModel | null>(null);
  const [semanticLoading, setSemanticLoading] = useState<boolean>(true);
  const [semanticError, setSemanticError] = useState<string | null>(null);

  const [validationTableFilter, setValidationTableFilter] = useUrlParam<
    string | null
  >("vtable", null);

  /** Le serveur est la seule source de vérité : on remplace tout d'un coup. */
  const applyValidationState = useCallback((state: ValidationState) => {
    setSemantic(state.semantic);
    setValidations(toValidationMap(state.decisions));
  }, []);

  const fetchBackendData = useCallback(async () => {
    setHealthChecking(true);
    setSemanticLoading(true);
    setSemanticError(null);

    const [healthOutcome, semanticOutcome] = await Promise.allSettled([
      getHealth(),
      getValidations(),
    ]);

    if (healthOutcome.status === "fulfilled") {
      setHealth(healthOutcome.value);
      setHealthFailed(false);
    } else {
      setHealth(null);
      setHealthFailed(true);
    }
    setHealthChecking(false);

    if (semanticOutcome.status === "fulfilled") {
      applyValidationState(semanticOutcome.value);
      setSemanticError(null);
    } else {
      setSemanticError(
        describeError(
          semanticOutcome.reason,
          "Impossible de charger le modèle sémantique.",
        ),
      );
    }
    setSemanticLoading(false);
  }, [applyValidationState]);

  useEffect(() => {
    let cancelled = false;

    const loadInitial = async () => {
      const [healthOutcome, semanticOutcome] = await Promise.allSettled([
        getHealth(),
        getValidations(),
      ]);

      if (cancelled) {
        return;
      }

      if (healthOutcome.status === "fulfilled") {
        setHealth(healthOutcome.value);
        setHealthFailed(false);
      } else {
        setHealth(null);
        setHealthFailed(true);
      }
      setHealthChecking(false);

      if (semanticOutcome.status === "fulfilled") {
        applyValidationState(semanticOutcome.value);
        setSemanticError(null);
      } else {
        setSemanticError(
          describeError(
          semanticOutcome.reason,
          "Impossible de charger le modèle sémantique.",
        ),
        );
      }
      setSemanticLoading(false);
    };

    void loadInitial();

    return () => {
      cancelled = true;
    };
  }, [applyValidationState]);

  const handleAsk = useCallback(
    async (rawQuestion: string) => {
      const trimmed = rawQuestion.trim();
      if (!trimmed) {
        return;
      }

      setActiveView("ask");
      setQuestion(trimmed);
      setAskLoading(true);
      setAskError(null);

      try {
        const result = await ask(trimmed);
        const entry: HistoryEntry = {
          id: createEntryId(),
          question: result.question || trimmed,
          timestamp: new Date().toISOString(),
          result,
          status: result.kpi ? "success" : "error",
        };
        setHistory((prev) => [entry, ...prev].slice(0, MAX_HISTORY_ENTRIES));
        setActiveEntryId(entry.id);
        setActiveResult(result);
        if (!result.kpi) {
          setCompilationOpen(true);
        }
        if (healthFailed) {
          void fetchBackendData();
        }
      } catch (err) {
        let message = describeError(
          err,
          "Erreur inconnue lors de l'appel à l'API.",
        );
        if (isNetworkError(err)) {
          // Une erreur 500 sans en-têtes CORS ressemble à une panne réseau :
          // /health permet de distinguer les deux et de mettre le badge à jour.
          try {
            setHealth(await getHealth());
            setHealthFailed(false);
            message = API_INTERNAL_ERROR_MESSAGE;
          } catch {
            setHealth(null);
            setHealthFailed(true);
          }
        }
        // L'ancien graphique ne répond pas à cette question.
        setActiveResult(null);
        setActiveEntryId(null);
        setAskError(message);
      } finally {
        setAskLoading(false);
      }
    },
    [fetchBackendData, healthFailed, setActiveView, setHistory],
  );

  const handleOpenEntry = useCallback(
    (entry: HistoryEntry, openCompilation?: boolean) => {
      setActiveEntryId(entry.id);
      setActiveResult(entry.result);
      setQuestion(entry.question);
      setAskError(null);
      setActiveView("ask");
      setCompilationOpen(openCompilation ? true : !entry.result.kpi);
    },
    [setActiveView],
  );

  const handleRerunQuestion = useCallback(
    (q: string) => {
      void handleAsk(q);
    },
    [handleAsk],
  );

  const handleDeleteEntry = useCallback(
    (id: string) => {
      setHistory((prev) => prev.filter((item) => item.id !== id));
      setActiveEntryId((current) => (current === id ? null : current));
    },
    [setHistory],
  );

  const handleClearHistory = useCallback(() => {
    setHistory([]);
    setActiveEntryId(null);
  }, [setHistory]);

  const runValidation = useCallback(
    async (action: () => Promise<ValidationState>) => {
      setValidationError(null);
      try {
        applyValidationState(await action());
      } catch (err) {
        setValidationError(
          describeError(err, "La décision n'a pas pu être enregistrée."),
        );
      }
    },
    [applyValidationState],
  );

  const handleSaveOverride = useCallback(
    (key: string, override: ValidationOverride) => {
      void runValidation(() =>
        saveValidation({
          target: key,
          meaning: override.meaning,
          role: override.role,
          synonyms: override.synonyms,
        }),
      );
    },
    [runValidation],
  );

  const handleResetOverride = useCallback(
    (key: string) => {
      void runValidation(() => resetValidation(key));
    },
    [runValidation],
  );

  const handleResetAllOverrides = useCallback(() => {
    void runValidation(resetAllValidations);
  }, [runValidation]);

  const handleCloseResult = useCallback(() => {
    setActiveResult(null);
    setActiveEntryId(null);
    setAskError(null);
    setCompilationOpen(false);
    setKpiMaximized(false);
  }, []);

  const handleGoToValidation = useCallback(
    (tableName?: string) => {
      setValidationTableFilter(tableName ?? null);
      setActiveView("validation");
    },
    [setActiveView, setValidationTableFilter],
  );

  const handleClearTableFilter = useCallback(() => {
    setValidationTableFilter(null);
  }, [setValidationTableFilter]);

  const apiStatus: ApiConnectionStatus = useMemo(() => {
    if (healthChecking && !health) {
      return "checking";
    }
    if (health) {
      if (health.mocked_modules.length > 0) {
        return "mocked";
      }
      return health.llm_ready === false ? "no-llm" : "online";
    }
    return "offline";
  }, [health, healthChecking]);

  const pendingValidationCount = useMemo(
    () => countPendingValidations(semantic, validations),
    [semantic, validations],
  );

  const databaseName = semantic?.mld.database ?? null;
  const databaseDialect = semantic
    ? (DIALECT_LABELS[semantic.mld.db_type] ?? semantic.mld.db_type)
    : null;

  const compilationErrors = useMemo(
    () =>
      activeResult?.compilation.messages.filter(
        (m) => m.severity === "error",
      ) ?? [],
    [activeResult],
  );

  const compilationHasError = Boolean(
    activeResult && (!activeResult.kpi || compilationErrors.length > 0),
  );

  const isHomeEmpty = !activeResult && !askLoading && !askError;
  const showCompilationDrawer = Boolean(
    compilationOpen && activeResult && !kpiMaximized,
  );

  return (
    <AppShell
      activeView={activeView}
      onSelectView={setActiveView}
      theme={theme}
      onToggleTheme={toggleTheme}
      bgPaused={bgPaused}
      onToggleBgPaused={() => setBgPaused((prev) => !prev)}
      apiStatus={apiStatus}
      mockedModules={health?.mocked_modules}
      onRetryConnection={() => {
        void fetchBackendData();
      }}
      pendingValidationCount={pendingValidationCount}
      databaseName={databaseName}
      databaseDialect={databaseDialect}
    >
      {activeView === "ask" && healthFailed && !askError ? (
        <AlertCard
          variant="error"
          title="Connexion impossible"
          action={
            <button
              type="button"
              className="btn btn-sm btn-secondary"
              onClick={() => void fetchBackendData()}
              disabled={healthChecking}
            >
              {healthChecking ? "Connexion…" : "Réessayer"}
            </button>
          }
        >
          {API_UNREACHABLE_MESSAGE}
        </AlertCard>
      ) : null}

      {activeView === "ask" ? (
        isHomeEmpty ? (
          <QuestionForm
            value={question}
            onChange={setQuestion}
            onSubmit={handleAsk}
            loading={askLoading}
            centered
          />
        ) : (
          <>
            <QuestionForm
              value={question}
              onChange={setQuestion}
              onSubmit={handleAsk}
              loading={askLoading}
              centered={false}
            />

            <div
              className={`home-workspace${
                showCompilationDrawer ? " split-pane-resizable" : ""
              }`}
              style={
                showCompilationDrawer
                  ? {
                      gridTemplateColumns: `minmax(0, 1fr) 18px ${drawerWidth}px`,
                    }
                  : undefined
              }
            >
              <div className="home-stage">
                {askError ? (
                  <AlertCard
                    variant="error"
                    title="Impossible d'exécuter la question"
                    action={
                      <>
                        {question.trim().length >= 3 ? (
                          <button
                            type="button"
                            className="btn btn-sm btn-secondary"
                            onClick={() => void handleAsk(question)}
                            disabled={askLoading}
                          >
                            Réessayer
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="text-btn"
                          onClick={handleCloseResult}
                        >
                          Fermer
                        </button>
                      </>
                    }
                  >
                    {askError}
                  </AlertCard>
                ) : null}

                {askLoading ? (
                  <div
                    className="pane-card kpi-card"
                    aria-busy="true"
                    aria-live="polite"
                  >
                    <div className="kpi-body stack">
                      <SkeletonLoader ariaLabel="Compilation et exécution en cours" />
                      <SkeletonLoader ariaLabel="Chargement des données" />
                    </div>
                  </div>
                ) : null}

                {!askLoading && activeResult ? (
                  activeResult.kpi ? (
                    <KpiView
                      kpi={activeResult.kpi}
                      compilationOpen={compilationOpen}
                      compilationHasError={compilationHasError}
                      onToggleCompilation={() => {
                        setKpiMaximized(false);
                        setCompilationOpen((prev) => !prev);
                      }}
                      onClose={handleCloseResult}
                      maximized={kpiMaximized}
                      onToggleMaximized={() =>
                        setKpiMaximized((prev) => !prev)
                      }
                    />
                  ) : (
                    <AlertCard
                      variant="error"
                      title={`Échec de compilation (${
                        compilationErrors.length > 0
                          ? `${compilationErrors.length} erreur${
                              compilationErrors.length > 1 ? "s" : ""
                            }`
                          : "aucun KPI généré"
                      })`}
                      action={
                        <>
                          {!showCompilationDrawer ? (
                            <button
                              type="button"
                              className="btn btn-sm btn-secondary"
                              onClick={() => {
                                setKpiMaximized(false);
                                setCompilationOpen(true);
                              }}
                            >
                              Afficher la compilation
                            </button>
                          ) : null}
                          <button
                            type="button"
                            className="text-btn"
                            onClick={handleCloseResult}
                          >
                            Fermer
                          </button>
                        </>
                      }
                    >
                      {compilationErrors[0]
                        ? `${
                            PHASE_LABELS[compilationErrors[0].phase] ??
                            compilationErrors[0].phase
                          }${
                            compilationErrors[0].line != null
                              ? `, ligne ${compilationErrors[0].line}`
                              : ""
                          } : ${compilationErrors[0].message}`
                        : "Le script DSL généré n'a pas pu être compilé en requête SQL exécutable."}
                    </AlertCard>
                  )
                ) : null}
              </div>

              {showCompilationDrawer ? (
                <SplitResizer
                  value={drawerWidth}
                  min={280}
                  max={640}
                  defaultValue={420}
                  direction="right"
                  ariaLabel="Redimensionner le panneau Compilation"
                  onChange={setDrawerWidth}
                />
              ) : null}

              <CompilationView
                result={activeResult}
                open={showCompilationDrawer}
                onClose={() => setCompilationOpen(false)}
              />
            </div>
          </>
        )
      ) : null}

      {activeView === "schema" ? (
        <SchemaView
          semantic={semantic}
          validations={validations}
          loading={semanticLoading}
          error={semanticError}
          onRetry={() => {
            void fetchBackendData();
          }}
          onGoToValidation={handleGoToValidation}
        />
      ) : null}

      {activeView === "validation" && validationError ? (
        <AlertCard variant="error" title="Décision non enregistrée">
          {validationError}
        </AlertCard>
      ) : null}

      {activeView === "validation" ? (
        <ValidationView
          semantic={semantic}
          validations={validations}
          loading={semanticLoading}
          error={semanticError}
          onRetry={() => {
            void fetchBackendData();
          }}
          onSaveOverride={handleSaveOverride}
          onResetOverride={handleResetOverride}
          onResetAll={handleResetAllOverrides}
          initialTableFilter={validationTableFilter}
          onClearTableFilter={handleClearTableFilter}
        />
      ) : null}

      {activeView === "history" ? (
        <HistoryView
          entries={history}
          activeEntryId={activeEntryId}
          onOpenEntry={handleOpenEntry}
          onRerunQuestion={handleRerunQuestion}
          onDeleteEntry={handleDeleteEntry}
          onClearAll={handleClearHistory}
        />
      ) : null}
    </AppShell>
  );
}
