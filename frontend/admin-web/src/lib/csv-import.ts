import { ApiError } from "./api-client";
import type { ImportReport, SkippedRow } from "./registry";
import { describeRegistryError } from "./registry-view";

export const MAX_IMPORT_BYTES = 1_000_000;

export type CsvFileFacts = { name: string; size: number };

export type ImportSummary = { headline: string; skippedRows: SkippedRow[] };

export function csvFileProblem({ name, size }: CsvFileFacts): string | undefined {
  if (!name.toLowerCase().endsWith(".csv")) {
    return "Choose a .csv file.";
  }
  if (size === 0) {
    return "The file is empty.";
  }
  if (size > MAX_IMPORT_BYTES) {
    return `The file must be at most ${MAX_IMPORT_BYTES / 1_000_000} MB.`;
  }
  return undefined;
}

function countLabel(count: number, singular: string, plural: string): string {
  return `${count} ${count === 1 ? singular : plural}`;
}

export function summariseImport(report: ImportReport): ImportSummary {
  const parts = [
    `${countLabel(report.imported, "plate", "plates")} imported`,
    `${countLabel(report.householdsCreated, "household", "households")} created`,
    `${countLabel(report.skipped.length, "row", "rows")} skipped`,
  ];
  const skippedRows = [...report.skipped].sort((first, second) => first.row - second.row);
  return { headline: `${parts.join(", ")}.`, skippedRows };
}

export class CsvEncodingError extends Error {}

export function decodeCsvBytes(bytes: BufferSource): string {
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    throw new CsvEncodingError("save it as CSV UTF-8 and try again");
  }
}

export function describeImportError(error: unknown): string {
  if (error instanceof CsvEncodingError) {
    return `The file was not imported: ${error.message}.`;
  }
  if (error instanceof ApiError && error.status === 422) {
    return `The file was not imported: ${error.message}.`;
  }
  if (error instanceof ApiError && error.status === 409) {
    return `The file was not imported: ${error.message}. Nothing was saved; try again.`;
  }
  return describeRegistryError(error);
}
