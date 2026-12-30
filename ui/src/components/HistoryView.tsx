import { useMemo, useState } from "react";
import { useUrlParam } from "../hooks/useUrlParam";
import type { HistoryEntry, KpiResult } from "../types/ui";
import SegmentedTabs from "./SegmentedTabs";
import ShredButton from "./ShredButton";
import "./DataViews.css";

const HISTORY_PAGE_SIZE = 10;

const VALID_HISTORY_STATUS = new Set<string>(["all", "success", "error"]);

function isHistoryStatusFilter(raw: string): raw is StatusFilter {
  return VALID_HISTORY_STATUS.has(raw);
}

export type HistoryViewProps = {
  entries: HistoryEntry[];
  activeEntryId: string | null;
  onOpenEntry: (entry: HistoryEntry, openCompilation?: boolean) => void;
  onRerunQuestion: (question: string) => void;
  onDeleteEntry: (id: string) => void;
  onClearAll: () => void;
};

type StatusFilter = "all" | "success" | "error";

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

const NUMBER_FORMATTER = new Intl.NumberFormat("fr-FR", {
  maximumFractionDigits: 2,
});

function formatShortTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return DATE_TIME_FORMATTER.format(date);
}

function toSingleLine(code: string | null | undefined): string {
  if (!code) return "";
  return code.replace(/\s+/g, " ").trim();
}

function formatKpiPreview(kpi: KpiResult): string {
  if (
    kpi.chart === "number" &&
    kpi.rows.length > 0 &&
    kpi.rows[0].length > 0
  ) {
    const raw = kpi.rows[0][0];
    if (typeof raw === "number" && Number.isFinite(raw)) {
      return NUMBER_FORMATTER.format(raw);
    }
    if (typeof raw === "string" && raw.trim() !== "") {
      const asNum = Number(raw);
      if (Number.isFinite(asNum)) {
        return NUMBER_FORMATTER.format(asNum);
      }
      return raw;
    }
    if (typeof raw === "boolean") {
      return raw ? "Oui" : "Non";
    }
  }
  const rows = kpi.rows.length;
  return `${rows} ${rows > 1 ? "lignes" : "ligne"}`;
}

