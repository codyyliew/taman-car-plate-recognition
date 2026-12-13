"use client";

import { useState } from "react";
import { useRegistryAction } from "@/hooks/use-registry-action";
import { apiClient } from "@/lib/api";
import { deleteHousehold } from "@/lib/registry";
import type { HouseholdRow } from "@/lib/registry-view";
import { HouseholdForm } from "./household-form";
import { PlateForm } from "./plate-form";
import { PlateItem } from "./plate-item";

type CardMode = "view" | "edit" | "add-plate";

type HouseholdCardProps = {
  row: HouseholdRow;
  afterChange: () => Promise<void>;
};

function contactLine({ household }: HouseholdRow): string {
  return [household.contactName, household.contactPhone].filter(Boolean).join(" · ") || "No contact details";
}

export function HouseholdCard({ row, afterChange }: HouseholdCardProps) {
  const [mode, setMode] = useState<CardMode>("view");
  const removal = useRegistryAction(afterChange);
  const { household, vehicles } = row;
  const showView = () => setMode("view");

  function removeHousehold() {
    if (window.confirm(`Delete household ${household.unit}?`)) {
      void removal.run(() => deleteHousehold(apiClient, household.id));
    }
  }

  if (mode === "edit") {
    return <HouseholdForm household={household} afterChange={afterChange} onDone={showView} />;
  }
  return (
    <>
      <HouseholdSummary unit={household.unit} contact={contactLine(row)} onEdit={() => setMode("edit")} onDelete={removeHousehold} isBusy={removal.isBusy} />
      {removal.errorMessage && (
        <p className="notice notice-error" role="alert">
          {removal.errorMessage}
        </p>
      )}
      <ul className="plate-list" aria-label={`Plates for ${household.unit}`}>
        {vehicles.map((vehicle) => (
          <PlateItem key={vehicle.id} vehicle={vehicle} afterChange={afterChange} />
        ))}
      </ul>
      {mode === "add-plate" ? (
        <PlateForm householdId={household.id} afterChange={afterChange} onDone={showView} />
      ) : (
        <button className="button button-small" type="button" onClick={() => setMode("add-plate")}>
          Add plate<span className="visually-hidden"> to {household.unit}</span>
        </button>
      )}
    </>
  );
}

type HouseholdSummaryProps = {
  unit: string;
  contact: string;
  onEdit: () => void;
  onDelete: () => void;
  isBusy: boolean;
};

function HouseholdSummary({ unit, contact, onEdit, onDelete, isBusy }: HouseholdSummaryProps) {
  return (
    <div className="household-summary">
      <div className="household-identity">
        <h3>{unit}</h3>
        <p>{contact}</p>
      </div>
      <div className="registry-actions">
        <button className="button button-small" type="button" onClick={onEdit}>
          Edit<span className="visually-hidden"> {unit}</span>
        </button>
        <button className="button button-small button-danger" type="button" onClick={onDelete} disabled={isBusy}>
          Delete<span className="visually-hidden"> {unit}</span>
        </button>
      </div>
    </div>
  );
}
