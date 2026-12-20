import Link from "next/link";

/** Three stacked sheets feeding one point: documents becoming one searchable index. */
export function LogoMark({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="9" className="fill-primary" />
      <g className="stroke-primary-foreground" fill="none" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M8 10.5h8M8 16h6M8 21.5h8" />
        <path d="M18 10.5c3 0 4 2.2 4 5.5s-1 5.5-4 5.5" />
        <circle cx="23.5" cy="16" r="1.4" className="fill-primary-foreground" />
      </g>
    </svg>
  );
}

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label="RAGFlow home">
      <LogoMark />
      <span className="text-base font-semibold tracking-tight">RAGFlow</span>
    </Link>
  );
}
