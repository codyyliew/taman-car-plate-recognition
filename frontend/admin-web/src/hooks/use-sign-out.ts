"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState, type AnimationEvent } from "react";
import { apiClient } from "@/lib/api";
import { signOut } from "@/lib/auth";
import { LOGIN_PATH } from "@/lib/session-routing";

export type SignOutControls = {
  isLeaving: boolean;
  hasFailed: boolean;
  startSignOut: () => void;
  finishSignOut: (event: AnimationEvent<HTMLElement>) => void;
};

export function useSignOut(): SignOutControls {
  const router = useRouter();
  const [isLeaving, setIsLeaving] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);

  const startSignOut = useCallback(() => {
    setHasFailed(false);
    signOut(apiClient).then(
      () => setIsLeaving(true),
      () => setHasFailed(true),
    );
  }, []);

  const finishSignOut = useCallback(
    (event: AnimationEvent<HTMLElement>) => {
      const isExitOfShell = event.target === event.currentTarget && event.animationName === "exit";
      if (isLeaving && isExitOfShell) {
        router.replace(LOGIN_PATH);
      }
    },
    [isLeaving, router],
  );

  return { isLeaving, hasFailed, startSignOut, finishSignOut };
}
