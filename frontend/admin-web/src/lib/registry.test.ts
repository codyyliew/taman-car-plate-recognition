import { describe, expect, it, vi } from "vitest";
import { createApiClient } from "./api-client";
import { importVehicles, listHouseholds, listVehicles, saveHousehold, saveVehicle } from "./registry";
import { createFakeFetch, type FakeResponse } from "@/test-support/fake-fetch";

const HOUSEHOLD = { id: 3, unit: "A-1", contact_name: "Aminah", contact_phone: null };
const VEHICLE = { id: 9, household_id: 3, plate: "WXY 1234", plate_normalised: "WXY1234", is_active: true };

function clientAnswering(responses: Record<string, FakeResponse>) {
  const fake = createFakeFetch(responses);
  const client = createApiClient({ baseUrl: "http://api.test", fetcher: fake.fetcher, onSessionExpired: vi.fn() });
  return { client, calls: fake.calls };
}

describe("registry api", () => {
  it("reads households and vehicles into camel-cased records", async () => {
    const { client } = clientAnswering({
      "/households": { status: 200, body: [HOUSEHOLD] },
      "/vehicles": { status: 200, body: [VEHICLE] },
    });
    expect(await listHouseholds(client)).toEqual([{ id: 3, unit: "A-1", contactName: "Aminah", contactPhone: null }]);
    expect(await listVehicles(client)).toEqual([
      { id: 9, householdId: 3, plate: "WXY 1234", plateNormalised: "WXY1234", isActive: true },
    ]);
  });

  it("refuses a list response with an unexpected shape", async () => {
    const { client } = clientAnswering({ "/households": { status: 200, body: [{ id: "3" }] } });
    await expect(listHouseholds(client)).rejects.toThrow("unexpected shape");
  });

  it("creates a household with POST and replaces one with PUT", async () => {
    const { client, calls } = clientAnswering({
      "/households": { status: 201, body: HOUSEHOLD },
      "/households/3": { status: 200, body: HOUSEHOLD },
    });
    const fields = { unit: "A-1", contactName: "Aminah", contactPhone: null };
    await saveHousehold(client, fields);
    await saveHousehold(client, fields, 3);
    expect(calls.map((call) => [call.init.method, new URL(call.url).pathname])).toEqual([
      ["POST", "/households"],
      ["PUT", "/households/3"],
    ]);
    expect(calls[0].init.body).toBe('{"unit":"A-1","contact_name":"Aminah","contact_phone":null}');
  });

});

describe("registry api changes", () => {
  it("deactivates a plate by replacing it with is_active false", async () => {
    const { client, calls } = clientAnswering({ "/vehicles/9": { status: 200, body: { ...VEHICLE, is_active: false } } });
    const saved = await saveVehicle(client, { householdId: 3, plate: "WXY 1234", isActive: false }, 9);
    expect(saved.isActive).toBe(false);
    expect(calls[0].init.body).toBe('{"household_id":3,"plate":"WXY 1234","is_active":false}');
  });

  it("uploads CSV text and returns every skipped row with its reason", async () => {
    const report = { imported: 1, households_created: 1, skipped: [{ row: 3, reason: "plate: Field required" }] };
    const { client, calls } = clientAnswering({ "/vehicles/import": { status: 200, body: report } });
    const result = await importVehicles(client, "unit,plate\nA-1,WXY1\nA-2,\n");
    expect(calls[0].init.body).toBe("unit,plate\nA-1,WXY1\nA-2,\n");
    expect(result).toEqual({ imported: 1, householdsCreated: 1, skipped: [{ row: 3, reason: "plate: Field required" }] });
  });
});
