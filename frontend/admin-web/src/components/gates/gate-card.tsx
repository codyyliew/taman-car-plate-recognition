"use client";

import { useState } from "react";
import { GATE_TYPE_RULES } from "@/lib/gate-form";
import type { GateRow } from "@/lib/gate-view";
import { DeviceItem } from "./device-item";
import { GateForm } from "./gate-form";

type GateCardProps = {
  row: GateRow;
  afterChange: () => Promise<void>;
};

function attentionText({ staleDeviceCount, hasActiveDevice }: GateRow): string | null {
  if (!hasActiveDevice) {
    return "No active device";
  }
  if (staleDeviceCount === 0) {
    return null;
  }
  return staleDeviceCount === 1 ? "1 stale device" : `${staleDeviceCount} stale devices`;
}

export function GateCard({ row, afterChange }: GateCardProps) {
  const [isEditing, setIsEditing] = useState(false);
  const { gate, devices } = row;
  const attention = attentionText(row);

  if (isEditing) {
    return <GateForm gate={gate} afterChange={afterChange} onDone={() => setIsEditing(false)} />;
  }
  return (
    <>
      <div className="household-summary">
        <div className="household-identity">
          <h3>{gate.name}</h3>
          <p>
            <span className="gate-type">{GATE_TYPE_RULES[gate.type].label}</span> {GATE_TYPE_RULES[gate.type].rule}
          </p>
        </div>
        <div className="registry-actions">
          {attention && <span className="gate-attention">{attention}</span>}
          <button className="button button-small" type="button" onClick={() => setIsEditing(true)}>
            Edit<span className="visually-hidden"> {gate.name}</span>
          </button>
        </div>
      </div>
      {devices.length === 0 ? (
        <p className="registry-hint">No device registered for this gate.</p>
      ) : (
        <ul className="device-list" aria-label={`Devices at ${gate.name}`}>
          {devices.map((deviceRow) => (
            <DeviceItem key={deviceRow.device.id} row={deviceRow} />
          ))}
        </ul>
      )}
    </>
  );
}
