import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { PageHeading } from "@/components/page-content";
import { Automation } from "@/components/automation";
import { getSection } from "@/lib/navigation";
import { requireWorkspace } from "@/lib/session";
import { Catalog } from "@/components/catalog/catalog";
import { Inventory } from "@/components/inventory/inventory";
import { Orders } from "@/components/orders/orders";
import { Disruptions } from "@/components/disruptions/disruptions";
import { Procurement } from "@/components/procurement/procurement";
import { Negotiations } from "@/components/procurement/negotiations";
import { Documents } from "@/components/documents/documents";
import { Reporting } from "@/components/reporting";

type PageProps = { params: Promise<{ section: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { section } = await params;
  return { title: getSection(section)?.label ?? "Page not found" };
}

export default async function SectionPage({ params }: PageProps) {
  const { section } = await params;
  const item = getSection(section);
  if (!item) notFound();
  const session = await requireWorkspace(section);
  if (section === "analytics" || section === "reports") {
    return <Reporting key={section} reports={section === "reports"} />;
  }
  const canManage = session.role === "administrator" || session.role === "procurement_manager";
  if (section === "inventory") return <Inventory canManage={canManage} />;
  if (section === "orders") return <Orders canManage={canManage} />;
  if (section === "procurement") return <Procurement />;
  if (section === "negotiations") return <Negotiations />;
  if (section === "documents") return <Documents />;
  if (section === "disruptions" || section === "agent-activity") {
    return <Disruptions key={section} activity={section === "agent-activity"} canManage={canManage} />;
  }
  if (section === "suppliers" || section === "products") {
    return <Catalog key={section} section={section} canManage={canManage} />;
  }

  if (section === "settings" && session.role === "administrator") {
    return <><PageHeading title="Settings" description="Check Groq connectivity and review internal automation."/><Automation/></>;
  }
  notFound();
}
