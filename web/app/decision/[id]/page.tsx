import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { DecisionView } from "@/components/decision/DecisionView";
import { loadDecision, loadNeighbor } from "@/components/decision/serverApi";
import { OfflineNotice } from "@/components/ledger/OfflineNotice";
import { Container, Eyebrow } from "@/components/ui/Section";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: `Decision ${id}` };
}

export default async function DecisionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const r = await loadDecision(id);
  if (r.kind === "notfound") notFound();
  if (r.kind !== "ok") {
    return (
      <Container className="py-12 sm:py-20">
        <Eyebrow>Decision</Eyebrow>
        <h1 className="t-display-lg mt-2 break-all font-display !text-[32px] sm:!text-[40px]">{id}</h1>
        <div className="mt-8">
          {r.kind === "offline" ? (
            <OfflineNotice what="This decision" />
          ) : (
            <div role="alert" className="border border-line bg-surface px-5 py-4">
              <p className="t-body font-medium">— The decision could not be read.</p>
              <p className="t-mono-sm mt-1 text-text-dim">{r.error}</p>
            </div>
          )}
        </div>
      </Container>
    );
  }
  const [prev, next] = await Promise.all([loadNeighbor(r.detail.prev?.evidence_id ?? null), loadNeighbor(r.detail.next?.evidence_id ?? null)]);
  return <DecisionView detail={r.detail} prev={prev} next={next} />;
}
