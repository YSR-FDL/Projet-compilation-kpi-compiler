import type { HealthStatus } from "../types/ui";
import type { components } from "./schema";

// Les types viennent directement des contrats Python
export type AskResult = components["schemas"]["AskResult"];
export type SemanticModel = components["schemas"]["SemanticModel"];
export type KpiResult = components["schemas"]["KpiResult"];
export type CompileResult = components["schemas"]["CompileResult"];
export type ValidationRequest = components["schemas"]["ValidationRequest"];
export type ValidationState = components["schemas"]["ValidationState"];
export type { HealthStatus };

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail: string | undefined;
    try {
      const payload = (await res.json()) as { detail?: unknown };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        detail = payload.detail.trim();
      }
    } catch {
      // Ignorer les réponses non JSON
    }
    throw new Error(detail ?? `Erreur API ${res.status} sur ${path}`);
  }
  return res.json() as Promise<T>;
}

export function getHealth(): Promise<HealthStatus> {
  return request<HealthStatus>("/health");
}

export function ask(question: string): Promise<AskResult> {
  return request<AskResult>("/ask", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function getSemantic(): Promise<SemanticModel> {
  return request<SemanticModel>("/semantic");
}

export function getValidations(): Promise<ValidationState> {
  return request<ValidationState>("/validations");
}

export function saveValidation(
  decision: ValidationRequest,
): Promise<ValidationState> {
  return request<ValidationState>("/validations", {
    method: "PUT",
    body: JSON.stringify(decision),
  });
}

export function resetValidation(target: string): Promise<ValidationState> {
  return request<ValidationState>(
    `/validations/${encodeURIComponent(target)}`,
    { method: "DELETE" },
  );
}

export function resetAllValidations(): Promise<ValidationState> {
  return request<ValidationState>("/validations", { method: "DELETE" });
}
