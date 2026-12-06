import type { Metadata } from "next";
import type { ReactNode } from "react";
import { BatonTimeline } from "@/components/baton/BatonTimeline";
import { KitChain, KitCountUp, KitTable, KitToast } from "@/components/kit/KitClient";
import { ReceiptChain } from "@/components/receipt/ReceiptChain";
import { Receipt } from "@/components/receipt/Receipt";
import { ReceiptNeighbor } from "@/components/receipt/ReceiptNeighbor";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Chip, VerdictChip } from "@/components/ui/Chip";
import { CopyButton } from "@/components/ui/CopyButton";
import { Reveal } from "@/components/ui/Reveal";
import { Container, Section } from "@/components/ui/Section";
import { Skeleton } from "@/components/ui/Skeleton";
import { StatusDot } from "@/components/ui/StatusDot";
import { VerdictStamp } from "@/components/ui/VerdictStamp";
import { WordReveal } from "@/components/ui/WordReveal";
import { STATIONS } from "@/lib/stations";

// Hidden dev route (folder is %5Fkit because a plain _kit folder is private in the App Router). Not linked anywhere.
export const metadata: Metadata = { title: "Component kit", robots: { index: false, follow: false } };

const SAMPLE = {
  evidence_id: "ev_kit_sample",
  verdict: "YELLOW" as const,
  why: ["synthetic: route:quarantine", "synthetic: unknown blast radius"],
  served_by: "local",
  cost_usd: null,
  latency_ms: 4321,
  prev_hash: "0f9e8d7c6b5a49382716f5e4d3c2b1a0",
  entry_hash: "11223344556677889900aabbccddeeff",
};

function Block({ title, children, note }: { title: string; children: ReactNode; note?: string }) {
  return (
    <div className="border-t border-line py-10">
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="t-headline">{title}</h2>
        {note && <p className="t-mono-sm text-text-dim">{note}</p>}
      </div>
      {children}
    </div>
  );
}

const SWATCHES = ["bg", "surface", "surface-2", "line", "text", "text-muted", "text-dim", "accent", "accent-wash", "green", "yellow", "red"] as const;
const SWATCH_CLASS: Record<(typeof SWATCHES)[number], string> = {
  bg: "bg-bg",
  surface: "bg-surface",
  "surface-2": "bg-surface-2",
  line: "bg-line",
  text: "bg-text",
  "text-muted": "bg-text-muted",
  "text-dim": "bg-text-dim",
  accent: "bg-accent",
  "accent-wash": "bg-accent-wash",
  green: "bg-green",
  yellow: "bg-yellow",
  red: "bg-red",
};

