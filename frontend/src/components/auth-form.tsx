"use client";

import { ArrowRight, Eye, EyeOff, LoaderCircle, LockKeyhole, Mail, UserRound } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { requestAuth } from "@/lib/api";

function errorMessage(status: number) {
  switch (status) {
    case 401: return "Incorrect email or password. Please try again.";
    case 409: return "This email is unavailable. Sign in or use a different address.";
    case 422: return "Check your email and the fields above, then try again.";
    case 429: return "Too many attempts. Please try again in five minutes.";
    default: return "Unable to reach the sign-in service. Please try again.";
  }
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const registering = mode === "register";
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    const fields = new FormData(event.currentTarget);
    const email = String(fields.get("email")).trim();
    const password = String(fields.get("password"));
    const displayName = String(fields.get("display_name") ?? "").trim();
    if (registering && (!displayName || !password.trim())) {
      setError("Enter your name and a password containing more than spaces.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const response = await requestAuth(mode, registering
        ? { display_name: displayName, email, password }
        : { email, password });
      if (response.ok) {
        window.location.replace("/");
        return;
      }
      setError(errorMessage(response.status));
    } catch {
      setError(errorMessage(503));
    }
    setSubmitting(false);
  }

  return (
    <>
      <h1>{registering ? "Create an account" : "Welcome back"}</h1>
      <p className="auth-intro">{registering
        ? "Join the SupplyGuard AI workspace as an Analyst."
        : "Sign in to your SupplyGuard AI workspace."}</p>
      <form onSubmit={submit} method="post">
        {registering && (
          <div>
            <label htmlFor="display_name">Full name</label>
            <div className="auth-input">
              <UserRound size={18} aria-hidden="true" />
              <input id="display_name" name="display_name" autoComplete="name"
                placeholder="Your full name" required maxLength={120} />
            </div>
          </div>
        )}
        <div>
          <label htmlFor="email">Email address</label>
          <div className="auth-input">
            <Mail size={18} aria-hidden="true" />
            <input id="email" name="email" type="email" autoComplete="username"
              placeholder="you@company.com" required maxLength={254} />
          </div>
        </div>
        <div>
          <label htmlFor="password">Password</label>
          <div className="auth-input">
            <LockKeyhole size={18} aria-hidden="true" />
            <input id="password" name="password" type={showPassword ? "text" : "password"}
              placeholder={registering ? "Create a password" : "Enter your password"}
              autoComplete={registering ? "new-password" : "current-password"}
              aria-describedby={registering ? "password-help" : undefined}
              minLength={registering ? 15 : 1} maxLength={128} required />
            <button type="button" onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}>
              {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
            </button>
          </div>
          {registering && <p id="password-help">Use 15 to 128 characters.</p>}
        </div>
        {error && <p className="auth-alert" role="alert">{error}</p>}
        <button type="submit" className="auth-submit" disabled={submitting}>
          {submitting ? <LoaderCircle className="animate-spin" size={19} aria-hidden="true" /> : null}
          {registering ? "Create account" : "Sign in"}
          {!submitting && <ArrowRight size={18} aria-hidden="true" />}
        </button>
      </form>
      <p className="auth-switch">
        {registering ? "Already have an account?" : "New to SupplyGuard AI?"}{" "}
        <Link href={registering ? "/login" : "/register"}>{registering ? "Sign in" : "Create an account"}</Link>
      </p>
    </>
  );
}
