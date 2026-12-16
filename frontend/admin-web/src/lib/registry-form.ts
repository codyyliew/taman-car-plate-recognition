import { normaliseSearchText } from "./registry-view";

export const UNIT_MAX_LENGTH = 100;
export const CONTACT_NAME_MAX_LENGTH = 200;
export const CONTACT_PHONE_MAX_LENGTH = 50;
export const PLATE_MAX_LENGTH = 20;

export type HouseholdDraft = { unit: string; contactName: string; contactPhone: string };

export type FieldErrors<Draft> = Partial<Record<keyof Draft, string>>;

const CONTROL_CHARACTER = /\p{Cc}/u;

function lineProblem(label: string, text: string, maxLength: number): string | undefined {
  if (CONTROL_CHARACTER.test(text)) {
    return `${label} must be one line.`;
  }
  if (text.trim().length > maxLength) {
    return `${label} must be at most ${maxLength} characters.`;
  }
  return undefined;
}

export function requiredLineProblem(label: string, text: string, maxLength: number): string | undefined {
  return text.trim() ? lineProblem(label, text, maxLength) : `Enter the ${label.toLowerCase()}.`;
}

function withoutEmpty<Draft>(errors: FieldErrors<Draft>): FieldErrors<Draft> {
  return Object.fromEntries(Object.entries(errors).filter(([, message]) => message !== undefined)) as FieldErrors<Draft>;
}

export function validateHouseholdDraft(draft: HouseholdDraft): FieldErrors<HouseholdDraft> {
  return withoutEmpty<HouseholdDraft>({
    unit: requiredLineProblem("Unit", draft.unit, UNIT_MAX_LENGTH),
    contactName: lineProblem("Contact name", draft.contactName, CONTACT_NAME_MAX_LENGTH),
    contactPhone: lineProblem("Contact phone", draft.contactPhone, CONTACT_PHONE_MAX_LENGTH),
  });
}

export function validatePlate(plate: string): string | undefined {
  const problem = requiredLineProblem("Plate", plate, PLATE_MAX_LENGTH);
  if (problem) {
    return problem;
  }
  return normaliseSearchText(plate) ? undefined : "Plate must contain letters or digits.";
}

export function optionalText(text: string): string | null {
  return text.trim() || null;
}

export function hasFieldErrors<Draft>(errors: FieldErrors<Draft>): boolean {
  return Object.keys(errors).length > 0;
}
