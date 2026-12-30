import { useMemo, useState } from "react";
import { useUrlParam } from "../hooks/useUrlParam";
import type {
  Column,
  ColumnRole,
  ColumnSemantics,
  ForeignKey,
  SemanticModel,
  Table,
  TableSemantics,
  ValidationMap,
  ValidationStatus,
} from "../types/ui";
import { DIALECT_LABELS } from "../utils/labels";
import AlertCard from "./AlertCard";
import SkeletonLoader from "./SkeletonLoader";
import SplitResizer from "./SplitResizer";
import "./DataViews.css";

export type SchemaViewProps = {
  semantic: SemanticModel | null;
  validations: ValidationMap;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onGoToValidation?: (tableName?: string) => void;
};

type RoleFilter = "all" | ColumnRole;

interface EnrichedColumn {
  column: Column;
  semantics: ColumnSemantics | null;
  meaning: string;
  role: ColumnRole | null;
  synonyms: string[];
  confidence: number | null;
  status: ValidationStatus;
  foreignKeys: ForeignKey[];
  isPrimaryKey: boolean;
}

interface EnrichedTable {
  table: Table;
  semantics: TableSemantics | null;
  meaning: string;
  synonyms: string[];
  confidence: number | null;
  status: ValidationStatus;
  columns: EnrichedColumn[];
  pendingCount: number;
}

interface SchemaRelation {
  id: string;
  fromTable: string;
  fromColumns: string[];
  toTable: string;
  toColumns: string[];
}

const VALID_ROLE_FILTERS = new Set<string>([
  "all",
  "measure",
  "dimension",
  "temporal",
  "identifier",
  "descriptive",
]);

function isRoleFilter(raw: string): raw is RoleFilter {
  return VALID_ROLE_FILTERS.has(raw);
}

