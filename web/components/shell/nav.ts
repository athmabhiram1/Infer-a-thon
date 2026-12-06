export type NavItem = { label: string; href: string };

export const PRODUCT_NAV: readonly NavItem[] = [
  { label: "Overview", href: "/" },
  { label: "How it works", href: "/how-it-works" },
  { label: "SIE models", href: "/models" },
];

export const CONSOLE_NAV: readonly NavItem[] = [
  { label: "Cockpit", href: "/cockpit" },
  { label: "SRE", href: "/sre" },
  { label: "Verify", href: "/verify" },
  { label: "Evals", href: "/evals" },
  { label: "Ledger", href: "/ledger" },
];

export const ALL_NAV: readonly NavItem[] = [...PRODUCT_NAV, ...CONSOLE_NAV];

export function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
