import { describe, expect, it } from "vitest";
import { optionalText, validateHouseholdDraft, validatePlate } from "./registry-form";

describe("validateHouseholdDraft", () => {
  it("accepts a unit with blank contact details", () => {
    expect(validateHouseholdDraft({ unit: " A-1 ", contactName: "", contactPhone: "" })).toEqual({});
  });

  it("requires a unit", () => {
    expect(validateHouseholdDraft({ unit: "   ", contactName: "", contactPhone: "" })).toEqual({ unit: "Enter the unit." });
  });

  it("refuses over-long and multi-line fields", () => {
    const errors = validateHouseholdDraft({ unit: "A-1", contactName: "a".repeat(201), contactPhone: "012\n345" });
    expect(errors).toEqual({
      contactName: "Contact name must be at most 200 characters.",
      contactPhone: "Contact phone must be one line.",
    });
  });
});

describe("validatePlate", () => {
  it("accepts a plate with spaces", () => {
    expect(validatePlate("WXY 1234")).toBeUndefined();
  });

  it("refuses a blank, over-long or symbol-only plate", () => {
    expect(validatePlate(" ")).toBe("Enter the plate.");
    expect(validatePlate("A".repeat(21))).toBe("Plate must be at most 20 characters.");
    expect(validatePlate("--")).toBe("Plate must contain letters or digits.");
  });
});

describe("optionalText", () => {
  it("sends blank text as missing", () => {
    expect(optionalText("  ")).toBeNull();
    expect(optionalText(" Aminah ")).toBe("Aminah");
  });
});
