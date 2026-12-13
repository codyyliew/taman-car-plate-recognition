import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient, UnauthenticatedError } from "./api-client";
import { confirmSignedInAccount, describeSignInError, signIn, signOut } from "./auth";
import { createFakeFetch, type FakeResponse } from "@/test-support/fake-fetch";

const CHAIR = { id: 1, email: "chair@example.com", display_name: "Chair", role: "committee" };

function clientAnswering(responses: Record<string, FakeResponse>) {
  const fake = createFakeFetch(responses);
  const onSessionExpired = vi.fn();
  const client = createApiClient({ baseUrl: "http://api.test", fetcher: fake.fetcher, onSessionExpired });
  return { client, calls: fake.calls, onSessionExpired };
}

describe("signIn", () => {
  it("posts the credentials and returns the signed-in account", async () => {
    const { client, calls } = clientAnswering({ "/auth/login": { status: 200, body: CHAIR } });
    const account = await signIn(client, { email: "chair@example.com", password: "correct horse battery" });
    expect(account.displayName).toBe("Chair");
    expect(calls[0].init.body).toBe('{"email":"chair@example.com","password":"correct horse battery"}');
  });

  it("refuses wrong credentials without treating them as an expired session", async () => {
    const { client, onSessionExpired } = clientAnswering({ "/auth/login": { status: 401 } });
    const failure = signIn(client, { email: "chair@example.com", password: "wrong password!" });
    await expect(failure).rejects.toBeInstanceOf(UnauthenticatedError);
    expect(onSessionExpired).not.toHaveBeenCalled();
  });
});

describe("confirmSignedInAccount", () => {
  it("returns the account while the session is valid", async () => {
    const { client } = clientAnswering({ "/auth/me": { status: 200, body: CHAIR } });
    await expect(confirmSignedInAccount(client)).resolves.toMatchObject({ role: "committee" });
  });

  it("reports the session as expired when the api answers 401", async () => {
    const { client, onSessionExpired } = clientAnswering({ "/auth/me": { status: 401 } });
    await expect(confirmSignedInAccount(client)).rejects.toBeInstanceOf(UnauthenticatedError);
    expect(onSessionExpired).toHaveBeenCalledOnce();
  });
});

describe("signOut", () => {
  it("ends the session on the api", async () => {
    const { client, calls } = clientAnswering({ "/auth/logout": { status: 204 } });
    await signOut(client);
    expect(calls[0]).toMatchObject({ url: "http://api.test/auth/logout", init: { method: "POST" } });
  });

  it("treats a session that already ended as signed out", async () => {
    const { client } = clientAnswering({ "/auth/logout": { status: 401 } });
    await expect(signOut(client)).resolves.toBeUndefined();
  });

  it("raises when the api cannot be reached", async () => {
    const { client } = clientAnswering({});
    await expect(signOut(client)).rejects.toBeInstanceOf(TypeError);
  });
});

describe("describeSignInError", () => {
  it.each([
    [new UnauthenticatedError(), "Email or password is wrong."],
    [new ApiError(422, "invalid"), "Enter a valid email address and password."],
    [new TypeError("Failed to fetch"), "Cannot reach the server. Check the connection and try again."],
    [new ApiError(500, "boom"), "Sign-in failed. Try again."],
  ])("explains %s to the user", (error, message) => {
    expect(describeSignInError(error)).toBe(message);
  });
});
