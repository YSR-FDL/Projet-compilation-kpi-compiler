import type {
  AskResult,
  CompileResult,
  KpiResult,
  SemanticModel,
} from "../api/client";
import type { components } from "../api/schema";

/* Re-exported contract types for convenient imports across views */
export type { AskResult, CompileResult, KpiResult, SemanticModel };
export type ChartType = components["schemas"]["ChartType"];
export type Column = components["schemas"]["Column"];
export type ColumnRole = components["schemas"]["ColumnRole"];
export type ColumnSemantics = components["schemas"]["ColumnSemantics"];
export type CompileMessage = components["schemas"]["CompileMessage"];
export type CompilePhase = components["schemas"]["CompilePhase"];
export type Dialect = components["schemas"]["Dialect"];
export type ForeignKey = components["schemas"]["ForeignKey"];
export type NormalizedType = components["schemas"]["NormalizedType"];
export type SchemaMetadata = components["schemas"]["SchemaMetadata"];
export type Severity = components["schemas"]["Severity"];
export type Table = components["schemas"]["Table"];
export type TableSemantics = components["schemas"]["TableSemantics"];
export type ValidationStatus = components["schemas"]["ValidationStatus"];

/** Identifiants des 4 vues principales de l'application */
export type ViewId = "ask" | "schema" | "validation" | "history";

/** Thème actif de l'interface */
export type ThemeMode = "light" | "dark";

/** Statut d'une entrée enregistrée dans l'historique */
export type HistoryStatus = "success" | "error";

/** Entrée d'historique d'une question exécutée */
export interface HistoryEntry {
  id: string;
  question: string;
  timestamp: string;
  result: AskResult;
  status: HistoryStatus;
}

/** Statut d'une surcharge humaine dans la vue Validation */
export type ValidationOverrideStatus = "validated" | "corrected";

/** Correction ou validation manuelle d'une table ou d'une colonne */
export interface ValidationOverride {
  meaning: string;
  role?: ColumnRole;
  synonyms: string[];
  status: ValidationOverrideStatus;
  updatedAt: string;
}

/**
 * Dictionnaire des validations humaines, indexé par nom de table (`"emp"`)
 * ou par chemin qualifié (`"emp.sal"`).
 */
export type ValidationMap = Record<string, ValidationOverride>;

/** État renvoyé par GET /health */
export interface HealthStatus {
  status: string;
  mocked?: string[];
  [key: string]: unknown;
}

/** Métadonnées d'un élément de navigation */
export interface NavItemMeta {
  id: ViewId;
  label: string;
  shortLabel: string;
  description: string;
}
