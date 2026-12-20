"use client";

import { motion, useReducedMotion } from "motion/react";

const K = 60;
const DENSE = ["Refund policy overview", "Returns window", "Shipping times", "Error E-4102 fix"];
const BM25 = ["Error E-4102 fix", "Refund policy overview", "E-4102 changelog", "Returns window"];

function fuse() {
  const score = new Map<string, number>();
  for (const list of [DENSE, BM25]) {
    list.forEach((name, i) => score.set(name, (score.get(name) ?? 0) + 1 / (K + i + 1)));
  }
  return [...score.entries()].sort((a, b) => b[1] - a[1]);
}

function Column({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2 rounded-2xl border bg-card/60 p-3">
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </div>
      <ol className="space-y-1.5">{children}</ol>
    </div>
  );
}

/** Two ranked lists merged by Reciprocal Rank Fusion, computed live from the ranks. */
export function RetrievalViz() {
  const reduced = useReducedMotion();
  const fused = fuse();
  const top = fused[0][1];
  const row = "flex items-center gap-2 rounded-lg bg-muted/60 px-2.5 py-1.5 text-xs";
  return (
    <div className="grid gap-3 md:grid-cols-3">
      <Column title="Meaning" hint="Dense vectors">
        {DENSE.map((name, i) => (
          <li key={name} className={row}><span className="font-mono text-muted-foreground">{i + 1}</span>{name}</li>
        ))}
      </Column>
      <Column title="Keywords" hint="BM25">
        {BM25.map((name, i) => (
          <li key={name} className={row}><span className="font-mono text-muted-foreground">{i + 1}</span>{name}</li>
        ))}
      </Column>
      <Column title="Fused" hint={`1 / (${K} + rank), summed`}>
        {fused.map(([name, value], i) => (
          <motion.li
            key={name}
            initial={reduced ? false : { opacity: 0, x: -8 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            transition={{ delay: i * 0.08 }}
            className="relative overflow-hidden rounded-lg bg-muted/60 px-2.5 py-1.5 text-xs"
          >
            <motion.span
              aria-hidden
              className="absolute inset-y-0 left-0 bg-primary/20"
              initial={reduced ? false : { width: 0 }}
              whileInView={{ width: `${(value / top) * 100}%` }}
              viewport={{ once: true }}
              transition={{ delay: 0.2 + i * 0.08, duration: 0.5 }}
              style={reduced ? { width: `${(value / top) * 100}%` } : undefined}
            />
            <span className="relative flex items-center gap-2">
              <span className="font-mono text-muted-foreground">{i + 1}</span>
              <span className="flex-1">{name}</span>
              <span className="font-mono tabular-nums text-muted-foreground">{value.toFixed(4)}</span>
            </span>
          </motion.li>
        ))}
      </Column>
    </div>
  );
}
