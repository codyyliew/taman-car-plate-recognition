import { describe, expect, it } from "vitest";
import { getApiUrl } from "./api-url";

describe("getApiUrl", () => {
  it("joins the path onto the API base URL", () => {
    expect(getApiUrl("/healthz", "http://localhost:8000")).toBe("http://localhost:8000/healthz");
  });

  it("refuses to build a URL when the base URL is missing", () => {
    expect(() => getApiUrl("/healthz", "")).toThrow("NEXT_PUBLIC_API_URL is not set");
  });
});
