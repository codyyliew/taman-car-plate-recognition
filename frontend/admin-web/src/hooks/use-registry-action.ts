"use client";

import { useCallback, useState } from "react";
import { describeRegistryError } from "@/lib/registry-view";

export type RegistryAction = {
  isBusy: boolean;
  errorMessage: string | null;
  run: (change: () => Promise<unknown>) => Promise<boolean>;
};

export function useRegistryAction(afterChange: () => Promise<void>): RegistryAction {
  const [isBusy, setIsBusy] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const run = useCallback(
    async (change: () => Promise<unknown>) => {
      setIsBusy(true);
      setErrorMessage(null);
      try {
        await change();
        await afterChange();
        return true;
      } catch (error) {
        setErrorMessage(describeRegistryError(error));
        return false;
      } finally {
        setIsBusy(false);
      }
    },
    [afterChange],
  );

  return { isBusy, errorMessage, run };
}
