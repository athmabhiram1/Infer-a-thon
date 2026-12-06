import type { Metadata } from "next";
import { Cockpit } from "@/components/cockpit/Cockpit";

export const metadata: Metadata = { title: "Cockpit" };

export default function CockpitPage() {
  return <Cockpit />;
}
