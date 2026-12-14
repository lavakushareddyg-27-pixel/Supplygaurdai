import type { ReactNode } from "react";
import { WorkspaceShell } from "@/components/workspace-shell";
import { requireWorkspace } from "@/lib/session";

export default async function WorkspaceLayout({ children }: { children: ReactNode }) {
  const session = await requireWorkspace("dashboard");
  return <WorkspaceShell session={session}>{children}</WorkspaceShell>;
}
