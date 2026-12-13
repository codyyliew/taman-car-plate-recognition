"use client";

import { useState } from "react";
import { useRegistryAction } from "@/hooks/use-registry-action";
import { apiClient } from "@/lib/api";
import { saveVehicle, type Vehicle } from "@/lib/registry";
import { PlateForm } from "./plate-form";

type PlateItemProps = {
  vehicle: Vehicle;
  afterChange: () => Promise<void>;
};

export function PlateItem({ vehicle, afterChange }: PlateItemProps) {
  const [isEditing, setIsEditing] = useState(false);
  const action = useRegistryAction(afterChange);
  const toggleLabel = vehicle.isActive ? "Deactivate" : "Reactivate";

  function toggleActive() {
    const fields = { householdId: vehicle.householdId, plate: vehicle.plate, isActive: !vehicle.isActive };
    void action.run(() => saveVehicle(apiClient, fields, vehicle.id));
  }

  if (isEditing) {
    return (
      <li className="plate-item is-editing">
        <PlateForm householdId={vehicle.householdId} vehicle={vehicle} afterChange={afterChange} onDone={() => setIsEditing(false)} />
      </li>
    );
  }
  return (
    <li className={vehicle.isActive ? "plate-item" : "plate-item is-inactive"}>
      <span className="plate-text">{vehicle.plate}</span>
      <span className="plate-status">{vehicle.isActive ? "Active" : "Inactive"}</span>
      <button className="button button-small" type="button" onClick={() => setIsEditing(true)}>
        Edit<span className="visually-hidden"> {vehicle.plate}</span>
      </button>
      <button className="button button-small" type="button" onClick={toggleActive} disabled={action.isBusy}>
        {toggleLabel}
        <span className="visually-hidden"> {vehicle.plate}</span>
      </button>
      {action.errorMessage && (
        <p className="notice notice-error plate-error" role="alert">
          {action.errorMessage}
        </p>
      )}
    </li>
  );
}
