"use client";

import { useState, type FormEvent } from "react";
import { useRegistryAction } from "@/hooks/use-registry-action";
import { apiClient } from "@/lib/api";
import { saveVehicle, type Vehicle } from "@/lib/registry";
import { validatePlate } from "@/lib/registry-form";
import { FormField, readFormText } from "./form-field";
import { FormActions } from "./household-form";

type PlateFormProps = {
  householdId: number;
  vehicle?: Vehicle;
  afterChange: () => Promise<void>;
  onDone: () => void;
};

export function PlateForm({ householdId, vehicle, afterChange, onDone }: PlateFormProps) {
  const [plateError, setPlateError] = useState<string | undefined>();
  const action = useRegistryAction(afterChange);

  async function submitPlate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const plate = readFormText(new FormData(event.currentTarget), "plate");
    const problem = validatePlate(plate);
    setPlateError(problem);
    if (problem) {
      return;
    }
    const fields = { householdId, plate: plate.trim(), isActive: vehicle?.isActive ?? true };
    if (await action.run(() => saveVehicle(apiClient, fields, vehicle?.id))) {
      onDone();
    }
  }

  return (
    <form className="registry-form" onSubmit={submitPlate} noValidate>
      <FormField name="plate" label="Plate" defaultValue={vehicle?.plate} errorMessage={plateError} autoFocus />
      <FormActions isBusy={action.isBusy} errorMessage={action.errorMessage} onCancel={onDone} />
    </form>
  );
}
