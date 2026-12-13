import { describe, expect, it } from "vitest";
import { isCurrentSection, NAVIGATION_ITEMS } from "./navigation";

describe("navigation", () => {
  it("offers households, events and gates in that order", () => {
    expect(NAVIGATION_ITEMS.map((item) => item.href)).toEqual(["/households", "/events", "/gates"]);
  });

  it("marks a section and its sub-pages as current", () => {
    expect(isCurrentSection("/gates", "/gates")).toBe(true);
    expect(isCurrentSection("/gates/2", "/gates")).toBe(true);
  });

  it("does not mark a section whose name only shares a prefix", () => {
    expect(isCurrentSection("/gateskeeper", "/gates")).toBe(false);
  });
});
