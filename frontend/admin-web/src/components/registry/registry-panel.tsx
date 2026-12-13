import type { AnimationEvent, ReactNode } from "react";

type RegistryPanelProps = {
  title: string;
  isClosing: boolean;
  onAnimationEnd: (event: AnimationEvent<HTMLElement>) => void;
  children: ReactNode;
};

export function RegistryPanel({ title, isClosing, onAnimationEnd, children }: RegistryPanelProps) {
  const className = isClosing ? "registry-panel is-closing" : "registry-panel";
  return (
    <section className={className} aria-label={title} onAnimationEnd={onAnimationEnd}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
