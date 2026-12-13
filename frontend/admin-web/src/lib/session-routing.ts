export const HOME_PATH = "/households";
export const LOGIN_PATH = "/login";

const PLACEHOLDER_ORIGIN = "http://admin-web.invalid";

export function loginPathAfterSessionLoss(currentPath: string, wasSignedIn: boolean): string {
  const query = new URLSearchParams({ next: currentPath });
  if (wasSignedIn) {
    query.set("reason", "expired");
  }
  return `${LOGIN_PATH}?${query.toString()}`;
}

export function safeReturnPath(requestedPath: string | null): string {
  if (!requestedPath || !requestedPath.startsWith("/")) {
    return HOME_PATH;
  }
  const parsed = new URL(requestedPath, PLACEHOLDER_ORIGIN);
  if (parsed.origin !== PLACEHOLDER_ORIGIN || parsed.pathname.startsWith(LOGIN_PATH)) {
    return HOME_PATH;
  }
  return `${parsed.pathname}${parsed.search}${parsed.hash}`;
}
