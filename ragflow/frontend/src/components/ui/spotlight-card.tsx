"use client";

import { cn } from "@/lib/utils";

/** A card with a soft light that follows the pointer. Pure CSS variables, no re-render. */
export function SpotlightCard({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      {...props}
      onPointerMove={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        event.currentTarget.style.setProperty("--mx", `${event.clientX - box.left}px`);
        event.currentTarget.style.setProperty("--my", `${event.clientY - box.top}px`);
      }}
      className={cn("spotlight rounded-2xl border", className)}
    >
      {children}
    </div>
  );
}
