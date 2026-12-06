import type { ElementType, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type SectionVariant = "paper" | "ink" | "surface";

export function Container({ className, children, as: Tag = "div" }: { className?: string; children: ReactNode; as?: ElementType }) {
  return <Tag className={cn("container-page", className)}>{children}</Tag>;
}

/**
 * Full-bleed band. paper = page background, surface = tinted band,
 * ink = always Night colours regardless of the active theme.
 * Layout rhythm rule: never place two adjacent sections with the same structure.
 */
export function Section({
  variant = "paper",
  id,
  className,
  innerClassName,
  children,
  labelledBy,
}: {
  variant?: SectionVariant;
  id?: string;
  className?: string;
  innerClassName?: string;
  children: ReactNode;
  labelledBy?: string;
}) {
  return (
    <section
      id={id}
      aria-labelledby={labelledBy}
      className={cn(
        "relative w-full py-16 sm:py-24",
        variant === "paper" && "bg-bg text-text",
        variant === "surface" && "border-y border-line bg-surface text-text",
        variant === "ink" && "theme-night bg-bg text-text",
        className,
      )}
    >
      <Container className={innerClassName}>{children}</Container>
    </section>
  );
}

export function Eyebrow({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("t-label text-accent", className)}>{children}</p>;
}
