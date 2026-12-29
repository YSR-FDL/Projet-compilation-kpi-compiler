import type {components} from "./schema";

// Les types viennent directement des contrats Python
export type AskResult = components["schemas"]["AskResult"];
export type SemanticModel = components["schemas"]["SemanticModel"];
export type KpiResult = components["schemas"]["KpiResult"];

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
    const res = await fetch(`${API_URL}${path}`, {
        headers: {"Content-Type": "application/json"},
        ...options,
    });
    if (!res.ok) {
        throw new Error(`Erreur API ${res.status} sur ${path}`);
    }
    return res.json() as Promise<T>;
}

export function ask(question: string): Promise<AskResult> {
    return request<AskResult>("/ask", {
        method: "POST",
        body: JSON.stringify({question}),
    });
}

export function getSemantic(): Promise<SemanticModel> {
    return request<SemanticModel>("/semantic");
}