"use client";

import { useEffect, useRef, useState } from "react";
import { ChevronDown, LogOut } from "lucide-react";
import { requestAuth, roleNames, type SessionInfo } from "@/lib/api";

export function AccountMenu({ session }: { session: SessionInfo }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const menu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    let active = true;
    async function recheck() {
      try {
        const response = await requestAuth("me");
        if (response.status === 401 && active) window.location.replace("/login");
        if (!response.ok) return;
        const current: SessionInfo = await response.json();
        if (active && (current.id !== session.id || current.role !== session.role ||
            current.expires_at !== session.expires_at)) window.location.reload();
      } catch {
        // A temporary outage does not extend the expiration deadline.
      }
    }
    const expire = window.setTimeout(() => window.location.replace("/login"),
      Math.max(0, session.expires_at * 1000 - Date.now()));
    const interval = window.setInterval(recheck, 60_000);
    window.addEventListener("focus", recheck);
    window.addEventListener("pageshow", recheck);
    return () => {
      active = false;
      window.clearTimeout(expire);
      window.clearInterval(interval);
      window.removeEventListener("focus", recheck);
      window.removeEventListener("pageshow", recheck);
    };
  }, [session]);

  async function logout() {
    setBusy(true);
    setError(false);
    try {
      const response = await requestAuth("logout");
      if (!response.ok) throw new Error();
      window.location.replace("/login");
    } catch {
      setError(true);
      setBusy(false);
    }
  }

  return (
    <details
      className="account" ref={menu}
      onKeyDown={(event) => {
        if (event.key === "Escape" && menu.current) {
          menu.current.open = false;
          menu.current.querySelector("summary")?.focus();
        }
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
      }}
    >
      <summary aria-label="Account menu">
        <span>{session.display_name.slice(0, 1).toUpperCase()}</span>
        <ChevronDown size={14} aria-hidden="true" />
      </summary>
      <div className="account-panel surface">
        <strong>{session.display_name}</strong>
        <span>{roleNames[session.role]}</span>
        <button type="button" onClick={logout} disabled={busy}>
          <LogOut size={16} aria-hidden="true" />{busy ? "Signing out…" : "Sign out"}
        </button>
        {error && <p role="alert">Sign-out failed. Check the connection and retry.</p>}
      </div>
    </details>
  );
}
