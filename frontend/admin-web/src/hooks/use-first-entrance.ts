"use client";

import { useEffect, useState } from "react";

export const STAGGER_CAP = 20;
const ENTRANCE_MILLISECONDS = 250 + STAGGER_CAP * 15;

export function useFirstEntrance(hasContent: boolean): boolean {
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
