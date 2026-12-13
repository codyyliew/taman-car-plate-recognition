"use client";

import { useEffect, useState, type CSSProperties } from "react";
import type { RegistryView } from "@/lib/registry-view";
import { HouseholdCard } from "./household-card";

const STAGGER_CAP = 20;
const ENTRANCE_MILLISECONDS = 250 + STAGGER_CAP * 15;
const SKELETON_ROWS = 4;

type HouseholdListProps = {
  view: RegistryView;
  afterChange: () => Promise<void>;
  onRetry: () => void;
  onShowMore: () => void;
};

function useFirstEntrance(hasContent: boolean): boolean {
  const [hasEntered, setHasEntered] = useState(false);
  useEffect(() => {
    if (!hasContent || hasEntered) {
      return;
    }
    const timer = window.setTimeout(() => setHasEntered(true), ENTRANCE_MILLISECONDS);
    return () => window.clearTimeout(timer);
  }, [hasContent, hasEntered]);
  return !hasEntered;
}

export function HouseholdList({ view, afterChange, onRetry, onShowMore }: HouseholdListProps) {
  const isEntering = useFirstEntrance(view.kind !== "loading");
  if (view.kind === "loading") {
    return <ListSkeleton />;
  }
  if (view.kind === "error") {
    return <ListError message={view.message} onRetry={onRetry} />;
  }
  if (view.kind === "empty") {
    return <p className="registry-message is-first-view">No households yet. Add a household or import a CSV file.</p>;
  }
  if (view.kind === "no-matches") {
    return <p className="registry-message">No unit or plate matches “{view.query}”.</p>;
  }
  return (
    <div className="registry-results">
      <p className="registry-count" aria-live="polite">
        Showing {view.rows.length} of {view.matchCount} households
      </p>
      <ul className={isEntering ? "household-list is-entering" : "household-list"}>
        {view.rows.map((row, index) => (
          <li key={row.household.id} className="household-row" style={{ "--i": Math.min(index, STAGGER_CAP) } as CSSProperties}>
            <HouseholdCard row={row} afterChange={afterChange} />
          </li>
        ))}
      </ul>
      {view.hiddenCount > 0 && (
        <button className="button" type="button" onClick={onShowMore}>
          Show more ({view.hiddenCount} left)
        </button>
      )}
    </div>
  );
}

function ListSkeleton() {
  return (
    <ul className="household-list registry-skeleton" aria-busy="true" aria-label="Loading households">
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
        Could not load households. {message}
      </p>
      <button className="button" type="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
