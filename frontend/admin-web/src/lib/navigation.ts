export type NavigationItem = { href: string; label: string };

export const NAVIGATION_ITEMS: readonly NavigationItem[] = [
  { href: "/households", label: "Households" },
  { href: "/events", label: "Events" },
  { href: "/gates", label: "Gates" },
];

export function isCurrentSection(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
