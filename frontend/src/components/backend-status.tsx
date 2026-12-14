"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { CircleAlert, CircleCheck, LoaderCircle, RefreshCw, Server } from "lucide-react";
import { checkBackendHealth, healthUrl } from "@/lib/api";

type Status = "checking" | "online" | "offline";
type Health = { status: Status; checkedAt: Date | null };

const BackendContext = createContext<(Health & { refresh: () => void }) | null>(null);

export function BackendStatusProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health>({ status: "checking", checkedAt: null });
  const request = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setHealth((previous) => ({ ...previous, status: "checking" }));

    let status: Status = "online";
    try {
      await checkBackendHealth(controller.signal);
    } catch {
      status = "offline";
    }
    if (!controller.signal.aborted) {
      setHealth({ status, checkedAt: new Date() });
    }
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(refresh, 0);
    const interval = window.setInterval(refresh, 30_000);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(interval);
      request.current?.abort();
    };
  }, [refresh]);

  return <BackendContext.Provider value={{ ...health, refresh }}>{children}</BackendContext.Provider>;
}

function useBackendStatus() {
  const health = useContext(BackendContext);
  if (!health) throw new Error("Backend status requires BackendStatusProvider.");
  return health;
}

const labels = {
  checking: "Checking backend",
  online: "Backend connected",
  offline: "Backend unavailable",
};

export function BackendStatusBadge() {
  const { status } = useBackendStatus();
  return (
    <span className={"status-pill status-" + status} role="status">
      <span className="status-dot" />
      {labels[status]}
    </span>
  );
}

export function BackendStatusCard() {
  const { status, checkedAt, refresh } = useBackendStatus();
  const StatusIcon = status === "online" ? CircleCheck : status === "offline" ? CircleAlert : LoaderCircle;

  return (
    <div className="surface connection-card">
      <div className="connection-title">
        <span className="icon-tile"><Server size={21} aria-hidden="true" /></span>
        <div>
          <h3>Backend API</h3>
          <div className={"connection-state status-" + status}>
            <StatusIcon size={14} className={status === "checking" ? "animate-spin" : undefined} aria-hidden="true" />
            {status === "online" ? "Operational" : status === "offline" ? "Unreachable" : "Checking connection…"}
          </div>
        </div>
      </div>
      <div className="connection-detail">
        <span>Health endpoint</span>
        <code title={healthUrl}>{healthUrl}</code>
      </div>
      <div className="connection-detail">
        <span>Last checked</span>
        {checkedAt ? <time dateTime={checkedAt.toISOString()}>{checkedAt.toLocaleTimeString()}</time> : <span>Awaiting check</span>}
      </div>
      <button type="button" className="secondary-button" onClick={refresh} disabled={status === "checking"}>
        <RefreshCw size={15} aria-hidden="true" />
        Check again
      </button>
      {status === "offline" && (
        <p className="connection-error">The health check failed. Confirm FastAPI is running and the browser origin is allowed, then try again.</p>
      )}
    </div>
  );
}
