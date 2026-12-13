import { describe, expect, it } from "vitest";
import { parseAccount } from "./account";

describe("parseAccount", () => {
  it("maps the api account onto the web account", () => {
    const account = parseAccount({ id: 1, email: "chair@example.com", display_name: "Chair", role: "committee" });
    expect(account).toEqual({ id: 1, email: "chair@example.com", displayName: "Chair", role: "committee" });
  });

  it("refuses an unknown role", () => {
    expect(() => parseAccount({ id: 1, email: "a@b", display_name: "A", role: "admin" })).toThrow("unexpected shape");
  });

  it("refuses a response that is not an object", () => {
    expect(() => parseAccount(null)).toThrow("not an object");
  });
});
