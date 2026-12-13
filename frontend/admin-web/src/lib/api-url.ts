export function getApiUrl(path: string, baseUrl = process.env.NEXT_PUBLIC_API_URL): string {
  if (!baseUrl) {
    throw new Error("NEXT_PUBLIC_API_URL is not set");
  }
  return new URL(path, baseUrl).toString();
}
