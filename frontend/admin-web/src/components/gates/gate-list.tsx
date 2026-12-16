"use client";

import type { CSSProperties } from "react";
import { STAGGER_CAP, useFirstEntrance } from "@/hooks/use-first-entrance";
import type { GateDirectoryView } from "@/lib/gate-view";
import { GateCard } from "./gate-card";

const SKELETON_ROWS = 3;

type GateListProps = {
  view: GateDirectoryView;
  afterChange: () => Promise<void>;
  onRetry: () => void;
};

export function GateList({ view, afterChange, onRetry }: GateListProps) {
  const isEntering = useFirstEntrance(view.kind !== "loading");
  if (view.kind === "loading") {
    return <ListSkeleton />;
  }
  if (view.kind === "error") {
    return <ListError message={view.message} onRetry={onRetry} />;
  }
  if (view.kind === "empty") {
    return <p className="registry-message is-first-view">No gates yet. Add a gate to start.</p>;
  }
  return (
    <div className="registry-results">
      <p className="registry-count" aria-live="polite">
        {view.rows.length} {view.rows.length === 1 ? "gate" : "gates"}, {view.flaggedGateCount} needing attention
      </p>
      <ul className={isEntering ? "household-list is-entering" : "household-list"}>
        {view.rows.map((row, index) => (
          <li key={row.gate.id} className="household-row" style={{ "--i": Math.min(index, STAGGER_CAP) } as CSSProperties}>
            <GateCard row={row} afterChange={afterChange} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function ListSkeleton() {
  return (
    <ul className="household-list registry-skeleton" aria-busy="true" aria-label="Loading gates">
      {Array.from({ length: SKELETON_ROWS }, (_, index) => (
        <li key={index} className="household-row skeleton-row" />
      ))}
    </ul>
  );
}

function ListError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="registry-message is-first-view">
      <p className="notice notice-error" role="alert">
        Could not load gates. {message}
      </p>
      <button className="button" type="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
