import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";
import { apiBaseUrl, type SessionInfo } from "@/lib/api";

const cookieName = "supplyguard_session";

export function isWorkspaceRequest(request: Request) {
  const origin = request.headers.get("origin");
  const site = request.headers.get("sec-fetch-site");
  return origin && URL.canParse(origin) && new URL(origin).host === request.headers.get("host") &&
    (!site || site === "same-origin") && request.headers.get("x-supplyguard") === "workspace";
}

export async function callBackend(path: string, method: string, body?: string) {
  const token = (await cookies()).get(cookieName)?.value;
  const headers = new Headers({ "Content-Type": "application/json" });
  if (token && /^[A-Za-z0-9._-]+$/.test(token)) {
    headers.set("Cookie", cookieName + "=" + token);
  }
  return fetch(apiBaseUrl + "/api/v1/" + path, {
    method,
    headers,
    body,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(path === "disruptions/analyze" ? 30_000 : 8_000),
  });
}

// Cache within a single server render, never across browser sessions.
export const currentSession = cache(async (): Promise<SessionInfo | null | undefined> => {
  if (!(await cookies()).has(cookieName)) return null;
  try {
    const response = await callBackend("auth/me", "GET");
    if (response.status === 401) return null;
    if (response.ok) return await response.json();
  } catch {
    return undefined;
  }
});

export async function requireWorkspace(slug: string) {
  const session = await currentSession();
  if (!session) redirect("/login");
  if (!session.workspaces.includes(slug)) redirect("/");
  return session;
}