const ROLE_OPTIONS: { value: RoleFilter; label: string }[] = [
  { value: "all", label: "Tous" },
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

const STATUS_DOT: Record<ValidationStatus, { label: string; dotClass: string }> = {
  auto: { label: "Auto", dotClass: "" },
  pending: { label: "À valider", dotClass: "is-warning" },
  validated: { label: "Validé", dotClass: "is-success" },
  corrected: { label: "Corrigé", dotClass: "is-accent" },
};

function computeStatus(
  overrideStatus: ValidationStatus | undefined,
  baseStatus: ValidationStatus | null | undefined,
  confidence: number | null,
  threshold: number,
): ValidationStatus {
  if (overrideStatus) return overrideStatus;
  if (baseStatus) return baseStatus;
  if (confidence !== null && confidence < threshold) return "pending";
  return "auto";
}

function confidenceTone(confidence: number, threshold: number): string {
  if (confidence < 0.5) return "is-low";
  if (confidence < threshold) return "is-medium";
  return "is-high";
}

function matchesQuery(
  query: string,
  values: (string | null | undefined)[],
): boolean {
  if (!query) return true;
  return values.some((v) => v && v.toLowerCase().includes(query));
}

export default function SchemaView({
  semantic,
  validations,
  loading,
  error,
  onRetry,
  onGoToValidation,
}: SchemaViewProps) {
  const [selectedTableName, setSelectedTableName] = useUrlParam<string | null>(
    "table",
    null,
  );
  const [searchQuery, setSearchQuery] = useState("");
  const [roleFilter, setRoleFilter] = useUrlParam<RoleFilter>("role", "all", {
    validate: isRoleFilter,
  });
  const [leftWidth, setLeftWidth] = useState<number>(236);
  const [detailMinimized, setDetailMinimized] = useState(false);
  const [detailMaximized, setDetailMaximized] = useState(false);

  const threshold = semantic?.threshold ?? 0.7;

  const { enrichedTables, relations } = useMemo(() => {
    if (!semantic) {
      return {
        enrichedTables: [] as EnrichedTable[],
        relations: [] as SchemaRelation[],
      };
    }

    const semByTable = new Map<string, TableSemantics>();
    for (const ts of semantic.tables) {
      semByTable.set(ts.table, ts);
    }

    const allRelations: SchemaRelation[] = [];

    const tables: EnrichedTable[] = semantic.mld.tables.map((table) => {
      const tSem = semByTable.get(table.name) ?? null;
      const tOverride = validations[table.name];
      const colSemMap = new Map<string, ColumnSemantics>();
      if (tSem) {
        for (const cs of tSem.columns) {
          colSemMap.set(cs.column, cs);
        }
      }

      const pkSet = new Set(table.primary_key);
      const tConfidence = tSem?.confidence ?? null;

      const tStatus = computeStatus(
        tOverride?.status,
        tSem?.status,
        tConfidence,
        semantic.threshold,
      );

      let tablePending = tStatus === "pending" ? 1 : 0;

      for (const [idx, fk] of table.foreign_keys.entries()) {
        allRelations.push({
          id: `${table.name}-${fk.columns.join(",")}-${fk.references_table}-${idx}`,
          fromTable: table.name,
          fromColumns: fk.columns,
          toTable: fk.references_table,
          toColumns: fk.references_columns,
        });
      }

      const enrichedCols: EnrichedColumn[] = table.columns.map((col) => {
        const cSem = colSemMap.get(col.name) ?? null;
        const key = `${table.name}.${col.name}`;
        const cOverride = validations[key];
        const cConfidence = cSem?.confidence ?? null;

        const cStatus = computeStatus(
          cOverride?.status,
          cSem?.status,
          cConfidence,
          semantic.threshold,
        );
        if (cStatus === "pending") {
          tablePending += 1;
        }

        const colFks = table.foreign_keys.filter((fk) =>
          fk.columns.includes(col.name),
        );

        return {
          column: col,
          semantics: cSem,
          meaning: cOverride?.meaning ?? cSem?.meaning ?? col.comment ?? "",
          role: cOverride?.role ?? cSem?.role ?? null,
          synonyms: cOverride?.synonyms ?? cSem?.synonyms ?? [],
          confidence: cConfidence,
          status: cStatus,
          foreignKeys: colFks,
          isPrimaryKey: col.primary_key || pkSet.has(col.name),
        };
      });

      return {
        table,
        semantics: tSem,
        meaning: tOverride?.meaning ?? tSem?.meaning ?? table.comment ?? "",
        synonyms: tOverride?.synonyms ?? tSem?.synonyms ?? [],
        confidence: tConfidence,
        status: tStatus,
        columns: enrichedCols,
        pendingCount: tablePending,
      };
    });

    return {
      enrichedTables: tables,
      relations: allRelations,
    };
  }, [semantic, validations]);

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const filteredTables = useMemo(() => {
    if (!normalizedQuery && roleFilter === "all") {
      return enrichedTables;
    }
    return enrichedTables.filter((et) => {
      const tableMatchesSearch = matchesQuery(normalizedQuery, [
        et.table.name,
        et.meaning,
        ...et.synonyms,
      ]);
      const hasMatchingColumn = et.columns.some((col) => {
        const roleOk = roleFilter === "all" || col.role === roleFilter;
        const searchOk =
          !normalizedQuery ||
          matchesQuery(normalizedQuery, [
            col.column.name,
            col.column.original_type,
            col.meaning,
            ...col.synonyms,
          ]);
        return roleOk && searchOk;
      });
      if (roleFilter === "all") {
        return tableMatchesSearch || hasMatchingColumn;
      }
      return hasMatchingColumn;
    });
  }, [enrichedTables, normalizedQuery, roleFilter]);

  const effectiveSelectedName = useMemo(() => {
    if (
      selectedTableName &&
      filteredTables.some((t) => t.table.name === selectedTableName)
    ) {
      return selectedTableName;
    }
    return filteredTables[0]?.table.name ?? null;
  }, [filteredTables, selectedTableName]);

  const selectedTable = useMemo(
    () =>
      filteredTables.find((t) => t.table.name === effectiveSelectedName) ??
      null,
    [filteredTables, effectiveSelectedName],
  );

  const visibleColumns = useMemo(() => {
    if (!selectedTable) return [];
    if (!normalizedQuery && roleFilter === "all") {
      return selectedTable.columns;
    }
    const tableItselfMatched =
      roleFilter === "all" &&
      Boolean(normalizedQuery) &&
      matchesQuery(normalizedQuery, [
        selectedTable.table.name,
        selectedTable.meaning,
        ...selectedTable.synonyms,
      ]);

    const matchingCols = selectedTable.columns.filter((col) => {
      const roleOk = roleFilter === "all" || col.role === roleFilter;
      const searchOk =
        !normalizedQuery ||
        matchesQuery(normalizedQuery, [
          col.column.name,
          col.column.original_type,
          col.meaning,
          ...col.synonyms,
        ]);
      return roleOk && searchOk;
    });

    if (matchingCols.length === 0 && tableItselfMatched) {
      return selectedTable.columns;
    }
    return matchingCols;
  }, [selectedTable, normalizedQuery, roleFilter]);

  const handleSelectTable = (tableName: string) => {
    setSelectedTableName(tableName);
    const visibleInFilter = filteredTables.some(
      (t) => t.table.name === tableName,
    );
    if (!visibleInFilter) {
      setSearchQuery("");
      setRoleFilter("all");
    }
  };

  /* --- Loading state --- */
  if (loading && !semantic) {
    return (
      <section
        className="view-stage"
        aria-busy="true"
        aria-label="Chargement du schéma"
      >
        <div className="split-pane">
          <div className="pane-card dv-skeleton-pane">
            <SkeletonLoader ariaLabel="Chargement des tables" />
          </div>
          <div className="pane-card dv-skeleton-pane">
            <SkeletonLoader ariaLabel="Chargement des colonnes" />
            <SkeletonLoader ariaLabel="Chargement des détails" />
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
          title="Erreur de chargement du schéma"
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

  /* --- Empty state --- */
  if (!semantic || semantic.mld.tables.length === 0) {
    return (
      <section className="view-stage">
        <div className="pane-card dv-empty-pane">
          <span className="dv-empty-title">Aucune table détectée</span>
          <span className="dv-empty-sub">
            Aucune table n&apos;a été trouvée dans le schéma. Vérifiez la
            connexion puis actualisez.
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

  const dialectLabel =
    DIALECT_LABELS[semantic.mld.db_type] ?? semantic.mld.db_type;

  return (
    <section className="view-stage" aria-label="Schéma de la base de données">
      {/* Compact Single Toolbar */}
      <div className="toolbar-row">
        <div className="dv-toolbar-group">
          <span className="dv-db-name mono">{semantic.mld.database}</span>
          <span className="dv-toolbar-meta">{dialectLabel}</span>
        </div>

        <div className={`dv-search${searchQuery ? " has-value" : ""}`}>
          <input
            type="search"
            className="input dv-search-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Rechercher…"
            aria-label="Rechercher une table ou une colonne"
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

        <div
          className="dv-role-group"
          role="radiogroup"
          aria-label="Filtrer par rôle"
        >
          {ROLE_OPTIONS.map((opt) => {
            const active = roleFilter === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                role="radio"
                className={`dv-role-btn${active ? " is-active" : ""}`}
                aria-checked={active}
                onClick={() => setRoleFilter(opt.value)}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        {error && (
          <button
            type="button"
            className="btn btn-sm btn-ghost dv-toolbar-spacer"
            onClick={onRetry}
            title={error}
          >
            Réessayer
          </button>
        )}
      </div>

      {/* Split Pane: Table List + FK Footer | Columns Table */}
      {filteredTables.length === 0 ? (
        <div className="pane-card dv-empty-pane">
          <span className="dv-empty-title">
            Aucune table ou colonne ne correspond aux filtres.
          </span>
          <button
            type="button"
            className="btn btn-sm btn-secondary"
            onClick={() => {
              setSearchQuery("");
              setRoleFilter("all");
            }}
          >
            Réinitialiser les filtres
          </button>
        </div>
      ) : (
        <div
          className="split-pane-resizable"
          style={
            detailMaximized
              ? { gridTemplateColumns: "minmax(0, 1fr)" }
              : { gridTemplateColumns: `${leftWidth}px 18px minmax(0, 1fr)` }
          }
        >
          {/* Left Pane: Tables List + Compact FK Section */}
          {!detailMaximized && (
            <aside className="pane-card" aria-label="Tables du schéma">
              <div className="pane-scroll dv-schema-list">
                {filteredTables.map((et) => {
                  const active = et.table.name === effectiveSelectedName;
                  const conf =
                    et.confidence !== null
                      ? Math.max(0, Math.min(1, et.confidence))
                      : null;
                  const pct = conf !== null ? Math.round(conf * 100) : null;

                  return (
                    <button
                      key={et.table.name}
                      type="button"
                      className={`dv-schema-table-row${active ? " is-active" : ""}`}
                      onClick={() => setSelectedTableName(et.table.name)}
                      aria-current={active ? "true" : undefined}
                    >
                      <span className="dv-schema-table-name truncate">
                        {et.pendingCount > 0 && (
                          <span
                            className="status-dot is-warning"
                            title={`${et.pendingCount} à valider`}
                          />
                        )}
                        <span className="truncate">{et.table.name}</span>
                      </span>
                      <span className="dv-schema-table-meta">
                        <span>{et.columns.length} col.</span>
                        {pct !== null && conf !== null && (
                          <span
                            className={`dv-conf-pill ${confidenceTone(conf, threshold)}`}
                          >
                            {pct}%
                          </span>
                        )}
                      </span>
                    </button>
                  );
                })}
              </div>

              {relations.length > 0 && (
                <div className="dv-fk-section" aria-label="Relations FK">
                  <span className="dv-fk-section-title">
                    Relations ({relations.length})
                  </span>
                  <div className="dv-fk-rel-list">
                    {relations.map((rel) => {
                      const isConnected =
                        rel.fromTable === effectiveSelectedName ||
                        rel.toTable === effectiveSelectedName;
                      const target =
                        effectiveSelectedName === rel.toTable
                          ? rel.fromTable
                          : rel.toTable;
                      const label = `${rel.fromTable}.${rel.fromColumns.join(",")} → ${rel.toTable}.${rel.toColumns.join(",")}`;
                      return (
                        <button
                          key={rel.id}
                          type="button"
                          className={`dv-fk-rel-btn${isConnected ? " is-connected" : ""}`}
                          onClick={() => handleSelectTable(target)}
                          title={label}
                        >
                          {label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </aside>
          )}

          {!detailMaximized && (
            <SplitResizer
              value={leftWidth}
              min={190}
              max={480}
              defaultValue={236}
              direction="left"
              ariaLabel="Redimensionner la liste des tables"
              onChange={setLeftWidth}
            />
          )}

          {/* Right Pane: Selected Table Header + Sticky Columns Table */}
          {selectedTable && (
            <div
              className={`pane-card${detailMinimized ? " is-minimized" : ""}`}
            >
              <div className="dv-schema-detail-header">
                <div className="dv-schema-detail-top">
                  <div className="dv-schema-detail-title">
                    <h2 className="dv-schema-table-heading">
                      {selectedTable.table.name}
                    </h2>
                    {visibleColumns.length !== selectedTable.columns.length && (
                      <span className="dv-toolbar-meta">
                        {visibleColumns.length} / {selectedTable.columns.length}{" "}
                        col.
                      </span>
                    )}
                  </div>

                  <div className="cluster">
                    {onGoToValidation && (
                      <button
                        type="button"
                        className={`btn btn-sm ${
                          selectedTable.pendingCount > 0
                            ? "btn-primary"
                            : "btn-soft"
                        }`}
                        onClick={() =>
                          onGoToValidation(selectedTable.table.name)
                        }
                      >
                        {selectedTable.pendingCount > 0
                          ? `Valider (${selectedTable.pendingCount})`
                          : "Valider"}
                      </button>
                    )}

                    <div className="card-window-controls">
                      {!detailMinimized && (
                        <button
                          type="button"
                          className="text-btn"
                          onClick={() => setDetailMaximized((prev) => !prev)}
                          aria-pressed={detailMaximized}
                        >
                          {detailMaximized ? "Normal" : "Agrandir"}
                        </button>
                      )}
                      <button
                        type="button"
                        className="text-btn"
                        onClick={() => setDetailMinimized((prev) => !prev)}
                        aria-expanded={!detailMinimized}
                      >
                        {detailMinimized ? "Déplier" : "Réduire"}
                      </button>
                    </div>
                  </div>
                </div>

                {!detailMinimized && selectedTable.meaning && (
                  <p className="dv-schema-meaning">{selectedTable.meaning}</p>
                )}

                {!detailMinimized &&
                  (selectedTable.table.primary_key.length > 0 ||
                    selectedTable.table.foreign_keys.length > 0 ||
                    selectedTable.table.unique_constraints.length > 0 ||
                    selectedTable.table.check_constraints.length > 0) && (
                    <div className="dv-schema-tags" aria-label="Contraintes">
                      {selectedTable.table.primary_key.length > 0 && (
                        <span className="badge badge-warning badge-mono">
                          PK {selectedTable.table.primary_key.join(", ")}
                        </span>
                      )}
                      {selectedTable.table.foreign_keys.map((fk, idx) => (
                        <button
                          key={`${fk.columns.join(",")}-${fk.references_table}-${idx}`}
                          type="button"
                          className="dv-fk-inline-btn"
                          onClick={() => handleSelectTable(fk.references_table)}
                        >
                          FK {fk.columns.join(",")} → {fk.references_table}.
                          {fk.references_columns.join(",")}
                        </button>
                      ))}
                      {selectedTable.table.unique_constraints.map((uc, idx) => (
                        <span
                          key={uc.name ?? `${uc.columns.join(",")}-${idx}`}
                          className="badge badge-info badge-mono"
                        >
                          Unique {uc.columns.join(", ")}
                        </span>
                      ))}
                      {selectedTable.table.check_constraints.map((cc, idx) => (
                        <span
                          key={cc.name ?? `${cc.expression}-${idx}`}
                          className="badge badge-neutral badge-mono"
                          title={cc.expression}
                        >
                          Check {cc.expression}
                        </span>
                      ))}
                    </div>
                  )}
              </div>

              {!detailMinimized && (
                <div className="table-scroll">
                  <table className="data-table dv-schema-table">
                    <thead>
                      <tr>
                        <th>Colonne</th>
                        <th>Type</th>
                        <th>Sens métier</th>
                        <th>Rôle</th>
                        <th className="is-numeric">Confiance</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleColumns.map((col) => {
                        const roleLabel = col.role
                          ? ROLE_LABELS[col.role]
                          : null;
                        const statusDot = STATUS_DOT[col.status];
                        const conf =
                          col.confidence !== null
                            ? Math.max(0, Math.min(1, col.confidence))
                            : null;
                        const pct =
                          conf !== null ? Math.round(conf * 100) : null;

                        return (
                          <tr key={col.column.name}>
                            <td>
                              <div className="dv-col-cell">
                                <span className="dv-col-name">
                                  {col.column.name}
                                </span>
                                {col.isPrimaryKey && (
                                  <span className="badge badge-warning badge-mono">
                                    PK
                                  </span>
                                )}
                                {col.foreignKeys.map((fk, idx) => (
                                  <button
                                    key={`${fk.references_table}-${idx}`}
                                    type="button"
                                    className="dv-fk-inline-btn"
                                    onClick={() =>
                                      handleSelectTable(fk.references_table)
                                    }
                                    title={`Référence ${fk.references_table}.${fk.references_columns.join(", ")}`}
                                  >
                                    FK → {fk.references_table}
                                  </button>
                                ))}
                                {!col.column.nullable && (
                                  <span className="dv-not-null mono">
                                    NOT NULL
                                  </span>
                                )}
                              </div>
                            </td>
                            <td>
                              <span className="dv-col-type">
                                {col.column.original_type}
                              </span>
                              <span className="dv-col-type-norm">
                                {col.column.normalized_type}
                              </span>
                            </td>
                            <td>
                              <div className="dv-col-meaning">
                                <span className="dv-col-meaning-text">
                                  {col.meaning || (
                                    <span className="text-faint">—</span>
                                  )}
                                </span>
                                {col.synonyms.length > 0 && (
                                  <span className="dv-synonym-text">
                                    {col.synonyms.join(", ")}
                                  </span>
                                )}
                              </div>
                            </td>
                            <td>
                              {roleLabel ? (
                                <span className="text-secondary">
                                  {roleLabel}
                                </span>
                              ) : (
                                <span className="text-faint">—</span>
                              )}
                            </td>
                            <td>
                              <div className="dv-conf-cell">
                                <span
                                  className={`status-dot ${
                                    col.status === "auto"
                                      ? "is-placeholder"
                                      : statusDot.dotClass
                                  }`}
                                  title={
                                    col.status === "auto"
                                      ? undefined
                                      : statusDot.label
                                  }
                                  aria-hidden="true"
                                />
                                {pct !== null && conf !== null ? (
                                  <span
                                    className={`dv-conf-pill ${confidenceTone(conf, threshold)}`}
                                  >
                                    {pct}%
                                  </span>
                                ) : (
                                  <span className="dv-conf-pill is-none">
                                    —
                                  </span>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
