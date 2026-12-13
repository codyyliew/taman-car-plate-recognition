"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { apiClient } from "@/lib/api";
import { UnauthenticatedError } from "@/lib/api-client";
import { confirmSignedInAccount } from "@/lib/auth";
import { subscribeToSessionExpiry } from "@/lib/session-expiry";
import { loginPathAfterSessionLoss } from "@/lib/session-routing";
import { viewForAccount, type ShellView } from "@/lib/shell-view";

function useRedirectOnSessionLoss(wasSignedIn: RefObject<boolean>): void {
  const router = useRouter();
  const pathname = usePathname();
  useEffect(
    () =>
      subscribeToSessionExpiry(() => {
        router.replace(loginPathAfterSessionLoss(pathname, wasSignedIn.current));
      }),
    [router, pathname, wasSignedIn],
  );
}

function useRecheckWhenVisible(recheck: () => void): void {
  useEffect(() => {
    function recheckIfVisible() {
      if (document.visibilityState === "visible") {
        recheck();
      }
    }
    document.addEventListener("visibilitychange", recheckIfVisible);
    return () => document.removeEventListener("visibilitychange", recheckIfVisible);
  }, [recheck]);
}

export function useCommitteeSession(): ShellView {
  const pathname = usePathname();
  const [view, setView] = useState<ShellView>({ kind: "checking" });
  const wasSignedIn = useRef(false);
  useRedirectOnSessionLoss(wasSignedIn);

  const recheck = useCallback(() => {
    confirmSignedInAccount(apiClient).then(
      (account) => {
        wasSignedIn.current = true;
        setView(viewForAccount(account));
      },
      (error: unknown) => {
        if (!(error instanceof UnauthenticatedError) && !wasSignedIn.current) {
          setView({ kind: "unreachable" });
        }
      },
    );
  }, []);

  useEffect(recheck, [recheck, pathname]);
  useRecheckWhenVisible(recheck);
  return view;
}
