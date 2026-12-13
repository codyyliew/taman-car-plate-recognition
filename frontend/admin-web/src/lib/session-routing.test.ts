import { describe, expect, it } from "vitest";
import { loginPathAfterSessionLoss, safeReturnPath } from "./session-routing";

describe("loginPathAfterSessionLoss", () => {
  it("sends an unauthenticated visitor to login and back to the page they asked for", () => {
    expect(loginPathAfterSessionLoss("/events", false)).toBe("/login?next=%2Fevents");
  });

  it("tells a signed-in user their session expired", () => {
    expect(loginPathAfterSessionLoss("/gates", true)).toBe("/login?next=%2Fgates&reason=expired");
  });
});

describe("safeReturnPath", () => {
  it("keeps a path inside the app", () => {
    expect(safeReturnPath("/events?gate=1")).toBe("/events?gate=1");
  });

  it.each([
    null,
    "",
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "/login?next=/login",
    "/.//evil.example",
    "/..//evil.example",
    "/a/..//evil.example",
    "/%2e%2e//evil.example",
  ])(
    "falls back to households for %s",
    (requestedPath) => {
      expect(safeReturnPath(requestedPath)).toBe("/households");
    },
  );
});
