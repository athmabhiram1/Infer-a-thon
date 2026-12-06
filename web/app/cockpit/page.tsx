import type { Metadata } from "next";
import { PageStub } from "@/components/ui/PageStub";

export const metadata: Metadata = { title: "Cockpit" };

export default function CockpitPage() {
  return <PageStub eyebrow="Console" title="Cockpit" />;
}