export default function KitPage() {
  const asking = STATIONS.map((_, i) => (i < 2 ? "passed" : i === 2 ? "asking" : "waiting")) as ("passed" | "asking" | "waiting")[];
  const failed = STATIONS.map((_, i) => (i < 2 ? "passed" : i === 2 ? "failed" : "waiting")) as ("passed" | "failed" | "waiting")[];
  return (
    <Container className="py-12">
      <p className="t-label text-accent">Dev only</p>
      <h1 className="t-display-lg mt-2 font-display">Component kit</h1>
      <p className="t-body mt-3 max-w-[70ch] text-text-muted">
        Every shared component in every state, for visual QA. All data on this page is synthetic and labelled; nothing here is a real verdict. Toggle the theme in the header to check Night Press.
      </p>

      <Block title="Colour tokens">
        <ul className="m-0 grid list-none grid-cols-3 gap-3 p-0 sm:grid-cols-4 lg:grid-cols-6">
          {SWATCHES.map((s) => (
            <li key={s} className="border border-line">
              <div className={`h-12 ${SWATCH_CLASS[s]}`} />
              <p className="t-mono-sm px-2 py-1">{s}</p>
            </li>
          ))}
        </ul>
      </Block>

      <Block title="Type scale">
        <p className="t-display-xl font-display">Display XL</p>
        <p className="t-display-lg font-display">Display LG</p>
        <p className="t-headline">Headline MD</p>
        <p className="t-body-lg">Body LG, Lato 17/26 sample paragraph text.</p>
        <p className="t-body">Body MD, Lato 14/21 sample paragraph text.</p>
        <p className="t-label">Label SM caps</p>
        <p className="t-mono">Mono MD 0123456789 ev_kit_sample</p>
        <p className="t-mono-sm">Mono SM 0123456789 ev_kit_sample</p>
      </Block>

      <Block title="Buttons" note="primary carries the single hard shadow; press it to see the collapse">
        <div className="flex flex-wrap items-center gap-4">
          <Button>Primary</Button>
          <Button flat>Primary flat</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button disabled>Disabled</Button>
          <Button size="sm" variant="secondary">Small</Button>
          <ButtonLink href="/" variant="secondary">ButtonLink</ButtonLink>
          <CopyButton value="ev_kit_sample" label="Copy id" variant="secondary" />
          <KitToast />
        </div>
      </Block>

      <Block title="Chips and status">
        <div className="flex flex-wrap items-center gap-3">
          <Chip>neutral</Chip>
          <Chip tone="accent">accent</Chip>
          <Chip tone="outline">outline</Chip>
          <Chip mono>mono chip</Chip>
          <VerdictChip verdict="GREEN" />
          <VerdictChip verdict="YELLOW" />
          <VerdictChip verdict="RED" />
          <VerdictChip verdict={null} />
          <span className="t-mono-sm flex items-center gap-2"><StatusDot state="ready" pulse /> ready</span>
          <span className="t-mono-sm flex items-center gap-2"><StatusDot state="warming" /> warming</span>
          <span className="t-mono-sm flex items-center gap-2"><StatusDot state="offline" /> offline</span>
          <span className="t-mono-sm flex items-center gap-2"><StatusDot state="unknown" /> unknown</span>
        </div>
      </Block>

      <Block title="VerdictStamp" note="sm / md / xl, three verdicts and unknown">
        <div className="flex flex-wrap items-end gap-8">
          {(["GREEN", "YELLOW", "RED", null] as const).map((v) => (
            <div key={String(v)} className="flex items-end gap-4">
              <VerdictStamp verdict={v} size="sm" />
              <VerdictStamp verdict={v} size="md" />
            </div>
          ))}
        </div>
        <div className="mt-8 flex flex-wrap items-end gap-10">
          <VerdictStamp verdict="RED" size="xl" label="FAIL-CLOSED" shadow />
          <VerdictStamp verdict="GREEN" size="xl" rotate={-6} />
          <VerdictStamp verdict={null} size="xl" />
        </div>
      </Block>

      <Block title="BatonTimeline">
        <div className="space-y-12">
          <div>
            <p className="t-label mb-3 text-text-dim">replay</p>
            <BatonTimeline mode="replay" caption="6 stations, 4 SIE models (static caption)" />
          </div>
          <div>
            <p className="t-label mb-3 text-text-dim">live: asking station 3</p>
            <BatonTimeline mode="live" activeIndex={2} states={asking} />
          </div>
          <div>
            <p className="t-label mb-3 text-text-dim">live: failed at station 3, compact</p>
            <BatonTimeline mode="live" activeIndex={2} states={failed} compact />
          </div>
          <div>
            <p className="t-label mb-3 text-text-dim">live: idle (no baton)</p>
            <BatonTimeline mode="live" activeIndex={-1} />
          </div>
        </div>
      </Block>

      <Block title="Receipt, ReceiptNeighbor, ReceiptChain" note="synthetic sample, hover a hash">
        <div className="grid gap-10 lg:grid-cols-3">
          <ReceiptChain
            prev={{ evidence_id: "ev_kit_prev", verdict: "GREEN", entry_hash: SAMPLE.prev_hash, prev_hash: null, why: [], served_by: null, cost_usd: null, latency_ms: null, seq: 1, ts: null, raw: null }}
            current={SAMPLE}
            note="synthetic kit sample, not a real decision"
            linkBase=""
          />
          <ReceiptChain current={null} note="field names only, values come from your run" />
          <div className="space-y-6">
            <Receipt data={{ ...SAMPLE, verdict: "RED", cost_usd: 0.00042 }} />
            <ReceiptNeighbor direction="next" emptyText="not yet written" />
          </div>
        </div>
      </Block>

      <Block title="ChainRow">
        <KitChain />
      </Block>

      <Block title="Table" note="4px verdict edge, stagger rise, expandable, selected wash">
        <KitTable />
      </Block>

      <Block title="Skeleton, CountUp, WordReveal">
        <div className="grid gap-8 md:grid-cols-3">
          <div className="space-y-2">
            <Skeleton className="h-6 w-2/3" />
            <Skeleton />
            <Skeleton className="w-5/6" />
          </div>
          <KitCountUp />
          <p className="t-headline">
            <WordReveal text="Words rise through a mask, 70ms apart." />
          </p>
        </div>
      </Block>

      <Block title="Reveal">
        <div className="space-y-6">
          <Reveal rule>
            <p className="t-body-lg">Reveal with rule: scroll-triggered once.</p>
          </Reveal>
          <Reveal rule delay={120}>
            <p className="t-body-lg">Second block, 120ms later.</p>
          </Reveal>
        </div>
      </Block>

      <Block title="Section variants">
        <div className="border border-line">
          <Section variant="paper" className="!py-8"><p className="t-body-lg">paper</p></Section>
          <Section variant="surface" className="!py-8"><p className="t-body-lg">surface band</p></Section>
          <Section variant="ink" className="!py-8"><p className="t-body-lg">ink band (always Night)</p></Section>
        </div>
      </Block>
    </Container>
  );
}
