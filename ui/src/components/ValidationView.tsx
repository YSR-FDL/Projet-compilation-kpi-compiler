import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type MouseEvent,
} from "react";
import { useUrlParam } from "../hooks/useUrlParam";
import type {
  Column,
  ColumnRole,
  ForeignKey,
  SemanticModel,
  Table,
  ValidationMap,
  ValidationOverride,
  ValidationStatus,
} from "../types/ui";
import AlertCard from "./AlertCard";
import SegmentedTabs from "./SegmentedTabs";
import ShredButton from "./ShredButton";
import SkeletonLoader from "./SkeletonLoader";
import SplitResizer from "./SplitResizer";
import "./DataViews.css";

const LIST_PAGE_SIZE = 10;

const VALID_STATUS_FILTERS = new Set<string>([
  "pending",
  "all",
  "reviewed",
  "auto",
]);

function isStatusFilter(raw: string): raw is StatusFilter {
  return VALID_STATUS_FILTERS.has(raw);
}

export type ValidationViewProps = {
  semantic: SemanticModel | null;
  validations: ValidationMap;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onSaveOverride: (key: string, override: ValidationOverride) => void;
  onResetOverride: (key: string) => void;
  onResetAll: () => void;
  initialTableFilter?: string | null;
  onClearTableFilter?: () => void;
};

type StatusFilter = "pending" | "all" | "reviewed" | "auto";

interface ReviewItem {
  key: string;
  scope: "table" | "column";
  tableName: string;
  columnName?: string;
  identifier: string;
  meaning: string;
  role?: ColumnRole;
  synonyms: string[];
  confidence: number;
  status: ValidationStatus;
  hasOverride: boolean;
  updatedAt?: string;
  sqlType?: string;
  normalizedType?: string;
  isPrimaryKey?: boolean;
  foreignKeys?: ForeignKey[];
  nullable?: boolean;
  columnCount?: number;
}

const ROLE_OPTIONS: { value: ColumnRole; label: string }[] = [
  { value: "measure", label: "Mesure" },
  { value: "dimension", label: "Dimension" },
  { value: "temporal", label: "Temporel" },
  { value: "identifier", label: "Identifiant" },
  { value: "descriptive", label: "Descriptif" },
];

const ROLE_LABELS: Record<ColumnRole, string> = {
  measure: "Mesure",
  dimension: "Dimension",
  temporal: "Temporel",
  identifier: "Identifiant",
  descriptive: "Descriptif",
};

const STATUS_META: Record<
  ValidationStatus,
  { label: string; badgeClass: string; dotClass: string; order: number }
> = {
  pending: {
    label: "À valider",
    badgeClass: "badge-warning",
    dotClass: "is-warning",
    order: 0,
  },
  corrected: {
    label: "Corrigé",
    badgeClass: "badge-accent",
    dotClass: "is-accent",
    order: 1,
  },
  validated: {
    label: "Validé",
    badgeClass: "badge-success",
    dotClass: "is-success",
    order: 2,
  },
  auto: {
    label: "Auto",
    badgeClass: "badge-neutral",
    dotClass: "",
    order: 3,
  },
};

function parseSynonyms(raw: string): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const part of raw.split(/[,;]/)) {
    const trimmed = part.trim();
    const norm = trimmed.toLowerCase();
    if (trimmed && !seen.has(norm)) {
      seen.add(norm);
      result.push(trimmed);
    }
  }
  return result;
}

function areSynonymsEqual(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i].toLowerCase() !== b[i].toLowerCase()) return false;
  }
  return true;
}

function confidenceTone(confidence: number, threshold: number): string {
  if (confidence < 0.5) return "is-low";
  if (confidence < threshold) return "is-medium";
  return "is-high";
}

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

interface ValidationEditorPaneProps {
  item: ReviewItem;
  threshold: number;
  minimized: boolean;
  maximized: boolean;
  onToggleMinimized: () => void;
  onToggleMaximized: () => void;
  onSaveAndNext: (item: ReviewItem, override: ValidationOverride) => void;
  onResetOverride: (key: string) => void;
}

