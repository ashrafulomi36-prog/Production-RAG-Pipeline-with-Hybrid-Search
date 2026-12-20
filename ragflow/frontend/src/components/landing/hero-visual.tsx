"use client";

import { motion, useReducedMotion } from "motion/react";

/** Documents flowing into one index and out as a cited answer. Light SVG, no 3D. */
export function HeroVisual() {
  const reduced = useReducedMotion();
  const float = (delay: number) =>
    reduced ? {} : { animate: { y: [0, -6, 0] }, transition: { duration: 5, repeat: Infinity, ease: "easeInOut" as const, delay } };

  const sheet = (x: number, y: number, delay: number, label: string) => (
    <motion.g key={label} {...float(delay)}>
      <rect x={x} y={y} width="86" height="62" rx="9" className="fill-card stroke-border" strokeWidth="1.2" />
      <rect x={x + 10} y={y + 12} width="40" height="5" rx="2.5" className="fill-primary/70" />
      <rect x={x + 10} y={y + 24} width="62" height="4" rx="2" className="fill-muted-foreground/40" />
      <rect x={x + 10} y={y + 33} width="54" height="4" rx="2" className="fill-muted-foreground/40" />
      <text x={x + 10} y={y + 53} className="fill-muted-foreground font-mono" fontSize="9">{label}</text>
    </motion.g>
  );

  return (
    <svg viewBox="0 0 520 380" role="img" aria-label="Documents flow into a search index and come out as an answer with a citation" className="h-auto w-full">
      <defs>
        <radialGradient id="core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="var(--primary)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="var(--primary)" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Paths: documents to index, index to answer. */}
      {[78, 168, 258].map((y) => (
        <path key={y} d={`M96 ${y + 31} C 170 ${y + 31}, 170 190, 232 190`} fill="none" className="flow-line stroke-primary/60" strokeWidth="1.6" />
      ))}
      <path d="M288 190 C 330 190, 336 190, 372 190" fill="none" className="flow-line stroke-primary/60" strokeWidth="1.6" />

      {/* Documents */}
      {sheet(14, 78, 0, "PDF")}
      {sheet(14, 168, 0.8, "MD")}
      {sheet(14, 258, 1.6, "TXT")}

      {/* Index node */}
      <circle cx="260" cy="190" r="64" fill="url(#core)" />
      <circle cx="260" cy="190" r="30" className="pulse-ring fill-none stroke-primary" strokeWidth="1.4" />
      <circle cx="260" cy="190" r="28" className="fill-card stroke-primary" strokeWidth="1.6" />
      {[[-12, -8], [10, -12], [14, 8], [-6, 13], [0, 0]].map(([dx, dy], i) => (
        <circle key={i} cx={260 + dx} cy={190 + dy} r={i === 4 ? 4 : 2.6} className="fill-primary" />
      ))}
      {[[-12, -8, 10, -12], [10, -12, 14, 8], [14, 8, -6, 13], [-6, 13, -12, -8], [0, 0, 10, -12], [0, 0, -6, 13]].map(([a, b, c, d], i) => (
        <line key={i} x1={260 + a} y1={190 + b} x2={260 + c} y2={190 + d} className="stroke-primary/60" strokeWidth="1" />
      ))}
      <text x="260" y="244" textAnchor="middle" className="fill-muted-foreground font-mono" fontSize="9">meaning + keywords</text>

      {/* Answer */}
      <motion.g {...float(0.4)}>
        <rect x="374" y="126" width="136" height="128" rx="12" className="fill-card stroke-border" strokeWidth="1.2" />
        <rect x="388" y="142" width="86" height="5" rx="2.5" className="fill-foreground/70" />
        <rect x="388" y="156" width="108" height="4" rx="2" className="fill-muted-foreground/40" />
        <rect x="388" y="166" width="96" height="4" rx="2" className="fill-muted-foreground/40" />
        <rect x="388" y="176" width="102" height="4" rx="2" className="fill-muted-foreground/40" />
        <rect x="388" y="204" width="112" height="34" rx="8" className="fill-accent stroke-primary" strokeWidth="1" />
        <rect x="396" y="212" width="16" height="16" rx="4" className="fill-primary" />
        <text x="404" y="224" textAnchor="middle" className="fill-primary-foreground font-semibold" fontSize="10">1</text>
        <text x="420" y="220" className="fill-foreground font-medium" fontSize="9">report.pdf</text>
        <text x="420" y="231" className="fill-muted-foreground" fontSize="8">Page 4</text>
      </motion.g>
    </svg>
  );
}
