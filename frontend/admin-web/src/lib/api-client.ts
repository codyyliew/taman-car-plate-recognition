import { isRecord } from "./account";
import { getApiUrl } from "./api-url";

export class UnauthenticatedError extends Error {
  constructor() {
    super("not signed in");
    this.name = "UnauthenticatedError";
  }
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export type ApiRequest = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  csvBody?: string;
};

export type ApiClient = {
  request(path: string, apiRequest?: ApiRequest): Promise<Response>;
  requestWithoutSession(path: string, apiRequest?: ApiRequest): Promise<Response>;
};

export type ApiClientOptions = {
  baseUrl: string | undefined;
  fetcher: typeof fetch;
  onSessionExpired: () => void;
};

type EncodedBody = { headers?: Record<string, string>; body?: string };

function encodeBody(apiRequest: ApiRequest): EncodedBody {
  if (apiRequest.csvBody !== undefined) {
    return { headers: { "content-type": "text/csv; charset=utf-8" }, body: apiRequest.csvBody };
  }
  if (apiRequest.body !== undefined) {
    return { headers: { "content-type": "application/json" }, body: JSON.stringify(apiRequest.body) };
  }
  return {};
}

function buildRequestInit(apiRequest: ApiRequest): RequestInit {
  return { method: apiRequest.method ?? "GET", credentials: "include", ...encodeBody(apiRequest) };
}

async function readErrorMessage(response: Response): Promise<string> {
  const parsed: unknown = await response.json().catch(() => null);
  if (isRecord(parsed) && typeof parsed.detail === "string") {
    return parsed.detail;
  }
  return `request failed with status ${response.status}`;
}

export function createApiClient({ baseUrl, fetcher, onSessionExpired }: ApiClientOptions): ApiClient {
  async function send(path: string, apiRequest: ApiRequest): Promise<Response> {
    const response = await fetcher(getApiUrl(path, baseUrl), buildRequestInit(apiRequest));
    if (response.status === 401) {
      throw new UnauthenticatedError();
    }
    if (!response.ok) {
      throw new ApiError(response.status, await readErrorMessage(response));
    }
    return response;
  }

  async function request(path: string, apiRequest: ApiRequest = {}): Promise<Response> {
    try {
      return await send(path, apiRequest);
    } catch (error) {
      if (error instanceof UnauthenticatedError) {
        onSessionExpired();
      }
      throw error;
    }
  }

  return { request, requestWithoutSession: (path, apiRequest = {}) => send(path, apiRequest) };
}
