import * as React from "react";
import { cn } from "@/lib/utils";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "secondary" | "outline" | "destructive" | "ghost";
  size?: "default" | "sm" | "lg";
}

export function Button({ className, variant = "default", size = "default", ...props }: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center whitespace-nowrap rounded-md text-sm font-medium transition-colors",
        "focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50",
        "h-9 px-4 py-2",
        variant === "default" && "bg-primary text-primary-foreground shadow hover:opacity-90",
        variant === "secondary" && "bg-secondary text-secondary-foreground hover:opacity-80",
        variant === "outline" && "border border-input bg-background shadow-sm hover:bg-secondary",
        variant === "destructive" && "bg-destructive text-destructive-foreground shadow-sm hover:opacity-90",
        variant === "ghost" && "hover:bg-secondary",
        size === "sm" && "h-8 rounded-md px-3 text-xs",
        size === "lg" && "h-10 rounded-md px-8",
        className
      )}
      {...props}
    />
  );
}
