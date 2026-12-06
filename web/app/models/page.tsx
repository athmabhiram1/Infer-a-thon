import type { Metadata } from "next";
import { ModelsView } from "@/components/models/ModelsView";

export const metadata: Metadata = { title: "SIE models" };

export default function ModelsPage() {
  return <ModelsView />;
}
