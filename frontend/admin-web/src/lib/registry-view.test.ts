import { describe, expect, it } from "vitest";
import { ApiError } from "./api-client";
import type { Household, Vehicle } from "./registry";
import { describeRegistryError, ROWS_PER_PAGE, viewForRegistry, type Registry, type RegistryState } from "./registry-view";

function household(id: number, unit: string): Household {
  return { id, unit, contactName: null, contactPhone: null };
}

function vehicle(id: number, householdId: number, plate: string): Vehicle {
  return { id, householdId, plate, plateNormalised: plate.replace(/\s/g, ""), isActive: true };
}

const REGISTRY: Registry = {
  households: [household(1, "A-1"), household(2, "B-12")],
  vehicles: [vehicle(10, 1, "WXY 1234"), vehicle(11, 2, "JKL 5"), vehicle(12, 1, "ABC 9")],
};

const FIRST_PAGE = { query: "", visibleLimit: ROWS_PER_PAGE };

describe("viewForRegistry", () => {
  it("shows loading until the registry arrives", () => {
    expect(viewForRegistry({ kind: "loading" }, FIRST_PAGE)).toEqual({ kind: "loading" });
  });

  it("shows the error message when loading failed", () => {
    const view = viewForRegistry({ kind: "failed", message: "Cannot reach the server." }, FIRST_PAGE);
    expect(view).toEqual({ kind: "error", message: "Cannot reach the server." });
  });

  it("shows the empty state when no household is registered", () => {
    const view = viewForRegistry({ kind: "loaded", registry: { households: [], vehicles: [] } }, FIRST_PAGE);
    expect(view.kind).toBe("empty");
  });

  it("groups each household with its own plates", () => {
    const view = viewForRegistry({ kind: "loaded", registry: REGISTRY }, FIRST_PAGE);
    if (view.kind !== "list") throw new Error(`expected a list, got ${view.kind}`);
    expect(view.rows.map((row) => [row.household.unit, row.vehicles.map((item) => item.plate)])).toEqual([
      ["A-1", ["WXY 1234", "ABC 9"]],
      ["B-12", ["JKL 5"]],
    ]);
  });

});

describe("viewForRegistry search and paging", () => {
  it("finds a household by plate ignoring spaces and case", () => {
    const view = viewForRegistry({ kind: "loaded", registry: REGISTRY }, { ...FIRST_PAGE, query: "wxy1234" });
    if (view.kind !== "list") throw new Error(`expected a list, got ${view.kind}`);
    expect(view.rows.map((row) => row.household.unit)).toEqual(["A-1"]);
  });

  it("finds a household by unit", () => {
    const view = viewForRegistry({ kind: "loaded", registry: REGISTRY }, { ...FIRST_PAGE, query: "b 12" });
    if (view.kind !== "list") throw new Error(`expected a list, got ${view.kind}`);
    expect(view.rows.map((row) => row.household.unit)).toEqual(["B-12"]);
  });

  it("says nothing matched instead of showing the empty state", () => {
    const view = viewForRegistry({ kind: "loaded", registry: REGISTRY }, { ...FIRST_PAGE, query: "ZZZ" });
    expect(view).toEqual({ kind: "no-matches", query: "ZZZ" });
  });

  it("shows a long list one page at a time and counts the rest", () => {
    const households = Array.from({ length: 120 }, (_, index) => household(index + 1, `U-${index + 1}`));
    const state: RegistryState = { kind: "loaded", registry: { households, vehicles: [] } };
    const firstPage = viewForRegistry(state, FIRST_PAGE);
    const lastPage = viewForRegistry(state, { query: "", visibleLimit: ROWS_PER_PAGE * 3 });
    expect(firstPage).toMatchObject({ kind: "list", matchCount: 120, hiddenCount: 70 });
    expect(firstPage.kind === "list" && firstPage.rows.length).toBe(ROWS_PER_PAGE);
    expect(lastPage).toMatchObject({ kind: "list", matchCount: 120, hiddenCount: 0 });
  });
});

describe("describeRegistryError", () => {
  it("shows the api's reason for a refused change", () => {
    expect(describeRegistryError(new ApiError(409, "this plate is already registered"))).toBe(
      "this plate is already registered",
    );
  });

  it("explains a network failure", () => {
    expect(describeRegistryError(new TypeError("fetch failed"))).toMatch(/Cannot reach the server/);
  });
});
