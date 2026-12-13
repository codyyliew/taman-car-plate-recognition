import type { Metadata } from "next";
import { Suspense } from "react";
import { LoginForm } from "@/components/login-form";
import "./login.css";

export const metadata: Metadata = {
  title: "Sign in · Taman gate admin",
};

export default function LoginPage() {
  return (
    <main className="login">
      <h1>Taman gate admin</h1>
      <Suspense fallback={null}>
        <LoginForm />
      </Suspense>
    </main>
  );
}
