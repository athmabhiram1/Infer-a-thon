"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { ButtonLink } from "@/components/ui/Button";
import { ApiStatusChip } from "./ApiStatusChip";
import { MobileMenu } from "./MobileMenu";
import { ThemeToggle } from "./ThemeToggle";
import { CONSOLE_NAV, PRODUCT_NAV, isActive, type NavItem } from "./nav";

export function BrandMark({ className }: { className?: string }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2.5", className)} aria-label="BatonGate home">
      <span aria-hidden className="relative block h-[22px] w-[22px] rounded-[2px] bg-accent">
        <span className="absolute left-[5px] top-[5px] h-3 w-3 rounded-[1px] border-2 border-on-accent" />
      </span>
      <span className="font-display text-[21px] font-bold leading-none tracking-[-0.01em]">BatonGate</span>
    </Link>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const navRef = useRef<HTMLElement | null>(null);
  const linkRefs = useRef<Map<string, HTMLAnchorElement>>(new Map());
  const [bar, setBar] = useState<{ x: number; w: number } | null>(null);

  const activeHref = [...PRODUCT_NAV, ...CONSOLE_NAV].find((i) => isActive(pathname, i.href))?.href ?? null;

  const measure = useCallback(() => {
    const nav = navRef.current;
    const el = activeHref ? linkRefs.current.get(activeHref) : null;
    if (!nav || !el || nav.offsetParent === null) {
      setBar(null);
      return;
    }
    setBar({ x: el.offsetLeft, w: el.offsetWidth });
  }, [activeHref]);

  useLayoutEffect(measure, [measure]);
  useEffect(() => {
    window.addEventListener("resize", measure);
    document.fonts?.ready.then(measure).catch(() => {});
    return () => window.removeEventListener("resize", measure);
  }, [measure]);

  useEffect(() => setMenuOpen(false), [pathname]);

  const link = (item: NavItem) => {
    const active = item.href === activeHref;
    return (
      <Link
        key={item.href}
        href={item.href}
        ref={(el) => {
          if (el) linkRefs.current.set(item.href, el);
          else linkRefs.current.delete(item.href);
        }}
        aria-current={active ? "page" : undefined}
        className={cn(
          "relative inline-flex h-16 items-center whitespace-nowrap px-2 text-[13px] font-bold transition-colors duration-150 xl:px-3 xl:text-[14px]",
          active ? "text-text" : "text-text-muted hover:text-text",
        )}
      >
        {item.label}
      </Link>
    );
  };

  return (
    <header className="sticky top-0 z-50 h-16 border-b border-line bg-bg/95 backdrop-blur-sm">
      <div className="container-page flex h-full items-center gap-6">
        <BrandMark />
        <nav ref={navRef} aria-label="Primary" className="relative ml-2 hidden h-full items-center lg:flex">
          <div className="flex items-center">{PRODUCT_NAV.map(link)}</div>
          <span aria-hidden className="mx-3 h-6 w-px bg-line" />
          <div className="flex items-center">{CONSOLE_NAV.map(link)}</div>
          <span
            aria-hidden
            className="pointer-events-none absolute bottom-0 left-0 h-[2px] bg-accent transition-[transform,width,opacity] duration-200 ease-out"
            style={{ width: bar?.w ?? 0, transform: `translateX(${bar?.x ?? 0}px)`, opacity: bar ? 1 : 0 }}
          />
        </nav>
        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <ApiStatusChip variant="responsive" className="hidden lg:inline-flex" />
          <ApiStatusChip variant="dot" className="px-2 lg:hidden" />
          <ButtonLink href="/run-locally" variant="secondary" size="sm" className="hidden lg:inline-flex">
            Run locally
          </ButtonLink>
          <ThemeToggle />
          <button
            type="button"
            className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line text-text lg:hidden"
            aria-label="Open menu"
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            onClick={() => setMenuOpen(true)}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" stroke="currentColor" strokeWidth="1.6" aria-hidden>
              <path d="M2 4h12M2 8h12M2 12h12" />
            </svg>
          </button>
        </div>
      </div>
      <MobileMenu open={menuOpen} onClose={() => setMenuOpen(false)} pathname={pathname} />
    </header>
  );
}
