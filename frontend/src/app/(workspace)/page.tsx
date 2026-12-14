import type { Metadata } from "next";
import Link from "next/link";
import { ArrowDown, ArrowUpRight, Boxes, Building2, ClipboardList, Layers3, Radio, Siren } from "lucide-react";
import { BackendStatusCard } from "@/components/backend-status";
import { PageHeading } from "@/components/page-content";
import { requireWorkspace } from "@/lib/session";

export const metadata: Metadata = { title: "Dashboard" };

const workspaces = [
  { href: "/suppliers", label: "Suppliers", description: "Supplier records and relationships", icon: Building2 },
  { href: "/inventory", label: "Inventory", description: "Stock and location visibility", icon: Boxes },
  { href: "/orders", label: "Orders", description: "Order tracking and fulfilment", icon: ClipboardList },
  { href: "/disruptions", label: "Disruptions", description: "Disruption cases and impact", icon: Siren },
];

export default async function DashboardPage() {
  await requireWorkspace("dashboard");
  return (
    <>
      <PageHeading title="Dashboard" description="Monitor backend availability and open your operations workspaces." />
      <section className="dashboard-hero" aria-labelledby="hero-title">
        <div className="hero-content">
          <div className="hero-label"><Radio size={16} aria-hidden="true" /> SUPPLYGUARD AI</div>
          <h2 id="hero-title">Supply chain<br />operations</h2>
          <p>One workspace for supplier, inventory, order, and disruption workflows.</p>
          <a href="#workspaces" className="hero-action">Explore workspaces <ArrowDown size={15} aria-hidden="true" /></a>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="network-ring ring-outer" />
          <div className="network-ring ring-inner" />
          <div className="network-line line-a" />
          <div className="network-line line-b" />
          <div className="network-line line-c" />
          <div className="network-line line-d" />
          <div className="network-node node-main"><Layers3 size={39} strokeWidth={1.4} /></div>
          <div className="network-node node-a"><Building2 size={22} strokeWidth={1.5} /></div>
          <div className="network-node node-b"><Boxes size={22} strokeWidth={1.5} /></div>
          <div className="network-node node-c"><ClipboardList size={22} strokeWidth={1.5} /></div>
          <div className="network-node node-d"><Siren size={22} strokeWidth={1.5} /></div>
        </div>
      </section>
      <section className="dashboard-section" aria-labelledby="status-title">
        <h2 id="status-title">System status</h2>
        <BackendStatusCard />
      </section>
      <section id="workspaces" className="dashboard-section" aria-labelledby="workspaces-title">
        <h2 id="workspaces-title">Workspaces</h2>
        <div className="workspace-grid">
          {workspaces.map(({ href, label, description, icon: Icon }) => (
            <Link className="surface workspace-card" key={href} href={href}>
              <div className="workspace-card-top">
                <span className="icon-tile"><Icon size={20} aria-hidden="true" /></span>
                <ArrowUpRight size={17} aria-hidden="true" />
              </div>
              <h3>{label}</h3>
              <p>{description}</p>
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
