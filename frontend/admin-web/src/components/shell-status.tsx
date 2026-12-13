import type { ReactNode } from "react";

type ShellStatusProps = {
  title: string;
  children: ReactNode;
};

export function ShellStatus({ title, children }: ShellStatusProps) {
  return (
    <main className="shell-status">
      <h1>{title}</h1>
      {children}
    </main>
  );
}
