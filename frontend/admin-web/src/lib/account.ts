export type UserRole = "committee" | "guard";

export type Account = {
  id: number;
  email: string;
  displayName: string;
  role: UserRole;
};

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isUserRole(value: unknown): value is UserRole {
  return value === "committee" || value === "guard";
}

export function parseAccount(value: unknown): Account {
  if (!isRecord(value)) {
    throw new Error("account response is not an object");
  }
  const { id, email, display_name: displayName, role } = value;
  const hasExpectedShape =
    typeof id === "number" &&
    typeof email === "string" &&
    typeof displayName === "string" &&
    isUserRole(role);
  if (!hasExpectedShape) {
    throw new Error("account response has an unexpected shape");
  }
  return { id, email, displayName, role };
}
