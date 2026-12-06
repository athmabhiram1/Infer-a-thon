import Link from "next/link";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost";
export type ButtonSize = "sm" | "md";

type Common = {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** primary only: drop the hard offset shadow (spec: exactly one hard shadow per screen) */
  flat?: boolean;
  children?: ReactNode;
  className?: string;
};

export function buttonClasses({ variant = "primary", size = "md", flat = false, className }: Common = {}): string {
  return cn(
    "inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-sm border font-bold",
    "transition-[transform,box-shadow,background-color,color,border-color] duration-[120ms] ease-out",
    "disabled:pointer-events-none disabled:opacity-50 aria-disabled:pointer-events-none aria-disabled:opacity-50",
    size === "md" ? "h-11 px-5 text-[14px]" : "h-9 px-3.5 text-[13px]",
    variant === "primary" &&
      cn(
        "border-accent bg-accent text-on-accent hover:border-accent-hover hover:bg-accent-hover",
        !flat && "shadow-hard active:translate-x-[2px] active:translate-y-[2px] active:shadow-[1px_1px_0_var(--line)]",
        flat && "active:translate-y-px",
      ),
    variant === "secondary" && "border-accent bg-transparent text-accent hover:bg-accent-wash active:translate-y-px",
    variant === "ghost" && "border-transparent bg-transparent text-text-muted hover:bg-surface hover:text-text active:translate-y-px",
    className,
  );
}

export function Button({
  variant,
  size,
  flat,
  className,
  type = "button",
  ...rest
}: Common & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={buttonClasses({ variant, size, flat, className })} {...rest} />;
}

export function ButtonLink({
  href,
  variant,
  size,
  flat,
  className,
  children,
  ...rest
}: Common & { href: string } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  const cls = buttonClasses({ variant, size, flat, className });
  if (/^https?:\/\//.test(href)) {
    return (
      <a href={href} className={cls} rel="noreferrer" {...rest}>
        {children}
      </a>
    );
  }
  return (
    <Link href={href} className={cls} {...rest}>
      {children}
    </Link>
  );
}
