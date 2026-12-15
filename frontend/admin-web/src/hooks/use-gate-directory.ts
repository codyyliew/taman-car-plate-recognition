"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api";
import { listGateDevices, listGates } from "@/lib/gates";
import type { GateDirectory, GateDirectoryState } from "@/lib/gate-view";
import { describeRegistryError } from "@/lib/registry-view";

async function loadGateDirectory(): Promise<GateDirectory> {
  const [gates, devices] = await Promise.all([listGates(apiClient), listGateDevices(apiClient)]);
  return { gates, devices };
}

export type GateDirectoryControls = {
  state: GateDirectoryState;
  refreshError: string | null;
  reload: () => Promise<void>;
  retry: () => void;
};

export function useGateDirectory(): GateDirectoryControls {
  const [state, setState] = useState<GateDirectoryState>({ kind: "loading" });
  const [refreshError, setRefreshError] = useState<string | null>(null);

  const reload = useCallback(
    () =>
      loadGateDirectory().then(
        (directory) => {
          setState({ kind: "loaded", directory });
          setRefreshError(null);
        },
        (error: unknown) => {
          const message = describeRegistryError(error);
          setState((previous) => (previous.kind === "loaded" ? previous : { kind: "failed", message }));
          setRefreshError(message);
        },
      ),
    [],
  );

  const retry = useCallback(() => {
    setState({ kind: "loading" });
    void reload();
  }, [reload]);

  useEffect(() => {
    reload();
  }, [reload]);

  return { state, refreshError, reload, retry };
}
