import Link from "next/link";
import {
  ArrowRight,
  FileInput,
  Languages,
  Layers,
  MessagesSquare,
  Quote,
  ScanText,
  ShieldCheck,
  Sparkles,
  Telescope,
} from "lucide-react";
import { AnswerTheater } from "@/components/landing/answer-theater";
import { Constellation } from "@/components/landing/constellation";
import { HeroVisual } from "@/components/landing/hero-visual";
import { PipelineViz } from "@/components/landing/pipeline";
import { RetrievalViz } from "@/components/landing/retrieval-viz";
import { Section } from "@/components/landing/section";
import { Brand } from "@/components/layout/brand";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { ThemeToggle } from "@/components/layout/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const STEPS = [
  { icon: FileInput, label: "Upload" },
  { icon: Layers, label: "Index" },
  { icon: MessagesSquare, label: "Ask" },
];

const CAPABILITIES = [
  { icon: Telescope, label: "Hybrid search" },
  { icon: Quote, label: "Page citations" },
  { icon: Languages, label: "Bengali + English" },
  { icon: ScanText, label: "OCR repair" },
  { icon: Sparkles, label: "Says when unsure" },
  { icon: ShieldCheck, label: "Private by default" },
];

const FORMATS = ["PDF", "TXT", "Markdown"];

export default function LandingPage() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-4">
          <Brand />
          <nav className="ml-auto flex items-center gap-1" aria-label="Site">
            <Link href="/demo" className={buttonVariants({ variant: "ghost", size: "sm" })}>Demo</Link>
            <Link href="/login" className={buttonVariants({ variant: "ghost", size: "sm" })}>Sign in</Link>
            <ThemeToggle />
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <div className="relative overflow-hidden">
          <div className="bg-grid pointer-events-none absolute inset-0" aria-hidden />
          <div className="aurora" aria-hidden />
          <Constellation className="pointer-events-none absolute inset-0 size-full opacity-60 [mask-image:radial-gradient(ellipse_80%_70%_at_50%_40%,#000_30%,transparent_100%)]" />
          <div className="relative mx-auto grid max-w-5xl items-center gap-8 px-4 py-16 md:grid-cols-2 md:py-24">
            <div className="space-y-6">
              <h1 className="text-4xl leading-tight font-semibold tracking-tight text-balance md:text-5xl">
                <span className="text-gradient">Ask your documents.</span>
                <br />
                Get cited answers.
              </h1>
              <p className="max-w-md text-muted-foreground">
                Upload PDFs and notes, search them by meaning and by exact words, and see the page every answer came from.
              </p>
              <div className="flex flex-wrap gap-3">
                <Link href="/register" className={cn(buttonVariants({ size: "lg" }), "h-10 px-4 text-sm")}>
                  Try RAGFlow <ArrowRight aria-hidden />
                </Link>
                <Link href="/demo" className={cn(buttonVariants({ variant: "outline", size: "lg" }), "h-10 px-4 text-sm")}>
                  Explore demo
                </Link>
              </div>
            </div>
            <HeroVisual />
          </div>
        </div>

        <Section id="how" title="How it works">
          <ol className="grid grid-cols-3 gap-3">
            {STEPS.map(({ icon: Icon, label }, i) => (
              <li key={label} className="flex flex-col items-center gap-3 rounded-2xl border bg-card/60 p-5">
                <span className="flex size-11 items-center justify-center rounded-xl bg-accent text-accent-foreground"><Icon className="size-5" aria-hidden /></span>
                <span className="text-sm font-medium"><span className="mr-1.5 font-mono text-xs text-muted-foreground">{i + 1}</span>{label}</span>
              </li>
            ))}
          </ol>
        </Section>

        <Section id="capabilities" title="Built for trustworthy answers">
          <ul className="grid grid-cols-2 gap-3 md:grid-cols-3">
            {CAPABILITIES.map(({ icon: Icon, label }) => (
              <li key={label}>
                <SpotlightCard className="flex items-center gap-3 px-4 py-3.5 text-sm">
                  <Icon className="size-4 shrink-0 text-primary" aria-hidden />
                  {label}
                </SpotlightCard>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="retrieval" title="Two searches, one ranking">
          <RetrievalViz />
        </Section>

        <Section id="citations" title="Every answer points to its source">
          <AnswerTheater />
        </Section>

        <Section id="pipeline" title="Under the hood">
          <PipelineViz />
        </Section>

        <Section id="formats" title="Works with">
          <ul className="flex flex-wrap gap-2">
            {FORMATS.map((format) => (
              <li key={format} className="rounded-full border bg-card/60 px-4 py-1.5 font-mono text-sm">{format}</li>
            ))}
          </ul>
        </Section>

        <section className="mx-auto flex max-w-5xl flex-col items-center gap-4 px-4 py-16 text-center">
          <h2 className="text-2xl font-semibold tracking-tight">See it on real documents</h2>
          <div className="flex flex-wrap justify-center gap-3">
            <Link href="/demo" className={cn(buttonVariants({ size: "lg" }), "h-10 px-4 text-sm")}>Explore demo</Link>
            <Link href="/register" className={cn(buttonVariants({ variant: "outline", size: "lg" }), "h-10 px-4 text-sm")}>Create account</Link>
          </div>
        </section>
      </main>

      <footer className="border-t py-6 text-center text-xs text-muted-foreground">
        RAGFlow · open source ·{" "}
        <a className="underline-offset-4 hover:underline" href="https://github.com/MuhammadAsir/Production-RAG-Pipeline-with-Hybrid-Search">GitHub</a>
      </footer>
    </div>
  );
}
