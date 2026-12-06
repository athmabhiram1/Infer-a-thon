import type { CSSProperties, HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { cn } from "@/lib/cn";
import { VERDICT_VAR, type Verdict } from "@/lib/verdict";

/** Table primitives. Wrap in <TableWrap> for horizontal scroll on small screens. */
export function TableWrap({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("w-full overflow-x-auto border-y border-line", className)}>{children}</div>;
}

export function Table({ className, ...p }: HTMLAttributes<HTMLTableElement>) {
  return <table className={cn("w-full border-collapse text-left", className)} {...p} />;
}

export function THead({ className, ...p }: HTMLAttributes<HTMLTableSectionElement>) {
  return <thead className={cn("border-b border-line", className)} {...p} />;
}

export function TBody({ className, ...p }: HTMLAttributes<HTMLTableSectionElement>) {
  return <tbody className={className} {...p} />;
}

export function TH({ className, ...p }: ThHTMLAttributes<HTMLTableCellElement>) {
  return <th scope="col" className={cn("t-label whitespace-nowrap px-3 py-2.5 text-text-dim", className)} {...p} />;
}

export function TD({ className, mono = false, ...p }: TdHTMLAttributes<HTMLTableCellElement> & { mono?: boolean }) {
  return <td className={cn("px-3 py-2.5 align-top", mono ? "t-mono" : "t-body", className)} {...p} />;
}

/**
 * Row with a 4px verdict-coloured left edge, optional selected wash and rise-in stagger
 * (`index` * 60ms). Clickable rows get hover wash and keyboard activation.
 */
export function TR({
  verdict,
  selected = false,
  index,
  onClick,
  expanded,
  className,
  children,
  ...rest
}: {
  verdict?: Verdict | null;
  selected?: boolean;
  /** stagger position for the 60ms rise-in */
  index?: number;
  onClick?: () => void;
  /** sets aria-expanded for expandable rows */
  expanded?: boolean;
  className?: string;
  children: ReactNode;
} & Omit<HTMLAttributes<HTMLTableRowElement>, "onClick" | "children" | "className">) {
  const style = {
    "--edge": verdict ? VERDICT_VAR[verdict] : "transparent",
    ...(index !== undefined ? { "--d": `${Math.min(index, 20) * 60}ms` } : {}),
  } as CSSProperties;
  return (
    <tr
      style={style}
      aria-selected={selected || undefined}
      aria-expanded={expanded}
      tabIndex={onClick ? 0 : undefined}
      onClick={onClick}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
      className={cn(
        "row-edge border-b border-line transition-colors duration-150",
        index !== undefined && "row-rise",
        selected && "bg-accent-wash",
        onClick && "cursor-pointer hover:bg-surface",
        selected && onClick && "hover:bg-accent-wash",
        className,
      )}
      {...rest}
    >
      {children}
    </tr>
  );
}

/** Detail row shown under an expandable TR. Renders nothing when closed. */
export function TRExpand({ open, colSpan, children }: { open: boolean; colSpan: number; children: ReactNode }) {
  if (!open) return null;
  return (
    <tr className="border-b border-line bg-surface">
      <td colSpan={colSpan} className="px-4 py-3">
        {children}
      </td>
    </tr>
  );
}
