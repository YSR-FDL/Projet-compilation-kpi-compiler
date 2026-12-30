import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { KpiResult } from "../types/ui";
import SegmentedTabs from "./SegmentedTabs";
import "./CoreViews.css";

const TABLE_PAGE_SIZE = 10;

export type KpiViewProps = {
  kpi: KpiResult;
  compilationOpen: boolean;
  compilationHasError?: boolean;
  onToggleCompilation: () => void;
  onClose?: () => void;
  maximized?: boolean;
  onToggleMaximized?: () => void;
};

type CellValue = string | number | boolean | null;
type DisplayMode = "chart" | "table" | "mixed";
type SortDirection = "asc" | "desc";

type SortState = {
  kpiKey: string;
  columnIndex: number;
  direction: SortDirection;
};

type ModeState = {
  kpiKey: string;
  mode: DisplayMode;
};

const CHART_PALETTE = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
] as const;

const FR_NUMBER = new Intl.NumberFormat("fr-FR", {
  maximumFractionDigits: 2,
});

const FR_COMPACT = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  maximumFractionDigits: 1,
});

function parseNumeric(value: CellValue | undefined): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (trimmed === "") return null;
    const parsed = Number(trimmed);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return null;
}

function formatAxisNumber(value: unknown): string {
  const num =
    typeof value === "number"
      ? value
      : typeof value === "string"
        ? Number(value)
        : NaN;
  if (!Number.isFinite(num)) return String(value ?? "");
  if (Math.abs(num) >= 10_000) {
    return FR_COMPACT.format(num);
  }
  return FR_NUMBER.format(num);
}

function formatCellDisplay(value: CellValue, isNumeric: boolean): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Oui" : "Non";
  if (isNumeric) {
    const num = parseNumeric(value);
    if (num !== null) return FR_NUMBER.format(num);
  }
  return String(value);
}

function formatColumnLabel(col: string): string {
  return col.replace(/_/g, " ");
}

