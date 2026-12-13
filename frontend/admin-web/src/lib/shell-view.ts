import type { Account } from "./account";

export type ShellView =
  | { kind: "checking" }
  | { kind: "unreachable" }
  | { kind: "committee"; account: Account }
  | { kind: "not-committee"; account: Account };

export function viewForAccount(account: Account): ShellView {
  return account.role === "committee" ? { kind: "committee", account } : { kind: "not-committee", account };
}
