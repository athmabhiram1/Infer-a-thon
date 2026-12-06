import Link from "next/link";
import { CONSOLE_NAV, PRODUCT_NAV } from "./nav";

const EXTRA = [
  { label: "Run locally", href: "/run-locally" },
] as const;

function Col({ title, items }: { title: string; items: readonly { label: string; href: string }[] }) {
  return (
    <div>
      <p className="t-label mb-3 text-text-dim">{title}</p>
      <ul className="m-0 list-none space-y-2 p-0">
        {items.map((i) => (
          <li key={i.href}>
            <Link href={i.href} className="t-body text-text-muted transition-colors hover:text-accent">
              {i.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t border-line bg-bg">
      <div className="container-page grid gap-10 py-12 md:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div>
          <p className="font-display text-[21px] font-bold">BatonGate</p>
          <p className="t-body mt-3 max-w-[34ch] text-text-muted">
            MIT licence. Built for Infer-a-Thon, Track 2. SIE gives signals. Python decides.
          </p>
        </div>
        <Col title="Product" items={PRODUCT_NAV} />
        <Col title="Console" items={CONSOLE_NAV} />
        <Col title="Start" items={EXTRA} />
      </div>
    </footer>
  );
}
