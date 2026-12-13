"use client";

import { useState } from "react";
import { useClosablePanel, type ClosablePanel } from "@/hooks/use-closable-panel";
import { useRegistry } from "@/hooks/use-registry";
import { ROWS_PER_PAGE, viewForRegistry } from "@/lib/registry-view";
import { HouseholdForm } from "./household-form";
import { HouseholdList } from "./household-list";
import { RegistryPanel } from "./registry-panel";
import { VehicleImport } from "./vehicle-import";

type RegistryPanelName = "add-household" | "import";

export function HouseholdRegistry() {
  const { state, refreshError, reload, retry } = useRegistry();
  const [query, setQuery] = useState("");
  const [visibleLimit, setVisibleLimit] = useState(ROWS_PER_PAGE);
  const panel = useClosablePanel<RegistryPanelName>();
  const view = viewForRegistry(state, { query, visibleLimit });

  function search(nextQuery: string) {
    setQuery(nextQuery);
    setVisibleLimit(ROWS_PER_PAGE);
  }

  return (
    <section className="registry">
      <div className="registry-header">
        <h1>Households</h1>
        <div className="registry-actions">
          <button className="button button-primary" type="button" onClick={() => panel.open("add-household")} disabled={panel.openPanel !== null}>
            Add household
          </button>
          <button className="button" type="button" onClick={() => panel.open("import")} disabled={panel.openPanel !== null}>
            Import CSV
          </button>
        </div>
      </div>
      <OpenPanel panel={panel} afterChange={reload} />
      <label className="registry-search">
        Search by unit or plate
        <input type="search" value={query} onChange={(event) => search(event.target.value)} disabled={state.kind !== "loaded"} />
      </label>
      {refreshError && state.kind === "loaded" && (
        <p className="notice notice-error" role="alert">
          Could not refresh the list. {refreshError}
        </p>
      )}
      <HouseholdList view={view} afterChange={reload} onRetry={retry} onShowMore={() => setVisibleLimit((limit) => limit + ROWS_PER_PAGE)} />
    </section>
  );
}

type OpenPanelProps = {
  panel: ClosablePanel<RegistryPanelName>;
  afterChange: () => Promise<void>;
};

function OpenPanel({ panel, afterChange }: OpenPanelProps) {
  if (panel.openPanel === null) {
    return null;
  }
  const title = panel.openPanel === "import" ? "Import plates from CSV" : "Add household";
  return (
    <RegistryPanel title={title} isClosing={panel.isClosing} onAnimationEnd={panel.finishClosing}>
      {panel.openPanel === "import" ? (
        <VehicleImport afterChange={afterChange} onDone={panel.close} />
      ) : (
        <HouseholdForm afterChange={afterChange} onDone={panel.close} />
      )}
    </RegistryPanel>
  );
}
