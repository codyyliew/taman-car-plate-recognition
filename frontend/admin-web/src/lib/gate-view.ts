import type { Gate, GateDevice } from "./gates";

export type GateDirectory = { gates: Gate[]; devices: GateDevice[] };

export type GateDirectoryState =
  | { kind: "loading" }
  | { kind: "failed"; message: string }
  | { kind: "loaded"; directory: GateDirectory };

export type DeviceHealth = { kind: "revoked"; revokedAt: string } | { kind: "no-heartbeat" };

export type DeviceRow = { device: GateDevice; health: DeviceHealth };

export type GateRow = {
  gate: Gate;
  devices: DeviceRow[];
  staleDeviceCount: number;
  hasActiveDevice: boolean;
};

export type GateDirectoryView =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "empty" }
  | { kind: "list"; rows: GateRow[]; flaggedGateCount: number };

export function healthOf(device: GateDevice): DeviceHealth {
  if (device.revokedAt !== null) {
    return { kind: "revoked", revokedAt: device.revokedAt };
  }
  return { kind: "no-heartbeat" };
}

export function isStale(health: DeviceHealth): boolean {
  return health.kind === "no-heartbeat";
}

function rowFor(gate: Gate, gateDevices: GateDevice[]): GateRow {
  const devices = gateDevices.map((device) => ({ device, health: healthOf(device) }));
  return {
    gate,
    devices,
    staleDeviceCount: devices.filter((row) => isStale(row.health)).length,
    hasActiveDevice: devices.some((row) => row.health.kind !== "revoked"),
  };
}

export function joinGateRows({ gates, devices }: GateDirectory): GateRow[] {
  const devicesByGate = new Map<number, GateDevice[]>();
  for (const device of devices) {
    devicesByGate.set(device.gateId, [...(devicesByGate.get(device.gateId) ?? []), device]);
  }
  return gates.map((gate) => rowFor(gate, devicesByGate.get(gate.id) ?? []));
}

export function needsAttention(row: GateRow): boolean {
  return row.staleDeviceCount > 0 || !row.hasActiveDevice;
}

export function viewForGates(state: GateDirectoryState): GateDirectoryView {
  if (state.kind !== "loaded") {
    return state.kind === "loading" ? state : { kind: "error", message: state.message };
  }
  const rows = joinGateRows(state.directory);
  if (rows.length === 0) {
    return { kind: "empty" };
  }
  return { kind: "list", rows, flaggedGateCount: rows.filter(needsAttention).length };
}
