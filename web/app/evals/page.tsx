import type { Metadata } from "next";
import { PageStub } from "@/components/ui/PageStub";

export const metadata: Metadata = { title: "Evals" };

export default function EvalsPage() {
  return <PageStub eyebrow="Console" title="Evals" />;
}
