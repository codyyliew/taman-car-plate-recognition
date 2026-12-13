import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient, UnauthenticatedError } from "./api-client";
import { createFakeFetch, type FakeResponse } from "@/test-support/fake-fetch";

function clientAnswering(responses: Record<string, FakeResponse>) {
  const fake = createFakeFetch(responses);
  const onSessionExpired = vi.fn();
  const client = createApiClient({ baseUrl: "http://api.test", fetcher: fake.fetcher, onSessionExpired });
  return { client, calls: fake.calls, onSessionExpired };
}

describe("createApiClient", () => {
  it("sends the session cookie and a JSON body to the api", async () => {
    const { client, calls } = clientAnswering({ "/things": { status: 200, body: {} } });
    await client.request("/things", { method: "POST", body: { name: "gate" } });
    expect(calls[0].url).toBe("http://api.test/things");
    expect(calls[0].init).toMatchObject({ method: "POST", credentials: "include", body: '{"name":"gate"}' });
  });

  it("sends CSV text as-is with a CSV content type", async () => {
    const { client, calls } = clientAnswering({ "/things": { status: 200, body: {} } });
    await client.request("/things", { method: "POST", csvBody: "unit,plate\nA-1,WXY 1234\n" });
    expect(calls[0].init.body).toBe("unit,plate\nA-1,WXY 1234\n");
    expect(calls[0].init.headers).toEqual({ "content-type": "text/csv; charset=utf-8" });
  });

  it("reports an expired session when a signed-in request gets 401", async () => {
    const { client, onSessionExpired } = clientAnswering({ "/things": { status: 401 } });
    await expect(client.request("/things")).rejects.toBeInstanceOf(UnauthenticatedError);
    expect(onSessionExpired).toHaveBeenCalledOnce();
  });

  it("does not report an expired session for a request made without a session", async () => {
    const { client, onSessionExpired } = clientAnswering({ "/auth/login": { status: 401 } });
    await expect(client.requestWithoutSession("/auth/login")).rejects.toBeInstanceOf(UnauthenticatedError);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });

  it("raises the api's detail on any other failure", async () => {
    const { client } = clientAnswering({ "/things": { status: 403, body: { detail: "committee only" } } });
    const failure = client.request("/things");
    await expect(failure).rejects.toBeInstanceOf(ApiError);
    await expect(failure).rejects.toMatchObject({ status: 403, message: "committee only" });
  });
});
