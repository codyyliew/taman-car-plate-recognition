import { describe, expect, it } from "vitest";
import { checkGateDraft, GATE_NAME_MAX_LENGTH } from "./gate-form";

describe("checkGateDraft", () => {
  it("accepts a named gate of a known type and trims the name", () => {
    expect(checkGateDraft({ name: "  Main entrance ", type: "exit" })).toEqual({
      kind: "valid",
      fields: { name: "Main entrance", type: "exit" },
    });
  });

  it("asks for a name and a type when both are missing", () => {
    expect(checkGateDraft({ name: "  ", type: "" })).toEqual({
      kind: "invalid",
      errors: { name: "Enter the name.", type: "Choose the gate type." },
    });
  });

  it("refuses a type outside resident, visitor and exit", () => {
    const checked = checkGateDraft({ name: "Main", type: "service" });
    expect(checked).toEqual({ kind: "invalid", errors: { type: "Choose the gate type." } });
  });

  it("refuses a name longer than the api allows or spanning lines", () => {
    const tooLong = checkGateDraft({ name: "G".repeat(GATE_NAME_MAX_LENGTH + 1), type: "resident" });
    const twoLines = checkGateDraft({ name: "Main\nGate", type: "resident" });
    expect(tooLong).toEqual({ kind: "invalid", errors: { name: `Name must be at most ${GATE_NAME_MAX_LENGTH} characters.` } });
    expect(twoLines).toEqual({ kind: "invalid", errors: { name: "Name must be one line." } });
  });
});
