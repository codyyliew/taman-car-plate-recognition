"use client";

import { useId, useState, type FormEvent } from "react";
import { useRegistryAction } from "@/hooks/use-registry-action";
import { apiClient } from "@/lib/api";
import { checkGateDraft, GATE_TYPE_RULES, type GateDraft } from "@/lib/gate-form";
import { GATE_TYPES, saveGate, type Gate } from "@/lib/gates";
import type { FieldErrors } from "@/lib/registry-form";
import { FormField, readFormText } from "../registry/form-field";
import { FormActions } from "../registry/household-form";

type GateFormProps = {
  gate?: Gate;
  afterChange: () => Promise<void>;
  onDone: () => void;
};

export function GateForm({ gate, afterChange, onDone }: GateFormProps) {
  const [fieldErrors, setFieldErrors] = useState<FieldErrors<GateDraft>>({});
  const action = useRegistryAction(afterChange);

  async function submitGate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const checked = checkGateDraft({ name: readFormText(form, "name"), type: readFormText(form, "type") });
    setFieldErrors(checked.kind === "invalid" ? checked.errors : {});
    if (checked.kind === "invalid") {
      return;
    }
    if (await action.run(() => saveGate(apiClient, checked.fields, gate?.id))) {
      onDone();
    }
  }

  return (
    <form className="registry-form" onSubmit={submitGate} noValidate>
      <FormField name="name" label="Name" defaultValue={gate?.name} errorMessage={fieldErrors.name} autoFocus />
      <GateTypeField defaultValue={gate?.type ?? ""} errorMessage={fieldErrors.type} />
      <FormActions isBusy={action.isBusy} errorMessage={action.errorMessage} onCancel={onDone} />
    </form>
  );
}

type GateTypeFieldProps = {
  defaultValue: string;
  errorMessage?: string;
};

function GateTypeField({ defaultValue, errorMessage }: GateTypeFieldProps) {
  const errorId = useId();
  return (
    <label className="registry-field">
      Type
      <select name="type" defaultValue={defaultValue} aria-invalid={errorMessage !== undefined} aria-describedby={errorMessage ? errorId : undefined}>
        <option value="" disabled>
          Choose a type
        </option>
        {GATE_TYPES.map((gateType) => (
          <option key={gateType} value={gateType}>
            {GATE_TYPE_RULES[gateType].label} — {GATE_TYPE_RULES[gateType].rule}
          </option>
        ))}
      </select>
      {errorMessage && (
        <span className="notice notice-error" id={errorId}>
          {errorMessage}
        </span>
      )}
    </label>
  );
}
