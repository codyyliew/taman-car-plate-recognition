import { ApiError, UnauthenticatedError } from "./api-client";
import type { Household, Vehicle } from "./registry";

export const ROWS_PER_PAGE = 50;

export type HouseholdRow = { household: Household; vehicles: Vehicle[] };

export type Registry = { households: Household[]; vehicles: Vehicle[] };

export type RegistryState =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "loaded"; registry: Registry };

export type RegistryView =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "empty" }
  | { kind: "no-matches"; query: string }
  | { kind: "list"; rows: HouseholdRow[]; matchCount: number; hiddenCount: number };

export type ListRequest = { query: string; visibleLimit: number };

export function normaliseSearchText(text: string): string {
  return text.toUpperCase().replace(/[^A-Z0-9]/g, "");
}

export function joinHouseholdRows({ households, vehicles }: Registry): HouseholdRow[] {
  const vehiclesByHousehold = new Map<number, Vehicle[]>();
  for (const vehicle of vehicles) {
    const householdVehicles = vehiclesByHousehold.get(vehicle.householdId) ?? [];
    householdVehicles.push(vehicle);
    vehiclesByHousehold.set(vehicle.householdId, householdVehicles);
  }
  return households.map((household) => ({ household, vehicles: vehiclesByHousehold.get(household.id) ?? [] }));
}

function rowMatches(row: HouseholdRow, searchText: string): boolean {
  if (normaliseSearchText(row.household.unit).includes(searchText)) {
    return true;
  }
  return row.vehicles.some((vehicle) => normaliseSearchText(vehicle.plate).includes(searchText));
}

export function filterHouseholdRows(rows: HouseholdRow[], query: string): HouseholdRow[] {
  const searchText = normaliseSearchText(query);
  return searchText ? rows.filter((row) => rowMatches(row, searchText)) : rows;
}

export function viewForRegistry(state: RegistryState, { query, visibleLimit }: ListRequest): RegistryView {
  if (state.kind !== "loaded") {
    return state.kind === "loading" ? state : { kind: "error", message: state.message };
  }
  const rows = joinHouseholdRows(state.registry);
  if (rows.length === 0) {
    return { kind: "empty" };
  }
  const matches = filterHouseholdRows(rows, query);
  if (matches.length === 0) {
    return { kind: "no-matches", query };
  }
  const visibleRows = matches.slice(0, visibleLimit);
  return { kind: "list", rows: visibleRows, matchCount: matches.length, hiddenCount: matches.length - visibleRows.length };
}

export function describeRegistryError(error: unknown): string {
  if (error instanceof UnauthenticatedError) {
    return "Your session expired. Sign in again.";
  }
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof TypeError) {
    return "Cannot reach the server. Check the connection and try again.";
  }
  return "Something went wrong. Try again.";
}