export default function HistoryView({
  entries,
  activeEntryId,
  onOpenEntry,
  onRerunQuestion,
  onDeleteEntry,
  onClearAll,
}: HistoryViewProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useUrlParam<StatusFilter>(
    "hstatus",
    "all",
    { validate: isHistoryStatusFilter },
  );
  const [confirmClearAll, setConfirmClearAll] = useState(false);
  const [minimized, setMinimized] = useState(false);
  const [visibleSliceState, setVisibleSliceState] = useState<{
    filterKey: string;
    count: number;
  }>({ filterKey: "", count: HISTORY_PAGE_SIZE });

  const counts = useMemo(() => {
    let success = 0;
    let error = 0;
    for (const entry of entries) {
      if (entry.status === "success") success += 1;
      else error += 1;
    }
    return { all: entries.length, success, error };
  }, [entries]);

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const filteredEntries = useMemo(() => {
    return entries.filter((entry) => {
      if (statusFilter !== "all" && entry.status !== statusFilter) {
        return false;
      }
      if (!normalizedQuery) return true;

      const sql = entry.result.compilation.sql ?? entry.result.kpi?.sql ?? "";
      const dsl = entry.result.script || entry.result.compilation.script || "";
      const kpiTitle = entry.result.kpi?.title ?? "";

      return (
        entry.question.toLowerCase().includes(normalizedQuery) ||
        kpiTitle.toLowerCase().includes(normalizedQuery) ||
        sql.toLowerCase().includes(normalizedQuery) ||
        dsl.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [entries, statusFilter, normalizedQuery]);

  const filterKey = `${statusFilter}::${normalizedQuery}`;
  const visibleLimit =
    visibleSliceState.filterKey === filterKey
      ? visibleSliceState.count
      : HISTORY_PAGE_SIZE;
  const displayedEntries = useMemo(
    () => filteredEntries.slice(0, visibleLimit),
    [filteredEntries, visibleLimit],
  );
  const remainingCount = filteredEntries.length - displayedEntries.length;

  const handleConfirmClearAll = () => {
    onClearAll();
    setConfirmClearAll(false);
    setSearchQuery("");
    setStatusFilter("all");
  };

  return (
    <section className="view-stage" aria-label="Historique des requêtes">
      {/* Compact Single Toolbar */}
      <div className="toolbar-row">
        <div className={`dv-search${searchQuery ? " has-value" : ""}`}>
          <input
            type="search"
            className="input dv-search-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Rechercher…"
            aria-label="Rechercher dans l'historique"
          />
          {searchQuery && (
            <button
              type="button"
              className="dv-search-clear"
              onClick={() => setSearchQuery("")}
              aria-label="Effacer la recherche"
            >
              ×
            </button>
          )}
        </div>

        <SegmentedTabs<StatusFilter>
          ariaLabel="Filtrer par statut"
          value={statusFilter}
          onChange={setStatusFilter}
          options={[
            { value: "all", label: "Tous", count: counts.all },
            { value: "success", label: "Succès", count: counts.success },
            { value: "error", label: "Erreurs", count: counts.error },
          ]}
        />

        {entries.length > 0 && (
          <div className="dv-toolbar-spacer">
            {!confirmClearAll ? (
              <ShredButton onClick={() => setConfirmClearAll(true)}>
                Vider
              </ShredButton>
            ) : (
              <div
                className="dv-confirm-inline"
                role="alertdialog"
                aria-label="Confirmer la suppression de l'historique"
              >
                <span className="dv-confirm-label">
                  Vider ({entries.length}) ?
                </span>
                <button
                  type="button"
                  className="btn dv-btn-xs btn-danger-solid"
                  onClick={handleConfirmClearAll}
                >
                  Confirmer
                </button>
                <button
                  type="button"
                  className="btn dv-btn-xs btn-ghost"
                  onClick={() => setConfirmClearAll(false)}
                >
                  Annuler
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Main Scrollable Pane */}
      <div
        className={`pane-card${minimized ? " is-minimized" : ""}`}
        style={minimized ? undefined : { flex: 1 }}
      >
        <div className="pane-card-header">
          <span className="section-title">Historique</span>
          <div className="card-window-controls">
            <button
              type="button"
              className="text-btn"
              onClick={() => setMinimized((prev) => !prev)}
              aria-expanded={!minimized}
            >
              {minimized ? "Déplier" : "Réduire"}
            </button>
          </div>
        </div>

        {!minimized &&
          (entries.length === 0 ? (
            <div className="dv-empty-pane">
              <span className="dv-empty-title">Aucun historique</span>
              <span className="dv-empty-sub">
                Posez une question depuis l&apos;Accueil pour la retrouver ici.
              </span>
            </div>
          ) : filteredEntries.length === 0 ? (
            <div className="dv-empty-pane">
              <span className="dv-empty-title">
                Aucune requête ne correspond aux filtres.
              </span>
              <button
                type="button"
                className="btn btn-sm btn-secondary"
                onClick={() => {
                  setSearchQuery("");
                  setStatusFilter("all");
                }}
              >
                Réinitialiser les filtres
              </button>
            </div>
          ) : (
            <div className="pane-scroll dv-hist-list" role="list">
              {displayedEntries.map((entry) => {
                const isActive = entry.id === activeEntryId;
                const kpi = entry.result.kpi ?? null;
                const isSuccess = entry.status === "success";
                const messages = entry.result.compilation.messages ?? [];
                const firstError =
                  messages.find((m) => m.severity === "error") ?? messages[0];

                const sqlPreview = toSingleLine(
                  entry.result.compilation.sql ?? kpi?.sql,
                );
                const dslPreview = toSingleLine(
                  entry.result.script || entry.result.compilation.script,
                );
                const previewTag = sqlPreview ? "SQL" : "DSL";
                const previewText = sqlPreview || dslPreview;

                return (
                  <article
                    key={entry.id}
                    role="listitem"
                    className={`dv-hist-row${isActive ? " is-active" : ""}`}
                  >
                    <div className="dv-hist-main">
                      <div className="dv-hist-top">
                        {!isSuccess && (
                          <span className="badge badge-danger">Erreur</span>
                        )}
                        <button
                          type="button"
                          className="dv-hist-row-trigger"
                          onClick={() => onOpenEntry(entry, false)}
                          title={entry.question}
                        >
                          {entry.question}
                        </button>
                        {kpi ? (
                          <span className="dv-hist-metric">
                            {formatKpiPreview(kpi)}
                          </span>
                        ) : firstError ? (
                          <span
                            className="dv-hist-err"
                            title={firstError.message}
                          >
                            {firstError.message}
                          </span>
                        ) : null}
                      </div>

                      <div className="dv-hist-sub">
                        <time
                          className="dv-hist-time"
                          dateTime={entry.timestamp}
                        >
                          {formatShortTime(entry.timestamp)}
                        </time>
                        {previewText && (
                          <>
                            <span className="dv-hist-code-tag">
                              {previewTag}
                            </span>
                            <span className="dv-hist-code" title={previewText}>
                              {previewText}
                            </span>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="dv-hist-actions">
                      <button
                        type="button"
                        className="text-btn"
                        onClick={() => onOpenEntry(entry, true)}
                      >
                        Compilation
                      </button>
                      <button
                        type="button"
                        className="text-btn"
                        onClick={() => onRerunQuestion(entry.question)}
                      >
                        Relancer
                      </button>
                      <button
                        type="button"
                        className="text-btn dv-hist-del-btn"
                        onClick={() => onDeleteEntry(entry.id)}
                        aria-label={`Supprimer « ${entry.question} »`}
                      >
                        Supprimer
                      </button>
                      <span className="dv-hist-chevron" aria-hidden="true">
                        ›
                      </span>
                    </div>
                  </article>
                );
              })}
              {remainingCount > 0 && (
                <div className="list-show-more">
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() =>
                      setVisibleSliceState({
                        filterKey,
                        count: visibleLimit + HISTORY_PAGE_SIZE,
                      })
                    }
                  >
                    Afficher plus ({remainingCount}{" "}
                    {remainingCount > 1 ? "restantes" : "restante"})
                  </button>
                </div>
              )}
            </div>
          ))}
      </div>
    </section>
  );
}