function escapeCsvCell(value: CellValue): string {
  if (value === null || value === undefined) return "";
  const str = String(value);
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function slugifyFilename(title: string): string {
  const normalized = title
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return normalized || "kpi-export";
}

async function copyToClipboard(text: string): Promise<boolean> {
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

type TooltipPayloadItem = {
  name?: string | number;
  value?: string | number;
  color?: string;
  dataKey?: string | number;
};

type CustomTooltipProps = {
  active?: boolean;
  label?: string | number;
  payload?: ReadonlyArray<TooltipPayloadItem>;
};

function KpiChartTooltip({ active, label, payload }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }

  return (
    <div className="kpi-tooltip">
      {label !== undefined && label !== "" && (
        <div className="kpi-tooltip-label">{String(label)}</div>
      )}
      <div className="kpi-tooltip-list">
        {payload.map((entry, idx) => {
          const numericVal =
            typeof entry.value === "number" || typeof entry.value === "string"
              ? parseNumeric(entry.value)
              : null;
          const formatted =
            numericVal !== null
              ? FR_NUMBER.format(numericVal)
              : String(entry.value ?? "—");
          const seriesName = formatColumnLabel(
            String(entry.name ?? entry.dataKey ?? "Valeur"),
          );

          return (
            <div
              key={`${String(entry.dataKey ?? idx)}-${idx}`}
              className="kpi-tooltip-row"
            >
              <span className="kpi-tooltip-series">
                <span
                  className="kpi-tooltip-dot"
                  style={{
                    backgroundColor:
                      entry.color ?? CHART_PALETTE[idx % CHART_PALETTE.length],
                  }}
                />
                <span>{seriesName}</span>
              </span>
              <span className="kpi-tooltip-val">{formatted}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function KpiView({
  kpi,
  compilationOpen,
  compilationHasError = false,
  onToggleCompilation,
  onClose,
  maximized = false,
  onToggleMaximized,
}: KpiViewProps) {
  const kpiSignature = `${kpi.title}::${kpi.sql}::${kpi.chart}::${kpi.rows.length}`;
  const [modeState, setModeState] = useState<ModeState>({
    kpiKey: "",
    mode: "chart",
  });
  const [minimized, setMinimized] = useState(false);
  const [sortState, setSortState] = useState<SortState | null>(null);
  const [visibleRowsState, setVisibleRowsState] = useState<{
    kpiKey: string;
    count: number;
  }>({ kpiKey: "", count: TABLE_PAGE_SIZE });
  const [copiedSql, setCopiedSql] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const displayMode: DisplayMode =
    modeState.kpiKey === kpiSignature ? modeState.mode : "chart";

  const activeSort =
    sortState && sortState.kpiKey === kpiSignature ? sortState : null;

  const visibleRowCount =
    visibleRowsState.kpiKey === kpiSignature
      ? visibleRowsState.count
      : TABLE_PAGE_SIZE;

  const numericColumns = useMemo(() => {
    return kpi.columns.map((_, colIdx) => {
      let hasValue = false;
      for (const row of kpi.rows) {
        const cell = row[colIdx];
        if (cell === null || cell === undefined || cell === "") continue;
        hasValue = true;
        if (parseNumeric(cell) === null) return false;
      }
      return hasValue;
    });
  }, [kpi.columns, kpi.rows]);

  const { chartData, xKey, yKeys } = useMemo(() => {
    const firstTextIndex = numericColumns.findIndex((isNum) => !isNum);
    const resolvedXIndex = firstTextIndex >= 0 ? firstTextIndex : 0;
    const resolvedXKey = kpi.columns[resolvedXIndex] ?? "";

    const detectedYIndices = kpi.columns
      .map((_, idx) => idx)
      .filter((idx) => idx !== resolvedXIndex && numericColumns[idx]);

    const resolvedYIndices =
      detectedYIndices.length > 0
        ? detectedYIndices
        : kpi.columns.length > 1
          ? [resolvedXIndex === 0 ? 1 : 0]
          : [];

    const resolvedYKeys = resolvedYIndices.map((idx) => kpi.columns[idx]);

    const records = kpi.rows.map((row) => {
      const record: Record<string, string | number | null> = {};
      kpi.columns.forEach((col, idx) => {
        const raw = row[idx];
        if (resolvedYIndices.includes(idx)) {
          record[col] = parseNumeric(raw);
        } else if (raw === null || raw === undefined) {
          record[col] = "—";
        } else {
          record[col] = String(raw);
        }
      });
      return record;
    });

    return {
      chartData: records,
      xKey: resolvedXKey,
      yKeys: resolvedYKeys,
    };
  }, [kpi.columns, kpi.rows, numericColumns]);

  const sortedRows = useMemo(() => {
    if (!activeSort) return kpi.rows;
    const { columnIndex, direction } = activeSort;
    const isNum = numericColumns[columnIndex] ?? false;
    const factor = direction === "asc" ? 1 : -1;

    return [...kpi.rows].sort((rowA, rowB) => {
      const a = rowA[columnIndex];
      const b = rowB[columnIndex];
      if (a === b) return 0;
      if (a === null || a === undefined) return 1;
      if (b === null || b === undefined) return -1;

      if (isNum) {
        const numA = parseNumeric(a);
        const numB = parseNumeric(b);
        if (numA !== null && numB !== null) {
          return (numA - numB) * factor;
        }
      }

      return (
        String(a).localeCompare(String(b), "fr", {
          numeric: true,
          sensitivity: "base",
        }) * factor
      );
    });
  }, [activeSort, kpi.rows, numericColumns]);

  function selectDisplayMode(mode: DisplayMode) {
    setModeState({ kpiKey: kpiSignature, mode });
  }

  function handleSort(columnIndex: number) {
    setSortState((prev) => {
      if (
        prev &&
        prev.kpiKey === kpiSignature &&
        prev.columnIndex === columnIndex
      ) {
        return {
          kpiKey: kpiSignature,
          columnIndex,
          direction: prev.direction === "asc" ? "desc" : "asc",
        };
      }
      return {
        kpiKey: kpiSignature,
        columnIndex,
        direction: "asc",
      };
    });
  }

  async function handleCopySql() {
    if (!kpi.sql) return;
    const ok = await copyToClipboard(kpi.sql);
    if (!ok) return;
    setCopiedSql(true);
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
    }
    copyTimerRef.current = window.setTimeout(() => {
      setCopiedSql(false);
      copyTimerRef.current = null;
    }, 1600);
  }

  function handleExportCsv() {
    const headerLine = kpi.columns.map(escapeCsvCell).join(",");
    const bodyLines = sortedRows.map((row) =>
      row.map(escapeCsvCell).join(","),
    );
    const csvContent = "\uFEFF" + [headerLine, ...bodyLines].join("\r\n");
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${slugifyFilename(kpi.title)}.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  }

  const isCartesian = kpi.chart === "bar" || kpi.chart === "line";
  const hasData = kpi.rows.length > 0 && kpi.columns.length > 0;
  const canRenderChart = isCartesian && yKeys.length > 0;

  const rowCountLabel =
    kpi.rows.length <= 1
      ? `${FR_NUMBER.format(kpi.rows.length)} ligne`
      : `${FR_NUMBER.format(kpi.rows.length)} lignes`;

  const heroRawValue = kpi.rows[0]?.[0];
  const heroNumericValue = parseNumeric(heroRawValue);
  const heroFormatted =
    heroNumericValue !== null
      ? FR_NUMBER.format(heroNumericValue)
      : heroRawValue !== null && heroRawValue !== undefined
        ? String(heroRawValue)
        : "—";
  const heroColumnLabel = kpi.columns[0]
    ? formatColumnLabel(kpi.columns[0])
    : kpi.title;

  const isSingleNumberHero =
    kpi.chart === "number" && kpi.rows.length === 1 && kpi.columns.length === 1;

  const lastValidIndexBySeries = useMemo(() => {
    const map: Record<string, number> = {};
    for (const key of yKeys) {
      let lastIdx = -1;
      for (let i = chartData.length - 1; i >= 0; i -= 1) {
        const val = chartData[i][key];
        if (typeof val === "number" && Number.isFinite(val)) {
          lastIdx = i;
          break;
        }
      }
      map[key] = lastIdx;
    }
    return map;
  }, [chartData, yKeys]);

  const useDirectLineLabels =
    kpi.chart === "line" && yKeys.length > 1 && yKeys.length <= 4;

  function renderChart() {
    return (
      <div className="chart-container kpi-chart-box">
        <ResponsiveContainer width="100%" height="100%">
          {kpi.chart === "bar" ? (
            <BarChart
              data={chartData}
              margin={{ top: 10, right: 16, left: 4, bottom: 8 }}
            >
              <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
              <XAxis
                dataKey={xKey}
                tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--border)" }}
                tickLine={false}
                interval={chartData.length <= 6 ? 0 : "preserveStartEnd"}
                minTickGap={4}
                dy={6}
              />
              <YAxis
                tickFormatter={formatAxisNumber}
                tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={62}
              />
              <Tooltip
                content={<KpiChartTooltip />}
                cursor={{ fill: "var(--accent-soft)" }}
              />
              {yKeys.length > 1 && (
                <Legend
                  wrapperStyle={{
                    fontSize: "12px",
                    color: "var(--text-secondary)",
                    paddingTop: "8px",
                  }}
                  formatter={(val) => formatColumnLabel(String(val))}
                />
              )}
              {yKeys.map((seriesKey, idx) => (
                <Bar
                  key={seriesKey}
                  dataKey={seriesKey}
                  name={formatColumnLabel(seriesKey)}
                  fill={CHART_PALETTE[idx % CHART_PALETTE.length]}
                  radius={0}
                  maxBarSize={56}
                />
              ))}
            </BarChart>
          ) : (
            <LineChart
              data={chartData}
              margin={{
                top: 10,
                right: useDirectLineLabels ? 116 : 16,
                left: 4,
                bottom: 8,
              }}
            >
              <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
              <XAxis
                dataKey={xKey}
                tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                axisLine={{ stroke: "var(--border)" }}
                tickLine={false}
                interval={chartData.length <= 6 ? 0 : "preserveStartEnd"}
                minTickGap={4}
                dy={6}
              />
              <YAxis
                tickFormatter={formatAxisNumber}
                tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                width={62}
              />
              <Tooltip
                content={<KpiChartTooltip />}
                cursor={{
                  stroke: "var(--border-strong)",
                }}
              />
              {yKeys.length > 4 && (
                <Legend
                  wrapperStyle={{
                    fontSize: "12px",
                    color: "var(--text-secondary)",
                    paddingTop: "8px",
                  }}
                  formatter={(val) => formatColumnLabel(String(val))}
                />
              )}
              {yKeys.map((seriesKey, idx) => {
                const strokeColor = CHART_PALETTE[idx % CHART_PALETTE.length];
                const seriesLabel = formatColumnLabel(seriesKey);
                const lastIdx = lastValidIndexBySeries[seriesKey] ?? -1;
                return (
                  <Line
                    key={seriesKey}
                    type="linear"
                    dataKey={seriesKey}
                    name={seriesLabel}
                    stroke={strokeColor}
                    strokeWidth={2}
                    dot={(dotProps) => {
                      const { cx, cy, index, value } = dotProps;
                      if (
                        typeof cx !== "number" ||
                        typeof cy !== "number" ||
                        value === null ||
                        value === undefined
                      ) {
                        return <g key={`${seriesKey}-dot-${index}`} />;
                      }
                      const size = 6;
                      return (
                        <rect
                          key={`${seriesKey}-dot-${index}`}
                          x={cx - size / 2}
                          y={cy - size / 2}
                          width={size}
                          height={size}
                          fill="var(--surface-elevated)"
                          stroke={strokeColor}
                          strokeWidth={1.75}
                        />
                      );
                    }}
                    activeDot={(dotProps) => {
                      const { cx, cy, index } = dotProps;
                      if (typeof cx !== "number" || typeof cy !== "number") {
                        return <g key={`${seriesKey}-adot-${index}`} />;
                      }
                      const size = 8;
                      return (
                        <rect
                          key={`${seriesKey}-adot-${index}`}
                          x={cx - size / 2}
                          y={cy - size / 2}
                          width={size}
                          height={size}
                          fill={strokeColor}
                          stroke="var(--surface-elevated)"
                          strokeWidth={1.75}
                        />
                      );
                    }}
                  >
                    {useDirectLineLabels && (
                      <LabelList
                        dataKey={seriesKey}
                        content={(labelProps) => {
                          const { x, y, index } = labelProps;
                          if (
                            index !== lastIdx ||
                            typeof x !== "number" ||
                            typeof y !== "number"
                          ) {
                            return null;
                          }
                          return (
                            <text
                              x={x + 8}
                              y={y}
                              dy={4}
                              fill={strokeColor}
                              fontSize={12}
                              fontWeight={500}
                            >
                              {seriesLabel}
                            </text>
                          );
                        }}
                      />
                    )}
                  </Line>
                );
              })}
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    );
  }

  function renderTable() {
    const displayedRows = sortedRows.slice(0, visibleRowCount);
    const remainingCount = sortedRows.length - displayedRows.length;

    return (
      <div className="kpi-table-wrap">
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                {kpi.columns.map((col, colIdx) => {
                  const isNum = numericColumns[colIdx] ?? false;
                  const isSorted = activeSort?.columnIndex === colIdx;
                  const ariaSort = isSorted
                    ? activeSort.direction === "asc"
                      ? "ascending"
                      : "descending"
                    : "none";

                  return (
                    <th
                      key={`${col}-${colIdx}`}
                      className={isNum ? "is-numeric" : undefined}
                      aria-sort={ariaSort}
                    >
                      <button
                        type="button"
                        className={[
                          "kpi-th-btn",
                          isNum ? "is-numeric" : "",
                          isSorted ? "is-sorted" : "",
                        ]
                          .filter(Boolean)
                          .join(" ")}
                        onClick={() => handleSort(colIdx)}
                        title={`Trier par ${formatColumnLabel(col)}`}
                      >
                        <span>{formatColumnLabel(col)}</span>
                        {isSorted && (
                          <span
                            className="kpi-sort-indicator"
                            aria-hidden="true"
                          >
                            {activeSort.direction === "asc" ? "↑" : "↓"}
                          </span>
                        )}
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {displayedRows.map((row, rowIdx) => (
                <tr key={rowIdx}>
                  {kpi.columns.map((_, colIdx) => {
                    const cell = row[colIdx] ?? null;
                    const isNum = numericColumns[colIdx] ?? false;
                    const isNull = cell === null || cell === undefined;
                    return (
                      <td
                        key={colIdx}
                        className={isNum ? "is-numeric" : undefined}
                      >
                        {isNull ? (
                          <span className="kpi-null-cell">—</span>
                        ) : (
                          formatCellDisplay(cell, isNum)
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          {remainingCount > 0 && (
            <div className="list-show-more">
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() =>
                  setVisibleRowsState({
                    kpiKey: kpiSignature,
                    count: visibleRowCount + TABLE_PAGE_SIZE,
                  })
                }
              >
                Afficher plus ({FR_NUMBER.format(remainingCount)}{" "}
                {remainingCount > 1 ? "restantes" : "restante"})
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <section
      className={`pane-card kpi-card${minimized ? " is-minimized" : ""}`}
      aria-label={`Résultat KPI : ${kpi.title}`}
    >
      <header className="pane-card-header kpi-header">
        <div className="kpi-header-left">
          <h2 className="kpi-title">{kpi.title}</h2>
          {!isSingleNumberHero && (
            <span className="section-meta tabular-nums">{rowCountLabel}</span>
          )}
        </div>

        <div className="toolbar-row kpi-toolbar">
          {!minimized && canRenderChart && (
            <SegmentedTabs<DisplayMode>
              ariaLabel="Mode d'affichage"
              value={displayMode}
              onChange={selectDisplayMode}
              options={[
                { value: "chart", label: "Graphique" },
                { value: "table", label: "Tableau" },
                { value: "mixed", label: "Mixte" },
              ]}
            />
          )}

          {!minimized && kpi.sql && (
            <button
              type="button"
              className={
                copiedSql
                  ? "btn btn-sm btn-secondary core-copy-btn is-copied"
                  : "btn btn-sm btn-secondary core-copy-btn"
              }
              onClick={handleCopySql}
              aria-live="polite"
            >
              {copiedSql ? "Copié" : "Copier SQL"}
            </button>
          )}

          {!minimized && (
            <button
              type="button"
              className="btn btn-sm btn-secondary"
              onClick={handleExportCsv}
              disabled={!hasData}
            >
              Exporter CSV
            </button>
          )}

          <button
            type="button"
            className={
              compilationOpen
                ? "btn btn-sm btn-secondary kpi-comp-btn is-active"
                : "btn btn-sm btn-secondary kpi-comp-btn"
            }
            onClick={onToggleCompilation}
            aria-expanded={compilationOpen}
          >
            {compilationHasError && (
              <span
                className="status-dot is-danger"
                aria-hidden="true"
                title="Erreurs de compilation"
              />
            )}
            <span>Compilation</span>
          </button>

          <div className="card-window-controls">
            {onToggleMaximized && compilationOpen && !minimized && (
              <button
                type="button"
                className="text-btn"
                onClick={onToggleMaximized}
                aria-pressed={maximized}
                title={
                  maximized
                    ? "Revenir à la taille normale"
                    : "Agrandir le résultat"
                }
              >
                {maximized ? "Normal" : "Agrandir"}
              </button>
            )}

            <button
              type="button"
              className="text-btn"
              onClick={() => setMinimized((prev) => !prev)}
              aria-expanded={!minimized}
              title={minimized ? "Déplier le résultat" : "Réduire le résultat"}
            >
              {minimized ? "Déplier" : "Réduire"}
            </button>

            {onClose && (
              <button
                type="button"
                className="text-btn"
                onClick={onClose}
                title="Fermer le résultat"
              >
                Fermer
              </button>
            )}
          </div>
        </div>
      </header>

      {!minimized && (
        <div className="kpi-body">
          {!hasData ? (
            <div className="kpi-empty" role="status">
              La requête n&apos;a retourné aucune ligne. Reformulez la question ou
              vérifiez le SQL dans Compilation.
            </div>
          ) : kpi.chart === "number" ? (
            isSingleNumberHero ? (
              <div className="kpi-hero-stage">
                <div className="kpi-hero kpi-hero-centered">
                  <p className="kpi-hero-value tabular-nums">{heroFormatted}</p>
                  <span className="kpi-hero-label">{heroColumnLabel}</span>
                </div>
              </div>
            ) : (
              <div className="kpi-number-with-table">
                <div className="kpi-hero kpi-hero-compact">
                  <p className="kpi-hero-value tabular-nums">{heroFormatted}</p>
                  <span className="kpi-hero-label">{heroColumnLabel}</span>
                </div>
                {renderTable()}
              </div>
            )
          ) : canRenderChart && displayMode === "chart" ? (
            renderChart()
          ) : canRenderChart && displayMode === "mixed" ? (
            <div className="kpi-mixed-grid">
              {renderChart()}
              {renderTable()}
            </div>
          ) : (
            renderTable()
          )}
        </div>
      )}
    </section>
  );
}
