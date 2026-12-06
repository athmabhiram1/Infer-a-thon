"use client";

import { BatonTimeline } from "@/components/baton/BatonTimeline";
import { Container } from "@/components/ui/Section";
import { getModels } from "@/lib/api";
import { useApi } from "@/lib/hooks";

/** Replay timeline under the hero. N is the count of /v1/models entries in group "gate". */
export function TimelineBand() {
  const { result, loading } = useApi(getModels);
  let caption: string;
  if (result?.ok) {
    const n = result.data.filter((m) => m.group === "gate").length;
    caption = n > 0 ? `${n} SIE models on the live path` : "\u2014 SIE models on the live path (model list has no gate group)";
  } else if (loading || !result) {
    caption = "\u2014 SIE models on the live path";
  } else {
    caption = `\u2014 SIE models on the live path (${result.offline ? "API offline" : "model list unavailable"})`;
  }
  return (
    <section className="w-full border-t border-line pb-16 pt-8 sm:pb-20" aria-label="Verdict path">
      <Container>
        <BatonTimeline mode="replay" caption={caption} />
      </Container>
    </section>
  );
}
