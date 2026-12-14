export const apiBaseUrl = (process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || "http://127.0.0.1:8000")
  .replace(/\/+$/, "");

export const healthPath = "/api/v1/health";
export const healthUrl = apiBaseUrl + healthPath;
export const apiDocsUrl = apiBaseUrl + "/docs";

export const roleNames = {
  administrator: "Administrator",
  procurement_manager: "Procurement Manager",
  analyst: "Analyst",
};

export type SessionInfo = {
  id: number;
  email: string;
  display_name: string;
  role: keyof typeof roleNames;
  expires_at: number;
  workspaces: string[];
};

export function requestAuth(action: "login" | "logout" | "register" | "me", data?: Record<string, string>) {
  return fetch("/api/auth/" + action, {
    method: action === "me" ? "GET" : "POST",
    headers: { "Content-Type": "application/json", "X-SupplyGuard": "workspace" },
    body: data ? JSON.stringify(data) : undefined,
    cache: "no-store",
    signal: AbortSignal.timeout(12_000),
  });
}

export async function checkBackendHealth(signal: AbortSignal): Promise<void> {
  const response = await fetch(healthUrl, {
    cache: "no-store",
    headers: { Accept: "application/json" },
    signal: AbortSignal.any([signal, AbortSignal.timeout(5_000)]),
  });

  if (!response.ok) {
    throw new Error("Health check returned HTTP " + response.status + ".");
  }

  const body: unknown = await response.json();
  if (typeof body !== "object" || body === null || !("status" in body) || body.status !== "ok") {
    throw new Error("The API reported an unexpected health status.");
  }
}
