import { isRecord } from "./account";
import type { ApiClient } from "./api-client";

export const GATE_TYPES = ["resident", "visitor", "exit"] as const;

export type GateType = (typeof GATE_TYPES)[number];

export type Gate = {
  id: number;
  name: string;
  type: GateType;
  createdAt: string;
};

export type GateFields = Pick<Gate, "name" | "type">;

export type GateDevice = {
  id: number;
  gateId: number;
  name: string;
  revokedAt: string | null;
  createdAt: string;
};

export function isGateType(value: unknown): value is GateType {
  return GATE_TYPES.some((gateType) => gateType === value);
}

function isTimestamp(value: unknown): value is string {
  return typeof value === "string" && !Number.isNaN(Date.parse(value));
}

function parseList<T>(value: unknown, parseItem: (item: unknown) => T): T[] {
  if (!Array.isArray(value)) {
    throw new Error("list response is not an array");
  }
  return value.map(parseItem);
}

export function parseGate(value: unknown): Gate {
  if (!isRecord(value)) {
    throw new Error("gate response is not an object");
  }
  const { id, name, type, created_at: createdAt } = value;
  if (typeof id !== "number" || typeof name !== "string" || !isGateType(type) || !isTimestamp(createdAt)) {
    throw new Error("gate response has an unexpected shape");
  }
  return { id, name, type, createdAt };
}

export function parseGateDevice(value: unknown): GateDevice {
  if (!isRecord(value)) {
    throw new Error("gate device response is not an object");
  }
  const { id, gate_id: gateId, name, revoked_at: revokedAt, created_at: createdAt } = value;
  const hasExpectedShape =
    typeof id === "number" &&
    typeof gateId === "number" &&
    typeof name === "string" &&
    (revokedAt === null || isTimestamp(revokedAt)) &&
    isTimestamp(createdAt);
  if (!hasExpectedShape) {
    throw new Error("gate device response has an unexpected shape");
  }
  return { id, gateId, name, revokedAt, createdAt };
}

export async function listGates(client: ApiClient): Promise<Gate[]> {
  const response = await client.request("/gates");
  return parseList(await response.json(), parseGate);
}

export async function listGateDevices(client: ApiClient): Promise<GateDevice[]> {
  const response = await client.request("/gate-devices");
  return parseList(await response.json(), parseGateDevice);
}

export async function saveGate(client: ApiClient, fields: GateFields, gateId?: number): Promise<Gate> {
  const path = gateId === undefined ? "/gates" : `/gates/${gateId}`;
  const method = gateId === undefined ? "POST" : "PUT";
  const response = await client.request(path, { method, body: { name: fields.name, type: fields.type } });
  return parseGate(await response.json());
}
