"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { cn } from "@/lib/cn";
import { ButtonLink } from "@/components/ui/Button";
import { ApiStatusChip } from "./ApiStatusChip";
import { CONSOLE_NAV, PRODUCT_NAV, isActive, type NavItem } from "./nav";
import { ThemeToggle } from "./ThemeToggle";

/** Full-screen sheet below 1024px, same grouping as the desktop nav. Esc closes, body scroll locked. */
export function MobileMenu({ open, onClose, pathname }: { open: boolean; onClose: () => void; pathname: string }) {
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  // onClose is a new function on every header render: read it through a ref so a re-render
  // does not re-run the effect below and pull focus back to the close button.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });
  /** Esc / close button: close and give focus back to the menu button. */
  const dismiss = () => {
    onCloseRef.current();
    document.querySelector<HTMLElement>('[aria-controls="mobile-menu"]')?.focus();
  };

  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onCloseRef.current();
        document.querySelector<HTMLElement>('[aria-controls="mobile-menu"]')?.focus();
        return;
      }
      if (e.key !== "Tab") return;
      // aria-modal: keep Tab / Shift+Tab inside the sheet
      const root = dialogRef.current;
      if (!root) return;
      const items = [...root.querySelectorAll<HTMLElement>("a[href], button:not([disabled])")];
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      const inside = root.contains(document.activeElement);
      if (e.shiftKey && (!inside || document.activeElement === first)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (!inside || document.activeElement === last)) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);
  if (!open) return null;

  const group = (title: string, items: readonly NavItem[]) => (
    <div>
      <p className="t-label mb-2 text-text-dim">{title}</p>
      <ul className="m-0 list-none border-t border-line p-0">
        {items.map((i) => {
          const active = isActive(pathname, i.href);
          return (
            <li key={i.href} className="border-b border-line">
              <Link
                href={i.href}
                onClick={onClose}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex h-14 items-center justify-between font-display text-[22px] font-bold",
                  active ? "text-accent" : "text-text",
                )}
              >
                {i.label}
                {active && <span aria-hidden className="h-[2px] w-6 bg-accent" />}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );

  return (
    <div ref={dialogRef} id="mobile-menu" role="dialog" aria-modal="true" aria-label="Menu" className="fixed inset-0 z-[120] overflow-y-auto bg-bg lg:hidden">
      <div className="container-page flex h-16 items-center justify-between border-b border-line">
        <span className="font-display text-[21px] font-bold">BatonGate</span>
        <button
          ref={closeRef}
          type="button"
          onClick={dismiss}
          aria-label="Close menu"
          className="inline-flex h-9 w-9 items-center justify-center rounded-sm border border-line"
        >
          <svg width="16" height="16" viewBox="0 0 16 16" stroke="currentColor" strokeWidth="1.6" aria-hidden>
            <path d="M3 3l10 10M13 3L3 13" />
          </svg>
        </button>
      </div>
      <div className="container-page space-y-8 py-8">
        {group("Product", PRODUCT_NAV)}
        {group("Console", CONSOLE_NAV)}
        <div className="flex flex-wrap items-center gap-3">
          <ButtonLink href="/run-locally" variant="secondary" onClick={onClose}>
            Run locally
          </ButtonLink>
          <ThemeToggle />
          <ApiStatusChip variant="full" />
        </div>
      </div>
    </div>
  );
}
