"use client";

import { useCallback, useRef, useState, type AnimationEvent } from "react";

export type ClosablePanel<Panel extends string> = {
  openPanel: Panel | null;
  isClosing: boolean;
  open: (panel: Panel) => void;
  close: () => void;
  finishClosing: (event: AnimationEvent<HTMLElement>) => void;
};

export function useClosablePanel<Panel extends string>(): ClosablePanel<Panel> {
  const [openPanel, setOpenPanel] = useState<Panel | null>(null);
  const [isClosing, setIsClosing] = useState(false);
  const opener = useRef<HTMLElement | null>(null);

  const open = useCallback((panel: Panel) => {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setIsClosing(false);
    setOpenPanel(panel);
  }, []);

  const close = useCallback(() => setIsClosing(true), []);

  const finishClosing = useCallback(
    (event: AnimationEvent<HTMLElement>) => {
      if (!isClosing || event.target !== event.currentTarget || event.animationName !== "exit") {
        return;
      }
      setIsClosing(false);
      setOpenPanel(null);
      opener.current?.focus();
    },
    [isClosing],
  );

  return { openPanel, isClosing, open, close, finishClosing };
}
