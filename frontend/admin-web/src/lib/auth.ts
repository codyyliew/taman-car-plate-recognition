import { parseAccount, type Account } from "./account";
import { ApiError, UnauthenticatedError, type ApiClient } from "./api-client";

export type Credentials = { email: string; password: string };

export async function signIn(client: ApiClient, credentials: Credentials): Promise<Account> {
  const response = await client.requestWithoutSession("/auth/login", { method: "POST", body: credentials });
  return parseAccount(await response.json());
}

export async function confirmSignedInAccount(client: ApiClient): Promise<Account> {
  const response = await client.request("/auth/me");
  return parseAccount(await response.json());
}

export async function signOut(client: ApiClient): Promise<void> {
  try {
    await client.requestWithoutSession("/auth/logout", { method: "POST" });
  } catch (error) {
    if (!(error instanceof UnauthenticatedError)) {
      throw error;
    }
  }
}

export function describeSignInError(error: unknown): string {
  if (error instanceof UnauthenticatedError) {
    return "Email or password is wrong.";
  }
  if (error instanceof ApiError && error.status === 422) {
    return "Enter a valid email address and password.";
  }
  if (error instanceof TypeError) {
    return "Cannot reach the server. Check the connection and try again.";
  }
  return "Sign-in failed. Try again.";
}
