import type { ReactNode } from "react";
import { CommitteeShell } from "@/components/committee-shell";
import "./shell.css";

export default function CommitteeLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <CommitteeShell>{children}</CommitteeShell>;
}
