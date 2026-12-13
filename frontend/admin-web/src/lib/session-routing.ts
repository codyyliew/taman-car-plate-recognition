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

function isInsideApp(path: string): boolean {
  const parsed = new URL(path, PLACEHOLDER_ORIGIN);
  return parsed.origin === PLACEHOLDER_ORIGIN && !parsed.pathname.startsWith(LOGIN_PATH);
}

export function safeReturnPath(requestedPath: string | null): string {
  if (!requestedPath || !requestedPath.startsWith("/") || !isInsideApp(requestedPath)) {
    return HOME_PATH;
  }
  const parsed = new URL(requestedPath, PLACEHOLDER_ORIGIN);
  const normalisedPath = `${parsed.pathname}${parsed.search}${parsed.hash}`;
  return isInsideApp(normalisedPath) ? normalisedPath : HOME_PATH;
}
