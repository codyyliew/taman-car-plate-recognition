"use client";

import { useClosablePanel } from "@/hooks/use-closable-panel";
import { useGateDirectory } from "@/hooks/use-gate-directory";
import { viewForGates } from "@/lib/gate-view";
import { RegistryPanel } from "../registry/registry-panel";
import { GateForm } from "./gate-form";
import { GateList } from "./gate-list";

export function GateDirectory() {
  const { state, refreshError, reload, retry } = useGateDirectory();
  const panel = useClosablePanel<"add-gate">();

  return (
    <section className="registry">
      <div className="registry-header">
        <h1>Gates</h1>
        <button className="button button-primary" type="button" onClick={() => panel.open("add-gate")}>
          Add gate
        </button>
      </div>
      {panel.openPanel && (
        <RegistryPanel title="Add gate" isClosing={panel.isClosing} onAnimationEnd={panel.finishClosing}>
          <GateForm afterChange={reload} onDone={panel.close} />
        </RegistryPanel>
      )}
      {refreshError && state.kind === "loaded" && (
        <p className="notice notice-error" role="alert">
          Could not refresh the list. {refreshError}
        </p>
      )}
      <GateList view={viewForGates(state)} afterChange={reload} onRetry={retry} />
    </section>
  );
}
