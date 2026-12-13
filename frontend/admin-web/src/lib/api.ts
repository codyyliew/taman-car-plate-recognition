import { createApiClient } from "./api-client";
import { notifySessionExpired } from "./session-expiry";

export const apiClient = createApiClient({
  baseUrl: process.env.NEXT_PUBLIC_API_URL,
  fetcher: (input, init) => fetch(input, init),
  onSessionExpired: notifySessionExpired,
});
