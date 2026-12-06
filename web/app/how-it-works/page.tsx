import type { Metadata } from "next";
import { PageStub } from "@/components/ui/PageStub";

export const metadata: Metadata = { title: "How it works" };

export default function HowItWorksPage() {
  return <PageStub eyebrow="Product" title="How it works" />;
}
