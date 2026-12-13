import { describe, expect, it } from "vitest";
import type { Account } from "./account";
import { viewForAccount } from "./shell-view";

const account: Account = { id: 1, email: "person@example.com", displayName: "Person", role: "committee" };

describe("viewForAccount", () => {
  it("opens the committee shell for a committee member", () => {
    expect(viewForAccount(account).kind).toBe("committee");
  });

  it("keeps a guard out of the committee shell", () => {
    expect(viewForAccount({ ...account, role: "guard" }).kind).toBe("not-committee");
  });
});
