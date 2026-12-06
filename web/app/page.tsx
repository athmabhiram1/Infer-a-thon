import { ClosingBand } from "@/components/overview/ClosingBand";
import { FailClosed } from "@/components/overview/FailClosed";
import { Hero } from "@/components/overview/Hero";
import { LiveStrip } from "@/components/overview/LiveStrip";
import { ReceiptsSplit } from "@/components/overview/ReceiptsSplit";
import { TimelineBand } from "@/components/overview/TimelineBand";
import { TwoLanes } from "@/components/overview/TwoLanes";

export default function OverviewPage() {
  return (
    <>
      <Hero />
      <TimelineBand />
      <LiveStrip />
      <FailClosed />
      <ReceiptsSplit />
      <TwoLanes />
      <ClosingBand />
    </>
  );
}
