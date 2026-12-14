"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, BookOpen, ChevronRight, Layers3, Menu, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { BackendStatusBadge, BackendStatusProvider } from "@/components/backend-status";
import { apiDocsUrl, type SessionInfo } from "@/lib/api";
import { AccountMenu } from "@/components/account-menu";
import { dashboard, getSection, navigationGroups } from "@/lib/navigation";

type NavigationItem = Pick<typeof dashboard, "slug" | "label" | "icon">;

function Sidebar({ active, workspaces, onNavigate }: { active: string; workspaces: string[]; onNavigate?: () => void }) {
  function renderLink(item: NavigationItem) {
    const Icon = item.icon;
    return (
      <Link
        key={item.label}
        href={"/" + item.slug}
        aria-current={item.slug === active ? "page" : undefined}
        className="sidebar-link"
        title={item.label}
        onClick={onNavigate}
      >
        <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
        <span>{item.label}</span>
      </Link>
    );
  }

  return (
    <>
      <Link href="/" className="brand" aria-label="SupplyGuard AI dashboard" onClick={onNavigate}>
        <span className="brand-icon"><Layers3 size={22} strokeWidth={2} aria-hidden="true" /></span>
        <span className="brand-copy">
          <strong>SupplyGuard AI</strong>
          <span>OPERATIONS WORKSPACE</span>
        </span>
      </Link>
      <nav className="sidebar-navigation" aria-label="Workspace">
        {renderLink(dashboard)}
        {navigationGroups.map((group) => {
          const items = group.items.filter(({ slug }) => workspaces.includes(slug));
          if (!items.length) return null;
          return (
            <div className="sidebar-group" key={group.label}>
              <div className="sidebar-group-label">{group.label}</div>
              {items.map(renderLink)}
            </div>
          );
        })}
      </nav>
    </>
  );
}

export function WorkspaceShell({ children, session }: { children: ReactNode; session: SessionInfo }) {
  const pathname = usePathname();
  const slug = pathname.split("/")[1];
  const active = slug === "dashboard" ? "" : slug;
  const title = active ? getSection(active)?.label ?? "Page not found" : dashboard.label;
  const [collapsed, setCollapsed] = useState(false);
  const drawer = useRef<HTMLDialogElement>(null);

  return (
    <BackendStatusProvider>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <div className="workspace-shell" data-collapsed={collapsed}>
        <aside id="desktop-sidebar" className="sidebar desktop-sidebar">
          <Sidebar active={active} workspaces={session.workspaces} />
        </aside>
        <dialog className="sidebar mobile-drawer" ref={drawer} aria-label="Workspace navigation">
          <button type="button" className="icon-button drawer-close" aria-label="Close navigation" onClick={() => drawer.current?.close()}>
            <X size={20} aria-hidden="true" />
          </button>
          <Sidebar active={active} workspaces={session.workspaces} onNavigate={() => drawer.current?.close()} />
        </dialog>
        <div className="workspace-main">
          <header className="topbar">
            <div className="topbar-location">
              <button
                type="button"
                className="icon-button desktop-toggle"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                aria-expanded={!collapsed}
                aria-controls="desktop-sidebar"
                onClick={() => setCollapsed(!collapsed)}
              >
                {collapsed ? <PanelLeftOpen size={19} aria-hidden="true" /> : <PanelLeftClose size={19} aria-hidden="true" />}
              </button>
              <button type="button" className="icon-button mobile-toggle" aria-label="Open navigation" aria-haspopup="dialog" onClick={() => drawer.current?.showModal()}>
                <Menu size={20} aria-hidden="true" />
              </button>
              <span className="breadcrumb-parent">Workspace</span>
              <ChevronRight size={14} className="breadcrumb-chevron" aria-hidden="true" />
              <span className="breadcrumb-current">{title}</span>
            </div>
            <div className="topbar-actions">
              <a className="documentation-link" href={apiDocsUrl} target="_blank" rel="noreferrer" aria-label="API docs (opens in a new tab)" title="API docs">
                <BookOpen size={16} aria-hidden="true" />
                <span>API docs</span>
                <ArrowUpRight size={13} className="documentation-arrow" aria-hidden="true" />
              </a>
              <BackendStatusBadge />
              <AccountMenu session={session} />
            </div>
          </header>
          <main id="main-content" className="main-content" tabIndex={-1}>{children}</main>
        </div>
      </div>
    </BackendStatusProvider>
  );
}
