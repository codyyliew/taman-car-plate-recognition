import { describe, expect, it } from "vitest";
import type { Gate, GateDevice } from "./gates";
import { viewForGates, type GateDirectory } from "./gate-view";

function gate(id: number, name: string): Gate {
  return { id, name, type: "resident", createdAt: "2026-12-01T08:00:00Z" };
}

function device(id: number, gateId: number, revokedAt: string | null = null): GateDevice {
  return { id, gateId, name: `Device ${id}`, revokedAt, createdAt: "2026-12-02T08:00:00Z" };
}

function listOf(directory: GateDirectory) {
  const view = viewForGates({ kind: "loaded", directory });
  if (view.kind !== "list") throw new Error(`expected a list, got ${view.kind}`);
  return view;
}

describe("viewForGates", () => {
  it("shows loading until the gates arrive", () => {
    expect(viewForGates({ kind: "loading" })).toEqual({ kind: "loading" });
  });

  it("shows the error message when loading failed", () => {
    expect(viewForGates({ kind: "failed", message: "Cannot reach the server." })).toEqual({ kind: "error", message: "Cannot reach the server." });
  });

  it("shows the empty state when no gate exists", () => {
    expect(viewForGates({ kind: "loaded", directory: { gates: [], devices: [] } }).kind).toBe("empty");
  });

  it("groups each gate with its own devices", () => {
    const view = listOf({ gates: [gate(1, "Main"), gate(2, "Back")], devices: [device(10, 2), device(11, 1), device(12, 2)] });
    expect(view.rows.map((row) => [row.gate.name, row.devices.map((item) => item.device.id)])).toEqual([
      ["Main", [11]],
      ["Back", [10, 12]],
    ]);
  });
});

describe("viewForGates device health", () => {
  it("flags an active device with no heartbeat on record as stale", () => {
    const [row] = listOf({ gates: [gate(1, "Main")], devices: [device(10, 1)] }).rows;
    expect(row.devices[0].health).toEqual({ kind: "no-heartbeat" });
    expect(row.staleDeviceCount).toBe(1);
  });

  it("does not count a revoked device as stale", () => {
    const [row] = listOf({ gates: [gate(1, "Main")], devices: [device(10, 1, "2026-12-03T10:00:00Z")] }).rows;
    expect(row.devices[0].health).toEqual({ kind: "revoked", revokedAt: "2026-12-03T10:00:00Z" });
    expect(row.staleDeviceCount).toBe(0);
  });

  it("flags a gate left with no active device", () => {
    const view = listOf({ gates: [gate(1, "Main"), gate(2, "Back")], devices: [device(10, 1, "2026-12-03T10:00:00Z")] });
    expect(view.rows.map((row) => row.hasActiveDevice)).toEqual([false, false]);
    expect(view.flaggedGateCount).toBe(2);
  });
});
