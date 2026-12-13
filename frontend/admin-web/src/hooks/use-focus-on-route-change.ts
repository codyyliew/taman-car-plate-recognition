"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, type RefObject } from "react";

export function useFocusOnRouteChange(target: RefObject<HTMLElement | null>): void {
  const pathname = usePathname();
  const previousPathname = useRef(pathname);
  useEffect(() => {
    if (previousPathname.current === pathname) {
      return;
    }
    previousPathname.current = pathname;
    target.current?.focus();
  }, [pathname, target]);
}
