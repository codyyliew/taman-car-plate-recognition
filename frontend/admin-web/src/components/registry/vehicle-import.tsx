"use client";

import { useState, type FormEvent } from "react";
import { apiClient } from "@/lib/api";
import { csvFileProblem, decodeCsvBytes, describeImportError, summariseImport, type ImportSummary } from "@/lib/csv-import";
import { importVehicles } from "@/lib/registry";
import { FormActions } from "./household-form";

type VehicleImportProps = {
  afterChange: () => Promise<void>;
  onDone: () => void;
};

type ImportOutcome = { kind: "idle" } | { kind: "busy" } | { kind: "failed"; message: string } | { kind: "done"; summary: ImportSummary };

async function uploadCsvFile(file: File, afterChange: () => Promise<void>): Promise<ImportOutcome> {
  const problem = csvFileProblem(file);
  if (problem) {
    return { kind: "failed", message: problem };
  }
  try {
    const report = await importVehicles(apiClient, decodeCsvBytes(await file.arrayBuffer()));
    await afterChange();
    return { kind: "done", summary: summariseImport(report) };
  } catch (error) {
    return { kind: "failed", message: describeImportError(error) };
  }
}

export function VehicleImport({ afterChange, onDone }: VehicleImportProps) {
  const [outcome, setOutcome] = useState<ImportOutcome>({ kind: "idle" });

  async function submitImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("file");
    if (!(file instanceof File) || !file.name) {
      setOutcome({ kind: "failed", message: "Choose a .csv file." });
      return;
    }
    setOutcome({ kind: "busy" });
    setOutcome(await uploadCsvFile(file, afterChange));
  }

  return (
    <form className="registry-form" onSubmit={submitImport}>
      <p className="registry-hint">Columns: unit, plate, and optionally contact_name, contact_phone. Units that do not exist yet are created.</p>
      <label className="registry-field">
        CSV file
        <input name="file" type="file" accept=".csv,text/csv" autoFocus />
      </label>
      {outcome.kind === "done" && <ImportReportView summary={outcome.summary} />}
      <FormActions isBusy={outcome.kind === "busy"} errorMessage={outcome.kind === "failed" ? outcome.message : null} onCancel={onDone} submitLabel="Import" cancelLabel="Close" />
    </form>
  );
}

function ImportReportView({ summary }: { summary: ImportSummary }) {
  return (
    <div className="import-report" role="status">
      <p className="notice">{summary.headline}</p>
      {summary.skippedRows.length > 0 && (
        <table className="import-skipped">
          <caption>Rows not imported</caption>
          <thead>
            <tr>
              <th scope="col">Line</th>
              <th scope="col">Reason</th>
            </tr>
          </thead>
          <tbody>
            {summary.skippedRows.map((skipped) => (
              <tr key={skipped.row}>
                <td>{skipped.row}</td>
                <td>{skipped.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
