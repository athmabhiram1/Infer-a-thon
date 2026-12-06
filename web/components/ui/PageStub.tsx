import { Container, Eyebrow } from "./Section";

/** Placeholder for pages another agent will build. Replace the whole page, not this component. */
export function PageStub({ eyebrow, title, note }: { eyebrow: string; title: string; note?: string }) {
  return (
    <Container className="py-20 sm:py-28">
      <Eyebrow>{eyebrow}</Eyebrow>
      <h1 className="t-display-lg mt-3 font-display">{title}</h1>
      <p className="t-body-lg mt-4 max-w-[60ch] text-text-muted">{note ?? "This page is not built yet."}</p>
    </Container>
  );
}
