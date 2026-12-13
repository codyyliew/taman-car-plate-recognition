"use client";

import { useState, type FormEvent } from "react";
import { useRegistryAction } from "@/hooks/use-registry-action";
import { apiClient } from "@/lib/api";
import { saveHousehold, type Household } from "@/lib/registry";
import { hasFieldErrors, optionalText, validateHouseholdDraft, type FieldErrors, type HouseholdDraft } from "@/lib/registry-form";
import { FormField, readFormText } from "./form-field";

type HouseholdFormProps = {
  household?: Household;
  afterChange: () => Promise<void>;
  onDone: () => void;
};

function readHouseholdDraft(form: FormData): HouseholdDraft {
  return {
    unit: readFormText(form, "unit"),
    contactName: readFormText(form, "contactName"),
    contactPhone: readFormText(form, "contactPhone"),
  };
}

export function HouseholdForm({ household, afterChange, onDone }: HouseholdFormProps) {
  const [fieldErrors, setFieldErrors] = useState<FieldErrors<HouseholdDraft>>({});
  const action = useRegistryAction(afterChange);

  async function submitHousehold(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const draft = readHouseholdDraft(new FormData(event.currentTarget));
    const errors = validateHouseholdDraft(draft);
    setFieldErrors(errors);
    if (hasFieldErrors(errors)) {
      return;
    }
    const fields = { unit: draft.unit.trim(), contactName: optionalText(draft.contactName), contactPhone: optionalText(draft.contactPhone) };
    if (await action.run(() => saveHousehold(apiClient, fields, household?.id))) {
      onDone();
    }
  }

  return (
    <form className="registry-form" onSubmit={submitHousehold} noValidate>
      <FormField name="unit" label="Unit" defaultValue={household?.unit} errorMessage={fieldErrors.unit} autoFocus />
      <FormField name="contactName" label="Contact name" defaultValue={household?.contactName ?? ""} errorMessage={fieldErrors.contactName} />
      <FormField name="contactPhone" label="Contact phone" defaultValue={household?.contactPhone ?? ""} errorMessage={fieldErrors.contactPhone} />
      <FormActions isBusy={action.isBusy} errorMessage={action.errorMessage} onCancel={onDone} />
    </form>
  );
}

type FormActionsProps = {
  isBusy: boolean;
  errorMessage: string | null;
  onCancel: () => void;
  submitLabel?: string;
  cancelLabel?: string;
};

export function FormActions({ isBusy, errorMessage, onCancel, submitLabel = "Save", cancelLabel = "Cancel" }: FormActionsProps) {
  return (
    <>
      {errorMessage && (
        <p className="notice notice-error" role="alert">
          {errorMessage}
        </p>
      )}
      <div className="registry-actions">
        <button className="button button-primary" type="submit" disabled={isBusy}>
          {isBusy ? "Working…" : submitLabel}
        </button>
        <button className="button" type="button" onClick={onCancel} disabled={isBusy}>
          {cancelLabel}
        </button>
      </div>
    </>
  );
}
