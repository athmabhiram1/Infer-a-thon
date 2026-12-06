import type { Metadata } from "next";
import { PageStub } from "@/components/ui/PageStub";

export const metadata: Metadata = { title: "SRE webhook check" };

export default function SrePage() {
  return <PageStub eyebrow="Console" title="SRE webhook check" />;
}
