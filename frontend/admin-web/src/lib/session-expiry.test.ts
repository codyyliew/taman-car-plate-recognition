import { describe, expect, it, vi } from "vitest";
import { notifySessionExpired, subscribeToSessionExpiry } from "./session-expiry";

describe("session expiry", () => {
  it("tells every subscriber until it unsubscribes", () => {
    const listener = vi.fn();
    const unsubscribe = subscribeToSessionExpiry(listener);
    notifySessionExpired();
    unsubscribe();
    notifySessionExpired();
    expect(listener).toHaveBeenCalledOnce();
  });
});
