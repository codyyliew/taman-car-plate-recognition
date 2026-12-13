"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { isCurrentSection, NAVIGATION_ITEMS } from "@/lib/navigation";

export function MainNavigation() {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="shell-navigation-container">
      <ul className="shell-navigation">
        {NAVIGATION_ITEMS.map((item) => (
          <li key={item.href}>
            <Link
              className="navigation-link"
              href={item.href}
              aria-current={isCurrentSection(pathname, item.href) ? "page" : undefined}
            >
              {item.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
