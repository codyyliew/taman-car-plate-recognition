"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { apiClient } from "@/lib/api";
import { describeSignInError, signIn } from "@/lib/auth";
import { safeReturnPath } from "@/lib/session-routing";

function readField(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const hasSessionExpired = searchParams.get("reason") === "expired";

  async function signInWithForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      await signIn(apiClient, { email: readField(form, "email"), password: readField(form, "password") });
      router.replace(safeReturnPath(searchParams.get("next")));
    } catch (error) {
      setErrorMessage(describeSignInError(error));
      setIsSubmitting(false);
    }
  }

  return (
    <form className="login-form" onSubmit={signInWithForm}>
      {hasSessionExpired && !errorMessage && <p className="notice">Your session expired. Sign in again.</p>}
      {errorMessage && <p className="notice notice-error" role="alert">{errorMessage}</p>}
      <LoginField name="email" label="Email" type="email" autoComplete="username" />
      <LoginField name="password" label="Password" type="password" autoComplete="current-password" />
      <button className="button button-primary" type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}

type LoginFieldProps = {
  name: string;
  label: string;
  type: "email" | "password";
  autoComplete: string;
};

function LoginField({ name, label, type, autoComplete }: LoginFieldProps) {
  return (
    <label className="login-field">
      {label}
      <input name={name} type={type} autoComplete={autoComplete} required autoFocus={type === "email"} />
    </label>
  );
}
