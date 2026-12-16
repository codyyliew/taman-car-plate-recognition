import { isGateType, type GateFields, type GateType } from "./gates";
import { requiredLineProblem, type FieldErrors } from "./registry-form";

export const GATE_NAME_MAX_LENGTH = 100;

export const GATE_TYPE_RULES: Record<GateType, { label: string; rule: string }> = {
  resident: { label: "Resident", rule: "Opens for a registered plate, alerts the guard otherwise." },
  visitor: { label: "Visitor", rule: "Alerts the guard on an unregistered visitor." },
  exit: { label: "Exit", rule: "Only logs each pass." },
};

export type GateDraft = { name: string; type: string };

export type CheckedGateDraft = { kind: "invalid"; errors: FieldErrors<GateDraft> } | { kind: "valid"; fields: GateFields };

const TYPE_PROBLEM = "Choose the gate type.";

export function checkGateDraft(draft: GateDraft): CheckedGateDraft {
  const nameProblem = requiredLineProblem("Name", draft.name, GATE_NAME_MAX_LENGTH);
  if (nameProblem === undefined && isGateType(draft.type)) {
    return { kind: "valid", fields: { name: draft.name.trim(), type: draft.type } };
  }
  const errors: FieldErrors<GateDraft> = {};
  if (nameProblem !== undefined) {
    errors.name = nameProblem;
  }
  if (!isGateType(draft.type)) {
    errors.type = TYPE_PROBLEM;
  }
  return { kind: "invalid", errors };
}
