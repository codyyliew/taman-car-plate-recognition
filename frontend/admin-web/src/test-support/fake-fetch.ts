export type RecordedCall = { url: string; init: RequestInit };

export type FakeResponse = { status: number; body?: unknown };

export function createFakeFetch(responses: Record<string, FakeResponse>) {
  const calls: RecordedCall[] = [];
  const fetcher: typeof fetch = async (input, init) => {
    const url = String(input);
    calls.push({ url, init: init ?? {} });
    const fakeResponse = responses[new URL(url).pathname];
    if (!fakeResponse) {
      throw new TypeError("network unreachable");
    }
    const body = fakeResponse.body === undefined ? null : JSON.stringify(fakeResponse.body);
    return new Response(body, { status: fakeResponse.status });
  };
  return { calls, fetcher };
}
