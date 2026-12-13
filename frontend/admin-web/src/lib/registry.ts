import { isRecord } from "./account";
import type { ApiClient } from "./api-client";

export type Household = {
  id: number;
  unit: string;
  contactName: string | null;
  contactPhone: string | null;
};

export type HouseholdFields = Omit<Household, "id">;

export type Vehicle = {
  id: number;
  householdId: number;
  plate: string;
  plateNormalised: string;
  isActive: boolean;
};

export type VehicleFields = Pick<Vehicle, "householdId" | "plate" | "isActive">;

export type SkippedRow = { row: number; reason: string };

export type ImportReport = {
  imported: number;
  householdsCreated: number;
  skipped: SkippedRow[];
};

function isOptionalText(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function parseList<T>(value: unknown, parseItem: (item: unknown) => T): T[] {
  if (!Array.isArray(value)) {
    throw new Error("list response is not an array");
  }
  return value.map(parseItem);
}

export function parseHousehold(value: unknown): Household {
  if (!isRecord(value)) {
    throw new Error("household response is not an object");
  }
  const { id, unit, contact_name: contactName, contact_phone: contactPhone } = value;
  if (typeof id !== "number" || typeof unit !== "string" || !isOptionalText(contactName) || !isOptionalText(contactPhone)) {
    throw new Error("household response has an unexpected shape");
  }
  return { id, unit, contactName, contactPhone };
}

export function parseVehicle(value: unknown): Vehicle {
  if (!isRecord(value)) {
    throw new Error("vehicle response is not an object");
  }
  const { id, household_id: householdId, plate, plate_normalised: plateNormalised, is_active: isActive } = value;
  const hasExpectedShape =
    typeof id === "number" &&
    typeof householdId === "number" &&
    typeof plate === "string" &&
    typeof plateNormalised === "string" &&
    typeof isActive === "boolean";
  if (!hasExpectedShape) {
    throw new Error("vehicle response has an unexpected shape");
  }
  return { id, householdId, plate, plateNormalised, isActive };
}

function parseSkippedRow(value: unknown): SkippedRow {
  if (!isRecord(value) || typeof value.row !== "number" || typeof value.reason !== "string") {
    throw new Error("skipped row has an unexpected shape");
  }
  return { row: value.row, reason: value.reason };
}

export function parseImportReport(value: unknown): ImportReport {
  if (!isRecord(value)) {
    throw new Error("import report is not an object");
  }
  const { imported, households_created: householdsCreated, skipped } = value;
  if (typeof imported !== "number" || typeof householdsCreated !== "number") {
    throw new Error("import report has an unexpected shape");
  }
  return { imported, householdsCreated, skipped: parseList(skipped, parseSkippedRow) };
}

function householdBody(fields: HouseholdFields) {
  return { unit: fields.unit, contact_name: fields.contactName, contact_phone: fields.contactPhone };
}

function vehicleBody(fields: VehicleFields) {
  return { household_id: fields.householdId, plate: fields.plate, is_active: fields.isActive };
}

export async function listHouseholds(client: ApiClient): Promise<Household[]> {
  const response = await client.request("/households");
  return parseList(await response.json(), parseHousehold);
}

export async function listVehicles(client: ApiClient): Promise<Vehicle[]> {
  const response = await client.request("/vehicles");
  return parseList(await response.json(), parseVehicle);
}

export async function saveHousehold(client: ApiClient, fields: HouseholdFields, householdId?: number): Promise<Household> {
  const path = householdId === undefined ? "/households" : `/households/${householdId}`;
  const method = householdId === undefined ? "POST" : "PUT";
  const response = await client.request(path, { method, body: householdBody(fields) });
  return parseHousehold(await response.json());
}

export async function deleteHousehold(client: ApiClient, householdId: number): Promise<void> {
  await client.request(`/households/${householdId}`, { method: "DELETE" });
}

export async function saveVehicle(client: ApiClient, fields: VehicleFields, vehicleId?: number): Promise<Vehicle> {
  const path = vehicleId === undefined ? "/vehicles" : `/vehicles/${vehicleId}`;
  const method = vehicleId === undefined ? "POST" : "PUT";
  const response = await client.request(path, { method, body: vehicleBody(fields) });
  return parseVehicle(await response.json());
}

export async function importVehicles(client: ApiClient, csvText: string): Promise<ImportReport> {
  const response = await client.request("/vehicles/import", { method: "POST", csvBody: csvText });
  return parseImportReport(await response.json());
}
