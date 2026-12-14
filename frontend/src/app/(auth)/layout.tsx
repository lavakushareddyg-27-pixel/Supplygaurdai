import { Layers3 } from "lucide-react";
import Image from "next/image";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { currentSession } from "@/lib/session";
import port from "../port.png";
import "./auth.css";

export default async function AuthLayout({ children }: { children: ReactNode }) {
  const session = await currentSession();
  if (session) redirect("/");

  return (
    <main className="auth-page">
      <div className="auth-cover">
        <Image src={port} alt="" fill preload sizes="(max-width: 760px) 100vw, 49vw" />
        <div className="auth-brand">
          <span className="brand-icon"><Layers3 size={25} aria-hidden="true" /></span>
          SupplyGuard AI
        </div>
      </div>
      <div className="auth-form-side">
        <div className="auth-content">
          {session === undefined &&
            <p className="auth-alert" role="alert">Your session could not be verified. Check the API connection and retry.</p>}
          {children}
        </div>
      </div>
    </main>
  );
}
