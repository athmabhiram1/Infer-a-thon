import type { Metadata } from "next";
import { PageStub } from "@/components/ui/PageStub";

export const metadata: Metadata = { title: "Ledger" };

export default function LedgerPage() {
  return <PageStub eyebrow="Console" title="Ledger" />;
}
