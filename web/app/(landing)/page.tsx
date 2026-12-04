import type { Metadata } from "next";
import SiteHeader from "../../components/landing/SiteHeader";
import Hero from "../../components/landing/Hero";
import ProofStrip from "../../components/landing/ProofStrip";
import HowItWorks from "../../components/landing/HowItWorks";
import SieSplit from "../../components/landing/SieSplit";
import Architecture from "../../components/landing/Architecture";
import DemoVideo from "../../components/landing/DemoVideo";
import Faq from "../../components/landing/Faq";
import FooterCta from "../../components/landing/FooterCta";

export const metadata: Metadata = {
  title: "BatonGate — PR gate with receipts",
  description:
    "BatonGate gates every pull request in about 90 seconds. SIE senses, deterministic Python decides, every verdict ships with a signed evidence pack.",
};

export default function LandingPage() {
  return (
    <>
      <SiteHeader />
      <main>
        <Hero />
        <ProofStrip />
        <HowItWorks />
        <SieSplit />
        <Architecture />
        <DemoVideo />
        <Faq />
      </main>
      <FooterCta />
    </>
  );
}
