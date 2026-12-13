import { describe, expect, it } from "vitest";
import { ApiError } from "./api-client";
import { csvFileProblem, describeImportError, MAX_IMPORT_BYTES, summariseImport } from "./csv-import";

describe("csvFileProblem", () => {
  it("accepts a non-empty csv file within the limit", () => {
    expect(csvFileProblem({ name: "Residents.CSV", size: 120 })).toBeUndefined();
  });

  it("refuses another file type, an empty file and an oversized file before upload", () => {
    expect(csvFileProblem({ name: "residents.xlsx", size: 120 })).toBe("Choose a .csv file.");
    expect(csvFileProblem({ name: "residents.csv", size: 0 })).toBe("The file is empty.");
    expect(csvFileProblem({ name: "residents.csv", size: MAX_IMPORT_BYTES + 1 })).toBe("The file must be at most 1 MB.");
  });
});

describe("summariseImport", () => {
  it("lists every invalid row with its reason in row order", () => {
    const summary = summariseImport({
      imported: 2,
      householdsCreated: 1,
      skipped: [
        { row: 5, reason: "plate WXY1234 repeats row 2" },
        { row: 3, reason: "unit: String should have at least 1 character" },
      ],
    });
    expect(summary.headline).toBe("2 plates imported, 1 household created, 2 rows skipped.");
    expect(summary.skippedRows).toEqual([
      { row: 3, reason: "unit: String should have at least 1 character" },
      { row: 5, reason: "plate WXY1234 repeats row 2" },
    ]);
  });

  it("reports a clean import with no skipped rows", () => {
    const summary = summariseImport({ imported: 1, householdsCreated: 0, skipped: [] });
    expect(summary).toEqual({ headline: "1 plate imported, 0 households created, 0 rows skipped.", skippedRows: [] });
  });
});

describe("describeImportError", () => {
  it("explains a file the api refused as a whole", () => {
    const error = new ApiError(422, "CSV header is missing: plate");
    expect(describeImportError(error)).toBe("The file was not imported: CSV header is missing: plate.");
  });
});