function ValidationEditorPane({
  item,
  threshold,
  minimized,
  maximized,
  onToggleMinimized,
  onToggleMaximized,
  onSaveAndNext,
  onResetOverride,
}: ValidationEditorPaneProps) {
  const [draftMeaning, setDraftMeaning] = useState(item.meaning);
  const [draftRole, setDraftRole] = useState<ColumnRole>(
    item.role ?? "descriptive",
  );
  const [draftSynonyms, setDraftSynonyms] = useState(item.synonyms.join(", "));

  const parsedSynonyms = useMemo(
    () => parseSynonyms(draftSynonyms),
    [draftSynonyms],
  );

  const trimmedMeaning = draftMeaning.trim();
  const isModified =
    trimmedMeaning !== item.meaning.trim() ||
    (item.scope === "column" && draftRole !== item.role) ||
    !areSynonymsEqual(parsedSynonyms, item.synonyms);

  const clampedConf = Math.max(0, Math.min(1, item.confidence));
  const pct = Math.round(clampedConf * 100);
  const statusInfo = STATUS_META[item.status];

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!trimmedMeaning) return;

    const override: ValidationOverride = {
      meaning: trimmedMeaning,
      ...(item.scope === "column" ? { role: draftRole } : {}),
      synonyms: parsedSynonyms,
      status: isModified ? "corrected" : "validated",
      updatedAt: new Date().toISOString(),
    };
    onSaveAndNext(item, override);
  };

  return (
    <form className="dv-val-editor-form" onSubmit={handleSubmit}>
      <div className="pane-card-header">
        <div className="dv-val-editor-head-left">
          <span className="dv-val-editor-id">{item.identifier}</span>
          <span className="section-meta">
            {item.scope === "table" ? "Table" : "Colonne"}
          </span>
          {item.scope === "column" && item.sqlType && (
            <span className="section-meta mono">{item.sqlType}</span>
          )}
          {item.scope === "column" && item.isPrimaryKey && (
            <span className="badge badge-warning badge-mono">PK</span>
          )}
          {item.scope === "column" &&
            item.foreignKeys &&
            item.foreignKeys.map((fk, idx) => (
              <span
                key={`${fk.references_table}-${idx}`}
                className="badge badge-accent badge-mono"
              >
                FK → {fk.references_table}
              </span>
            ))}
          {item.scope === "table" && item.columnCount !== undefined && (
            <span className="section-meta">{item.columnCount} col.</span>
          )}
        </div>

        <div className="dv-val-editor-head-right">
          <span
            className={`dv-conf-pill ${confidenceTone(clampedConf, threshold)}`}
            title={`Confiance : ${pct}%`}
          >
            {pct}%
          </span>
          {item.status !== "auto" && (
            <span className={`badge ${statusInfo.badgeClass}`}>
              {statusInfo.label}
            </span>
          )}
          <div className="card-window-controls">
            {!minimized && (
              <button
                type="button"
                className="text-btn"
                onClick={onToggleMaximized}
                aria-pressed={maximized}
              >
                {maximized ? "Normal" : "Agrandir"}
              </button>
            )}
            <button
              type="button"
              className="text-btn"
              onClick={onToggleMinimized}
              aria-expanded={!minimized}
            >
              {minimized ? "Déplier" : "Réduire"}
            </button>
          </div>
        </div>
      </div>

      {!minimized && (
        <>
          <div className="pane-scroll pane-pad dv-val-editor-body">
            <div className="field">
              <label
                className="field-label"
                htmlFor={`val-meaning-${item.key}`}
              >
                Sens métier
              </label>
              <input
                id={`val-meaning-${item.key}`}
                type="text"
                className="input"
                value={draftMeaning}
                onChange={(e) => setDraftMeaning(e.target.value)}
                required
              />
            </div>

            {item.scope === "column" && (
              <div className="field">
                <span className="field-label" id={`val-role-label-${item.key}`}>
                  Rôle
                </span>
                <div
                  className="dv-role-group"
                  role="radiogroup"
                  aria-labelledby={`val-role-label-${item.key}`}
                >
                  {ROLE_OPTIONS.map((opt) => {
                    const active = draftRole === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        className={`dv-role-btn${active ? " is-active" : ""}`}
                        onClick={() => setDraftRole(opt.value)}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="field">
              <label
                className="field-label"
                htmlFor={`val-synonyms-${item.key}`}
              >
                Synonymes
              </label>
              <input
                id={`val-synonyms-${item.key}`}
                type="text"
                className="input"
                value={draftSynonyms}
                onChange={(e) => setDraftSynonyms(e.target.value)}
                placeholder="salaire, rémunération"
              />
            </div>
          </div>

          <div className="pane-card-footer">
            <div className="dv-val-footer-left">
              {item.hasOverride && (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => onResetOverride(item.key)}
                >
                  Réinitialiser
                </button>
              )}
            </div>

            <div className="dv-val-footer-right">
              <button
                type="submit"
                className="btn btn-sm btn-primary"
                disabled={!trimmedMeaning}
              >
                {isModified ? "Enregistrer & suivant" : "Valider & suivant"}
              </button>
            </div>
          </div>
        </>
      )}
    </form>
  );
}

export default function ValidationView({
  semantic,
  validations,
  loading,
  error,
  onRetry,
  onSaveOverride,
  onResetOverride,
  onResetAll,
  initialTableFilter,
  onClearTableFilter,
}: ValidationViewProps) {
  const [statusFilter, setStatusFilter] = useUrlParam<StatusFilter>(
    "vstatus",
    "pending",
    { validate: isStatusFilter },
  );
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [confirmResetAll, setConfirmResetAll] = useState(false);
  const [leftWidth, setLeftWidth] = useState<number>(400);
  const [editorMinimized, setEditorMinimized] = useState(false);
  const [editorMaximized, setEditorMaximized] = useState(false);
  const [visibleSliceState, setVisibleSliceState] = useState<{
    filterKey: string;
    count: number;
  }>({ filterKey: "", count: LIST_PAGE_SIZE });

  const rowRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  const threshold = semantic?.threshold ?? 0.7;
  const overrideCount = Object.keys(validations).length;

  const allItems = useMemo(() => {
    if (!semantic) return [] as ReviewItem[];

    const mldTableMap = new Map<string, Table>();
    for (const t of semantic.mld.tables) {
      mldTableMap.set(t.name, t);
    }

    const items: ReviewItem[] = [];

    for (const tSem of semantic.tables) {
      const mldTable = mldTableMap.get(tSem.table);
      const colMap = new Map<string, Column>();
      const pkSet = new Set(mldTable?.primary_key ?? []);
      if (mldTable) {
        for (const c of mldTable.columns) {
          colMap.set(c.name, c);
        }
      }

      const tKey = tSem.table;
      const tOverride = validations[tKey];
      const tStatus: ValidationStatus = tOverride
        ? tOverride.status
        : (tSem.status ??
          (tSem.confidence < semantic.threshold ? "pending" : "auto"));

      items.push({
        key: tKey,
        scope: "table",
        tableName: tSem.table,
        identifier: tSem.table,
        meaning: tOverride ? tOverride.meaning : tSem.meaning,
        synonyms: tOverride ? tOverride.synonyms : tSem.synonyms,
        confidence: tSem.confidence,
        status: tStatus,
        hasOverride: Boolean(tOverride),
        updatedAt: tOverride?.updatedAt,
        columnCount: mldTable?.columns.length ?? tSem.columns.length,
      });

      for (const cSem of tSem.columns) {
        const cKey = `${tSem.table}.${cSem.column}`;
        const cOverride = validations[cKey];
        const mldCol = colMap.get(cSem.column);
        const cStatus: ValidationStatus = cOverride
          ? cOverride.status
          : (cSem.status ??
            (cSem.confidence < semantic.threshold ? "pending" : "auto"));
        const colFks =
          mldTable?.foreign_keys.filter((fk) =>
            fk.columns.includes(cSem.column),
          ) ?? [];

        items.push({
          key: cKey,
          scope: "column",
          tableName: tSem.table,
          columnName: cSem.column,
          identifier: cKey,
          meaning: cOverride ? cOverride.meaning : cSem.meaning,
          role: cOverride?.role ?? cSem.role,
          synonyms: cOverride ? cOverride.synonyms : cSem.synonyms,
          confidence: cSem.confidence,
          status: cStatus,
          hasOverride: Boolean(cOverride),
          updatedAt: cOverride?.updatedAt,
          sqlType: mldCol?.original_type,
          normalizedType: mldCol?.normalized_type,
          isPrimaryKey: mldCol
            ? mldCol.primary_key || pkSet.has(mldCol.name)
            : false,
          foreignKeys: colFks,
          nullable: mldCol?.nullable,
        });
      }
    }

    items.sort((a, b) => {
      const orderDiff =
        STATUS_META[a.status].order - STATUS_META[b.status].order;
      if (orderDiff !== 0) return orderDiff;
      if (a.confidence !== b.confidence) return a.confidence - b.confidence;
      return a.identifier.localeCompare(b.identifier, "fr");
    });

    return items;
  }, [semantic, validations]);

  const tableScopedItems = useMemo(() => {
    if (!initialTableFilter) return allItems;
    return allItems.filter((item) => item.tableName === initialTableFilter);
  }, [allItems, initialTableFilter]);

  const tabCounts = useMemo(() => {
    let pending = 0;
    let reviewed = 0;
    let auto = 0;
    for (const item of tableScopedItems) {
      if (item.status === "pending") pending += 1;
      else if (item.status === "validated" || item.status === "corrected")
        reviewed += 1;
      else auto += 1;
    }
    return {
      pending,
      all: tableScopedItems.length,
      reviewed,
      auto,
    };
  }, [tableScopedItems]);

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const visibleItems = useMemo(() => {
    return tableScopedItems.filter((item) => {
      if (statusFilter === "pending" && item.status !== "pending") return false;
      if (
        statusFilter === "reviewed" &&
        item.status !== "validated" &&
        item.status !== "corrected"
      ) {
        return false;
      }
      if (statusFilter === "auto" && item.status !== "auto") return false;

      if (!normalizedQuery) return true;
      const haystacks = [
        item.identifier,
        item.tableName,
        item.meaning,
        item.sqlType ?? "",
        item.role ? ROLE_LABELS[item.role] : "",
        ...item.synonyms,
      ];
      return haystacks.some((h) => h.toLowerCase().includes(normalizedQuery));
    });
  }, [tableScopedItems, statusFilter, normalizedQuery]);

  const filterKey = `${statusFilter}::${initialTableFilter ?? ""}::${normalizedQuery}`;
  const visibleLimit =
    visibleSliceState.filterKey === filterKey
      ? visibleSliceState.count
      : LIST_PAGE_SIZE;

  const effectiveSelectedKey = useMemo(() => {
    if (
      selectedKey &&
      visibleItems.some((item) => item.key === selectedKey)
    ) {
      return selectedKey;
    }
    return visibleItems[0]?.key ?? null;
  }, [visibleItems, selectedKey]);

  const selectedIndex = useMemo(
    () => visibleItems.findIndex((item) => item.key === effectiveSelectedKey),
    [visibleItems, effectiveSelectedKey],
  );

  const effectiveLimit =
    selectedIndex >= visibleLimit ? selectedIndex + 1 : visibleLimit;
  const displayedItems = useMemo(
    () => visibleItems.slice(0, effectiveLimit),
    [visibleItems, effectiveLimit],
  );
  const remainingItemCount = visibleItems.length - displayedItems.length;

  const selectedItem = useMemo(
    () => visibleItems.find((item) => item.key === effectiveSelectedKey) ?? null,
    [visibleItems, effectiveSelectedKey],
  );

  useEffect(() => {
    if (visibleItems.length === 0) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (isEditableTarget(event.target)) return;

      const currentIdx = visibleItems.findIndex(
        (it) => it.key === effectiveSelectedKey,
      );
      if (currentIdx === -1) return;

      const delta = event.key === "ArrowDown" ? 1 : -1;
      const nextIdx = Math.max(
        0,
        Math.min(visibleItems.length - 1, currentIdx + delta),
      );
      if (nextIdx === currentIdx) return;

      event.preventDefault();
      const nextKey = visibleItems[nextIdx].key;
      setSelectedKey(nextKey);
      rowRefs.current.get(nextKey)?.scrollIntoView({ block: "nearest" });
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [visibleItems, effectiveSelectedKey]);

  const findNextKeyAfter = (currentKey: string): string | null => {
    const idx = visibleItems.findIndex((it) => it.key === currentKey);
    if (idx === -1) return visibleItems[0]?.key ?? null;

    const nextPending = visibleItems.find(
      (it, i) => i > idx && it.status === "pending",
    );
    if (nextPending) return nextPending.key;
    if (visibleItems[idx + 1]) return visibleItems[idx + 1].key;
    if (visibleItems[idx - 1]) return visibleItems[idx - 1].key;
    return null;
  };

  const handleSaveAndNext = (
    item: ReviewItem,
    override: ValidationOverride,
  ) => {
    const nextKey = findNextKeyAfter(item.key);
    onSaveOverride(item.key, override);
    if (nextKey) {
      setSelectedKey(nextKey);
      rowRefs.current.get(nextKey)?.scrollIntoView({ block: "nearest" });
    }
  };

  const handleQuickValidate = (
    event: MouseEvent<HTMLButtonElement>,
    item: ReviewItem,
  ) => {
    event.stopPropagation();
    const override: ValidationOverride = {
      meaning: item.meaning,
      ...(item.scope === "column" && item.role ? { role: item.role } : {}),
      synonyms: item.synonyms,
      status: "validated",
      updatedAt: new Date().toISOString(),
    };
    if (effectiveSelectedKey === item.key) {
      const nextKey = findNextKeyAfter(item.key);
      onSaveOverride(item.key, override);
      if (nextKey) setSelectedKey(nextKey);
    } else {
      onSaveOverride(item.key, override);
    }
  };

  const handleConfirmResetAll = () => {
    onResetAll();
    setConfirmResetAll(false);
  };

  /* --- Loading state --- */
  if (loading && !semantic) {
    return (
      <section
        className="view-stage"
        aria-busy="true"
        aria-label="Chargement des validations"
      >
        <div className="split-pane-wide">
          <div className="pane-card dv-skeleton-pane">
            <SkeletonLoader ariaLabel="Chargement de la file de validation" />
          </div>
          <div className="pane-card dv-skeleton-pane">
            <SkeletonLoader ariaLabel="Chargement de l'éditeur" />
          </div>
        </div>
      </section>
    );
  }

  /* --- Error state --- */
  if (error && !semantic) {
    return (
      <section className="view-stage">
        <AlertCard
          variant="error"
          title="Erreur de chargement"
          action={
            <button
              type="button"
              className="btn btn-sm btn-secondary"
              onClick={onRetry}
            >
              Réessayer
            </button>
          }
        >
          {error}
        </AlertCard>
      </section>
    );
  }

  /* --- Empty semantic state --- */
  if (!semantic || allItems.length === 0) {
    return (
      <section className="view-stage">
        <div className="pane-card dv-empty-pane">
          <span className="dv-empty-title">Aucun élément à valider</span>
          <span className="dv-empty-sub">
            Le modèle sémantique ne contient aucun élément à valider. Actualisez
            après le chargement du schéma.
          </span>
          <button
            type="button"
            className="btn btn-sm btn-secondary"
            onClick={onRetry}
          >
            Actualiser
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="view-stage" aria-label="Validation sémantique">
      {/* Compact Single Toolbar */}
      <div className="toolbar-row">
        <SegmentedTabs<StatusFilter>
          ariaLabel="Filtrer par statut"
          value={statusFilter}
          onChange={setStatusFilter}
          options={[
            { value: "pending", label: "À valider", count: tabCounts.pending },
            { value: "all", label: "Tous", count: tabCounts.all },
            { value: "reviewed", label: "Validés", count: tabCounts.reviewed },
            { value: "auto", label: "Auto", count: tabCounts.auto },
          ]}
        />

        <div className={`dv-search${searchQuery ? " has-value" : ""}`}>
          <input
            type="search"
            className="input dv-search-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Rechercher…"
            aria-label="Rechercher un élément"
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

        {initialTableFilter && (
          <span className="dv-active-filter-pill">
            <span>
              Table : <strong className="mono">{initialTableFilter}</strong>
            </span>
            {onClearTableFilter && (
              <button
                type="button"
                className="dv-active-filter-clear"
                onClick={onClearTableFilter}
                aria-label={`Retirer le filtre ${initialTableFilter}`}
              >
                ×
              </button>
            )}
          </span>
        )}

        {overrideCount > 0 && (
          <div className="dv-toolbar-spacer">
            {!confirmResetAll ? (
              <ShredButton onClick={() => setConfirmResetAll(true)}>
                Réinitialiser ({overrideCount})
              </ShredButton>
            ) : (
              <div
                className="dv-confirm-inline"
                role="alertdialog"
                aria-label="Confirmer la réinitialisation"
              >
                <span className="dv-confirm-label">
                  Effacer ({overrideCount}) ?
                </span>
                <button
                  type="button"
                  className="btn dv-btn-xs btn-danger-solid"
                  onClick={handleConfirmResetAll}
                >
                  Confirmer
                </button>
                <button
                  type="button"
                  className="btn dv-btn-xs btn-ghost"
                  onClick={() => setConfirmResetAll(false)}
                >
                  Annuler
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Master-Detail Split Pane */}
      {visibleItems.length === 0 ? (
        <div className="pane-card dv-empty-pane">
          {statusFilter === "pending" && !normalizedQuery ? (
            <>
              <span className="dv-empty-title">Tout est validé</span>
              <span className="dv-empty-sub">
                Tous les éléments sont validés. Vous pouvez consulter
                l&apos;ensemble du modèle.
              </span>
              <div className="cluster">
                <button
                  type="button"
                  className="btn btn-sm btn-secondary"
                  onClick={() => setStatusFilter("all")}
                >
                  Voir tous les éléments
                </button>
                {initialTableFilter && onClearTableFilter && (
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={onClearTableFilter}
                  >
                    Toutes les tables
                  </button>
                )}
              </div>
            </>
          ) : (
            <>
              <span className="dv-empty-title">
                Aucun élément ne correspond aux filtres.
              </span>
              <div className="cluster">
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
                {initialTableFilter && onClearTableFilter && (
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={onClearTableFilter}
                  >
                    Retirer le filtre
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      ) : (
        <div
          className="split-pane-resizable"
          style={
            editorMaximized
              ? { gridTemplateColumns: "minmax(0, 1fr)" }
              : { gridTemplateColumns: `${leftWidth}px 18px minmax(0, 1fr)` }
          }
        >
          {/* Left Pane: Rich Quick-Validation List */}
          {!editorMaximized && (
            <div className="pane-card">
              <div
                className="pane-scroll dv-val-list"
                role="listbox"
                aria-label="Éléments sémantiques"
              >
                {displayedItems.map((item) => {
                  const active = item.key === effectiveSelectedKey;
                  const statusInfo = STATUS_META[item.status];
                  const clampedConf = Math.max(0, Math.min(1, item.confidence));
                  const pct = Math.round(clampedConf * 100);
                  const roleLabel = item.role ? ROLE_LABELS[item.role] : null;

                  return (
                    <div
                      key={item.key}
                      ref={(el) => {
                        if (el) rowRefs.current.set(item.key, el);
                        else rowRefs.current.delete(item.key);
                      }}
                      role="option"
                      aria-selected={active}
                      tabIndex={active ? 0 : -1}
                      className={`dv-val-row${active ? " is-active" : ""}`}
                      onClick={() => setSelectedKey(item.key)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelectedKey(item.key);
                        }
                      }}
                    >
                      <div className="dv-val-row-top">
                        <div className="dv-val-row-head">
                          <span
                            className={`status-dot ${
                              item.status === "auto"
                                ? "is-placeholder"
                                : statusInfo.dotClass
                            }`}
                            title={
                              item.status === "auto"
                                ? undefined
                                : statusInfo.label
                            }
                            aria-hidden="true"
                          />
                          <span className="dv-val-row-id">
                            {item.identifier}
                          </span>
                          {roleLabel ? (
                            <span className="dv-val-row-tag is-role">
                              {roleLabel}
                            </span>
                          ) : item.scope === "table" ? (
                            <span className="dv-val-row-tag">
                              Table
                              {item.columnCount !== undefined
                                ? ` · ${item.columnCount} col.`
                                : ""}
                            </span>
                          ) : null}
                          {item.scope === "column" && item.sqlType && (
                            <span className="dv-val-row-tag mono">
                              {item.sqlType}
                            </span>
                          )}
                          {item.scope === "column" && item.isPrimaryKey && (
                            <span className="badge badge-warning badge-mono">
                              PK
                            </span>
                          )}
                          {item.scope === "column" &&
                            item.foreignKeys &&
                            item.foreignKeys.map((fk, idx) => (
                              <span
                                key={`${fk.references_table}-${idx}`}
                                className="dv-val-row-tag mono"
                              >
                                FK → {fk.references_table}
                              </span>
                            ))}
                        </div>

                        <div className="dv-val-row-actions">
                          <span
                            className={`dv-conf-pill ${confidenceTone(clampedConf, threshold)}`}
                          >
                            {pct}%
                          </span>
                          {item.status === "pending" && (
                            <button
                              type="button"
                              className="dv-val-quick-btn"
                              onClick={(e) => handleQuickValidate(e, item)}
                            >
                              Valider
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="dv-val-row-bottom">
                        <span className="dv-val-row-preview">
                          {item.meaning || "—"}
                        </span>
                        {item.synonyms.length > 0 && (
                          <span className="dv-val-row-synonyms">
                            Synonymes : {item.synonyms.join(", ")}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
                {remainingItemCount > 0 && (
                  <div className="list-show-more">
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      onClick={() =>
                        setVisibleSliceState({
                          filterKey,
                          count: effectiveLimit + LIST_PAGE_SIZE,
                        })
                      }
                    >
                      Afficher plus ({remainingItemCount}{" "}
                      {remainingItemCount > 1 ? "restants" : "restant"})
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {!editorMaximized && (
            <SplitResizer
              value={leftWidth}
              min={280}
              max={640}
              defaultValue={400}
              direction="left"
              ariaLabel="Redimensionner la liste de validation"
              onChange={setLeftWidth}
            />
          )}

          {/* Right Pane: Focused Inline Editor */}
          <div
            className={`pane-card${editorMinimized ? " is-minimized" : ""}`}
          >
            {selectedItem && (
              <ValidationEditorPane
                key={`${selectedItem.key}::${selectedItem.updatedAt ?? "base"}`}
                item={selectedItem}
                threshold={threshold}
                minimized={editorMinimized}
                maximized={editorMaximized}
                onToggleMinimized={() => setEditorMinimized((prev) => !prev)}
                onToggleMaximized={() => setEditorMaximized((prev) => !prev)}
                onSaveAndNext={handleSaveAndNext}
                onResetOverride={onResetOverride}
              />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
