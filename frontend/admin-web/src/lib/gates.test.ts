import { describe, expect, it, vi } from "vitest";
import { createApiClient } from "./api-client";
import { listGateDevices, listGates, saveGate } from "./gates";
import { createFakeFetch, type FakeResponse } from "@/test-support/fake-fetch";

const GATE = { id: 2, name: "Main entrance", type: "resident", created_at: "2026-12-01T08:00:00Z" };
const DEVICE = { id: 7, gate_id: 2, name: "Pi at main", revoked_at: null, created_at: "2026-12-02T09:30:00Z" };

function clientAnswering(responses: Record<string, FakeResponse>) {
  const fake = createFakeFetch(responses);
  const client = createApiClient({ baseUrl: "http://api.test", fetcher: fake.fetcher, onSessionExpired: vi.fn() });
  return { client, calls: fake.calls };
}

describe("gates api", () => {
  it("reads gates and devices into camel-cased records", async () => {
    const { client } = clientAnswering({
      "/gates": { status: 200, body: [GATE] },
      "/gate-devices": { status: 200, body: [DEVICE, { ...DEVICE, id: 8, revoked_at: "2026-12-03T10:00:00Z" }] },
    });
    expect(await listGates(client)).toEqual([{ id: 2, name: "Main entrance", type: "resident", createdAt: "2026-12-01T08:00:00Z" }]);
    expect(await listGateDevices(client)).toEqual([
      { id: 7, gateId: 2, name: "Pi at main", revokedAt: null, createdAt: "2026-12-02T09:30:00Z" },
      { id: 8, gateId: 2, name: "Pi at main", revokedAt: "2026-12-03T10:00:00Z", createdAt: "2026-12-02T09:30:00Z" },
    ]);
  });

  it("refuses a gate with a type the page does not know", async () => {
    const { client } = clientAnswering({ "/gates": { status: 200, body: [{ ...GATE, type: "service" }] } });
    await expect(listGates(client)).rejects.toThrow("unexpected shape");
  });

  it("refuses a device whose timestamps are not dates", async () => {
    const { client } = clientAnswering({ "/gate-devices": { status: 200, body: [{ ...DEVICE, created_at: "yesterday" }] } });
    await expect(listGateDevices(client)).rejects.toThrow("unexpected shape");
  });

  it("creates a gate with POST and edits one with PUT", async () => {
    const { client, calls } = clientAnswering({
      "/gates": { status: 201, body: GATE },
      "/gates/2": { status: 200, body: { ...GATE, type: "visitor" } },
    });
    await saveGate(client, { name: "Main entrance", type: "resident" });
    const edited = await saveGate(client, { name: "Main entrance", type: "visitor" }, 2);
    expect(calls.map((call) => [call.init.method, new URL(call.url).pathname])).toEqual([
      ["POST", "/gates"],
      ["PUT", "/gates/2"],
    ]);
    expect(calls[1].init.body).toBe('{"name":"Main entrance","type":"visitor"}');
    expect(edited.type).toBe("visitor");
  });

  it("surfaces the api's conflict reason when a gate name is taken", async () => {
    const { client } = clientAnswering({ "/gates": { status: 409, body: { detail: "a gate with this name already exists" } } });
    await expect(saveGate(client, { name: "Main entrance", type: "resident" })).rejects.toThrow("a gate with this name already exists");
  });
});
