import { ButtonLink } from "@/components/ui/Button";
import { Container, Eyebrow } from "@/components/ui/Section";

export default function NotFound() {
  return (
    <Container className="py-24 sm:py-32">
      <Eyebrow>404</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">No such page.</h1>
      <p className="t-body-lg mt-4 max-w-[56ch] text-text-muted">That address does not match any BatonGate page or record.</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <ButtonLink href="/" variant="secondary">
          Back to overview
        </ButtonLink>
        <ButtonLink href="/cockpit" variant="ghost">
          Open the cockpit
        </ButtonLink>
      </div>
    </Container>
  );
}
