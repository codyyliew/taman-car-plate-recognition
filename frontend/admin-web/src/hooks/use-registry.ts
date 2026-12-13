"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api";
import { listHouseholds, listVehicles } from "@/lib/registry";
import { describeRegistryError, type Registry, type RegistryState } from "@/lib/registry-view";

async function loadRegistry(): Promise<Registry> {
  const [households, vehicles] = await Promise.all([listHouseholds(apiClient), listVehicles(apiClient)]);
  return { households, vehicles };
}

export type RegistryControls = {
  state: RegistryState;
  refreshError: string | null;
  reload: () => Promise<void>;
  retry: () => void;
};

export function useRegistry(): RegistryControls {
  const [state, setState] = useState<RegistryState>({ kind: "loading" });
  const [refreshError, setRefreshError] = useState<string | null>(null);

  const reload = useCallback(
    () =>
      loadRegistry().then(
        (registry) => {
          setState({ kind: "loaded", registry });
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
